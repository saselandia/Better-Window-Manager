// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-FileCopyrightText: 2010 Fredrik Höglund <fredrik@kde.org>
// SPDX-FileCopyrightText: 2011 Philipp Knechtges <philipp-dev@knechtges.com>
// SPDX-FileCopyrightText: 2018 Alex Nemeth <alex.nemeth329@gmail.com>
// SPDX-License-Identifier: GPL-2.0-or-later
// Region-local dual Kawase, following KWin 6.7.5 plugins/blur. The sampling
// kernels are adapted from KDE's GPL-2.0-or-later shaders (Fredrik Höglund,
// Philipp Knechtges, Alex Nemeth); see THIRD_PARTY_NOTICES.md.
#include <GLES3/gl32.h>
#include <hyprland/src/render/GLRenderer.hpp>
#include <hyprland/src/render/OpenGL.hpp>
#include <hyprland/src/render/gl/GLFramebuffer.hpp>
#include <hyprland/src/desktop/view/WLSurface.hpp>
#include <hyprland/src/protocols/core/Compositor.hpp>
#include <hyprland/src/plugins/HookSystem.hpp>
#include <hyprland/src/config/ConfigValue.hpp>
#include <hyprland/src/event/EventBus.hpp>
#include "globals.hpp"
#include "KWinBlur.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <format>
#include <list>
#include <chrono>
extern "C" {
#include <lua.h>
#include <lauxlib.h>
}

namespace {
using namespace Render;
using namespace Render::GL;
CFunctionHook *texHook=nullptr, *blurHook=nullptr, *composeHook=nullptr;
SP<SHyprCtlCommand> command;
CHyprSignalListener reload, cleanup;
bool enabled=false, supported=false, shaderFailed=false;
int strength=15;
int noise=5;
const uint32_t noiseSeed=std::chrono::steady_clock::now().time_since_epoch().count();
float saturation=1.5f;
uint64_t frames=0, fallbacks=0;
uint64_t beforeShadowFrames=0;
GLenum lastError=GL_NO_ERROR;
CTexPassElement *context=nullptr;
bool contextRendered=false;
struct Geometry { CRegion region;CBox logical,device;Vector2D origin; };
const Geometry *contextGeometry=nullptr;
struct Prepared { WP<CWLSurfaceResource> surface;CBox box;bool ready; };
std::vector<Prepared> prepared;
std::array<SP<CGLFramebuffer>,5> pyramid;
SP<CGLFramebuffer> output;
GLuint program=0, vao=0;
struct Capture {
    WP<CWLSurfaceResource> surface;
    PHLMONITORREF monitor;
    CBox box;
    double scale;
    SP<CGLFramebuffer> fb;
};
std::list<Capture> captures;
constexpr size_t maxCapturePixels=16*1024*1024;
constexpr std::array<std::pair<int,float>,15> steps={{{1,1.5},{1,2},{2,2.5},{2,3},{3,2.6},{3,3.2},{3,3.8},{3,4.4},{3,5},
    {4,23.f/6},{4,14.f/3},{4,5.5},{4,19.f/3},{4,43.f/6},{4,8}}};

// Save actual GL state and restore it without changing Hyprland's state caches.
struct GLState {
    GLint read=0, draw=0, shader=0, array=0, active=0, texture=0;
    GLint viewport[4];
    GLboolean blend, stencil, scissor, color[4];
    GLState() {
        glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&read);glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING,&draw);
        glGetIntegerv(GL_CURRENT_PROGRAM,&shader);glGetIntegerv(GL_VERTEX_ARRAY_BINDING,&array);
        glGetIntegerv(GL_VIEWPORT,viewport);glGetIntegerv(GL_ACTIVE_TEXTURE,&active);
        glActiveTexture(GL_TEXTURE0);glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture);
        blend=glIsEnabled(GL_BLEND);stencil=glIsEnabled(GL_STENCIL_TEST);scissor=glIsEnabled(GL_SCISSOR_TEST);
        glGetBooleanv(GL_COLOR_WRITEMASK,color);
        glDisable(GL_BLEND);glDisable(GL_STENCIL_TEST);glDisable(GL_SCISSOR_TEST);glColorMask(true,true,true,true);
    }
    ~GLState() {
        glBindFramebuffer(GL_READ_FRAMEBUFFER,read);glBindFramebuffer(GL_DRAW_FRAMEBUFFER,draw);
        glUseProgram(shader);glBindVertexArray(array);
        // Framebuffer allocation/release can update Hyprland's viewport cache.
        // Reconcile both the actual viewport and that cache after our raw draws.
        g_pHyprOpenGL->setViewport(0,0,0,0);
        g_pHyprOpenGL->setViewport(viewport[0],viewport[1],viewport[2],viewport[3]);
        glBindTexture(GL_TEXTURE_2D,texture);glActiveTexture(active);
        if(blend)glEnable(GL_BLEND);if(stencil)glEnable(GL_STENCIL_TEST);if(scissor)glEnable(GL_SCISSOR_TEST);
        glColorMask(color[0],color[1],color[2],color[3]);
    }
};

bool shaders() {
    if(program)return true;
    if(shaderFailed)return false;
    const char *vertex=R"(#version 300 es
precision highp float;
out vec2 uv;
uniform vec4 mapping;
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);uv=mix(mapping.xy,mapping.zw,p);gl_Position=vec4(p*2.0-1.0,0.0,1.0);}
)";
    const char *fragment=R"(#version 300 es
precision highp float;
precision highp int;
uniform sampler2D tex;
uniform vec2 halfpixel;
uniform float offset;
uniform float saturation;
uniform int mode;
uniform int noiseStrength;
uniform uint noiseSeed;
in vec2 uv;
out vec4 color;
void main(){
 vec4 sum;
 if(mode==0){
  sum=texture(tex,uv)*4.0;
  sum+=texture(tex,uv-halfpixel*offset);
  sum+=texture(tex,uv+halfpixel*offset);
  sum+=texture(tex,uv+vec2(halfpixel.x,-halfpixel.y)*offset);
  sum+=texture(tex,uv-vec2(halfpixel.x,-halfpixel.y)*offset);
  sum/=8.0;
 }else{
  sum=texture(tex,uv+vec2(-halfpixel.x*2.0,0.0)*offset);
  sum+=texture(tex,uv+vec2(-halfpixel.x,halfpixel.y)*offset)*2.0;
  sum+=texture(tex,uv+vec2(0.0,halfpixel.y*2.0)*offset);
  sum+=texture(tex,uv+vec2(halfpixel.x,halfpixel.y)*offset)*2.0;
  sum+=texture(tex,uv+vec2(halfpixel.x*2.0,0.0)*offset);
  sum+=texture(tex,uv+vec2(halfpixel.x,-halfpixel.y)*offset)*2.0;
  sum+=texture(tex,uv+vec2(0.0,-halfpixel.y*2.0)*offset);
  sum+=texture(tex,uv+vec2(-halfpixel.x,-halfpixel.y)*offset)*2.0;
  sum/=12.0;
 }
 if(mode==2){
  float l=dot(sum.rgb,vec3(0.2126,0.7152,0.0722));sum.rgb=clamp(mix(vec3(l),sum.rgb,saturation),0.0,1.0);
  if(noiseStrength>0){
   uvec2 p=uvec2(gl_FragCoord.xy)&uvec2(255u);uint n=p.x+257u*p.y+noiseSeed;
   n^=n>>16;n*=2246822519u;n^=n>>13;n*=3266489917u;n^=n>>16;
   sum.rgb+=float(n%uint(noiseStrength))/255.0;
  }
 }
 color=sum;
})";
    auto compile=[](GLenum type,const char *source){GLuint s=glCreateShader(type);glShaderSource(s,1,&source,nullptr);glCompileShader(s);
        GLint ok=0;glGetShaderiv(s,GL_COMPILE_STATUS,&ok);if(!ok){glDeleteShader(s);return GLuint(0);}return s;};
    const GLuint v=compile(GL_VERTEX_SHADER,vertex),f=compile(GL_FRAGMENT_SHADER,fragment);
    if(v && f){program=glCreateProgram();glAttachShader(program,v);glAttachShader(program,f);glLinkProgram(program);}
    if(v)glDeleteShader(v);if(f)glDeleteShader(f);
    GLint ok=0;if(program)glGetProgramiv(program,GL_LINK_STATUS,&ok);
    if(!ok){if(program)glDeleteProgram(program);program=0;shaderFailed=true;return false;}
    glGenVertexArrays(1,&vao);
    return true;
}

bool allocate(SP<CGLFramebuffer> &fb,int w,int h,DRMFormat format) {
    if(!fb)fb=makeShared<CGLFramebuffer>("bwm-kwin-blur");
    return fb->alloc(w,h,format);
}

std::optional<Geometry> geometry(CTexPassElement *element,double scale) {
    auto surface=Desktop::View::CWLSurface::fromResource(element->m_data.surface);
    if(!surface || !surface->m_hasBackgroundEffect)return std::nullopt;
    const auto size=element->m_data.surface->m_current.size;
    const CBox contents{0,0,double(size.x),double(size.y)};
    CRegion region=surface->m_blurRegion.empty()?CRegion(contents):surface->m_blurRegion.copy();
    region.intersect(contents);
    if(region.empty())return std::nullopt;
    const auto bounds=region.getExtents();
    const auto origin=element->m_data.box.pos()/scale;
    const int left=std::lround(origin.x+bounds.x),top=std::lround(origin.y+bounds.y);
    const int right=std::lround(origin.x+bounds.x+bounds.width),bottom=std::lround(origin.y+bounds.y+bounds.height);
    const CBox logical{double(left),double(top),double(right-left),double(bottom-top)};
    const int x=std::lround(left*scale),y=std::lround(top*scale);
    const CBox device{double(x),double(y),double(std::lround(right*scale)-x),double(std::lround(bottom*scale)-y)};
    return Geometry{std::move(region),logical,device,origin};
}

SP<ITexture> render(SP<IFramebuffer> source,const CRegion &damage) {
    const auto monitor=g_pHyprRenderer->m_renderData.pMonitor.lock();
    static auto shaderBlend=CConfigValue<Config::INTEGER>("render:use_shader_blur_blend");
    // Export/HDR/transformed render targets need their own coordinate and color
    // contracts; preserve Hyprland's renderer when those are not supported.
    if(!monitor || *shaderBlend || monitor->m_transform!=WL_OUTPUT_TRANSFORM_NORMAL ||
       (g_pHyprRenderer->m_renderData.renderModif.enabled && !g_pHyprRenderer->m_renderData.renderModif.modifs.empty()) ||
       g_pHyprRenderer->m_renderData.projectionType!=RPT_MONITOR ||
       (source->m_drmFormat!=DRM_FORMAT_ARGB8888 && source->m_drmFormat!=DRM_FORMAT_XRGB8888 &&
        source->m_drmFormat!=DRM_FORMAT_ABGR8888 && source->m_drmFormat!=DRM_FORMAT_XBGR8888))
        return nullptr;
    const auto &ext=contextGeometry->device;
    const int x=ext.x,y=ext.y,w=ext.width,h=ext.height;
    const int lw=contextGeometry->logical.width,lh=contextGeometry->logical.height;
    if(x<0 || y<0 || x+w>source->m_size.x || y+h>source->m_size.y)return nullptr;
    const auto [passes,offset]=steps[strength-1];
    if(std::lround(double(lw)/(1<<passes))<1 || std::lround(double(lh)/(1<<passes))<1)return nullptr;
    GLState state;
    if(!shaders())return nullptr;
    // Keep the unblurred capture per surface/view, as KWin does. On a partial
    // repaint the rest of the main framebuffer may still contain that window;
    // recapturing it would feed the old foreground back into its own blur.
    std::erase_if(captures,[](const auto &c){return !c.surface || c.monitor.expired();});
    auto cached=std::find_if(captures.begin(),captures.end(),[&](const auto &c){return c.surface.get()==context->m_data.surface.get() &&
        c.monitor==monitor && c.box==ext && c.scale==monitor->m_scale && c.fb->m_size==Vector2D(lw,lh) && c.fb->m_drmFormat==source->m_drmFormat;});
    if(cached==captures.end()){
        if(size_t(lw)*lh>maxCapturePixels)return nullptr;
        CRegion missing(ext);missing.subtract(damage);
        if(!missing.empty()){
            g_pHyprRenderer->damageMonitor(monitor);
            return nullptr; // initialize only from a complete background repaint
        }
        SP<CGLFramebuffer> capture;
        if(!allocate(capture,lw,lh,source->m_drmFormat))return nullptr;
        std::erase_if(captures,[&](const auto &c){return c.surface.get()==context->m_data.surface.get() && c.monitor==monitor;});
        captures.push_front({context->m_data.surface,monitor,ext,monitor->m_scale,capture});
        cached=captures.begin();
    }else captures.splice(captures.begin(),captures,cached);
    size_t pixels=0;
    for(const auto &c:captures)pixels+=size_t(c.fb->m_size.x)*size_t(c.fb->m_size.y);
    while(captures.size()>1 && (captures.size()>32 || pixels>maxCapturePixels)){
        const auto &last=captures.back();pixels-=size_t(last.fb->m_size.x)*size_t(last.fb->m_size.y);captures.pop_back();
    }
    const auto background=captures.front().fb;
    // QSize division in KWin rounds to nearest; a bit shift truncates odd
    // dimensions (e.g. 180/8 is 23, not 22) and changes the sampling kernel.
    for(int i=1;i<=passes;++i)if(!allocate(pyramid[i],std::lround(double(lw)/(1<<i)),std::lround(double(lh)/(1<<i)),source->m_drmFormat))return nullptr;
    if(!allocate(output,source->m_size.x,source->m_size.y,source->m_drmFormat))return nullptr;
    output->getTexture()->m_imageDescription=source->imageDescription();
    glBindFramebuffer(GL_READ_FRAMEBUFFER,static_cast<CGLFramebuffer*>(source.get())->getFBID());
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER,background->getFBID());
    // Logical-resolution local capture, with clamp-to-edge at the *surface's*
    // region bounds; no distant wallpaper can enter the sampling pyramid.
    const int bottom=y; // Hyprland's work-buffer texture uses its top-down scene coordinates.
    CRegion dirty(damage);dirty.intersect(ext);
    dirty.forEachRect([&](const auto &r){
        const int left=std::max(0,int(std::floor(double(r.x1-x)*lw/w)));
        const int top=std::max(0,int(std::floor(double(r.y1-y)*lh/h)));
        const int right=std::min(lw,int(std::ceil(double(r.x2-x)*lw/w)));
        const int end=std::min(lh,int(std::ceil(double(r.y2-y)*lh/h)));
        glBlitFramebuffer(std::lround(x+double(left)*w/lw),std::lround(y+double(top)*h/lh),
            std::lround(x+double(right)*w/lw),std::lround(y+double(end)*h/lh),left,top,right,end,GL_COLOR_BUFFER_BIT,GL_LINEAR);
    });
    glUseProgram(program);glBindVertexArray(vao);
    glUniform1i(glGetUniformLocation(program,"tex"),0);
    glUniform1f(glGetUniformLocation(program,"offset"),offset);
    glUniform1f(glGetUniformLocation(program,"saturation"),saturation);
    glUniform1i(glGetUniformLocation(program,"noiseStrength"),noise);
    glUniform1ui(glGetUniformLocation(program,"noiseSeed"),noiseSeed);
    auto pass=[&](SP<CGLFramebuffer> read,SP<CGLFramebuffer> draw,int mode,int vx=0,int vy=0,int vw=0,int vh=0){
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER,draw->getFBID());
        if(mode==2){
            // The returned texture is monitor-sized. Give its final bilinear
            // lookup a two-pixel guard band instead of sampling uninitialized
            // texels across the fractional-scale edge of the local rectangle.
            glViewport(vx-2,vy-2,vw+4,vh+4);
            glUniform4f(glGetUniformLocation(program,"mapping"),-2.f/vw,-2.f/vh,1.f+2.f/vw,1.f+2.f/vh);
        }else{
            glViewport(vx,vy,vw?vw:draw->m_size.x,vh?vh:draw->m_size.y);
            glUniform4f(glGetUniformLocation(program,"mapping"),0,0,1,1);
        }
        auto tex=read->getTexture();tex->bind();tex->setTexParameter(GL_TEXTURE_MIN_FILTER,GL_LINEAR);tex->setTexParameter(GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        tex->setTexParameter(GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);tex->setTexParameter(GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
        glUniform2f(glGetUniformLocation(program,"halfpixel"),.5f/read->m_size.x,.5f/read->m_size.y);
        glUniform1i(glGetUniformLocation(program,"mode"),mode);glDrawArrays(GL_TRIANGLES,0,3);
    };
    for(int i=1;i<=passes;++i)pass(i==1?background:pyramid[i-1],pyramid[i],0);
    for(int i=passes;i>1;--i)pass(pyramid[i],pyramid[i-1],1);
    pass(pyramid[1],output,2,x,bottom,w,h);
    lastError=glGetError();
    ++frames;
    return output->getTexture();
}

using DrawFn=void(*)(IElementRenderer*,WP<CTexPassElement>,const CRegion&);
using BlurFn=SP<ITexture>(*)(CHyprGLRenderer*,SP<IFramebuffer>,float,CRegion*);
using ComposeFn=void(*)(CHyprOpenGLImpl*,SP<ITexture>,const CBox&,const CHyprOpenGLImpl::STextureRenderData&);
void drawTex(IElementRenderer *self,WP<CTexPassElement> weak,const CRegion &damage) {
    if(!enabled || !supported || !g_pGlobalState || !g_pGlobalState->config.enabled->value()){
        reinterpret_cast<DrawFn>(texHook->m_original)(self,weak,damage);return;
    }
    auto element=weak.get();auto previous=context;const bool previousRendered=contextRendered;const auto previousGeometry=contextGeometry;
    auto surface=element?Desktop::View::CWLSurface::fromResource(element->m_data.surface):nullptr;
    const bool use=enabled && supported && element && element->m_data.blur && surface && surface->m_hasBackgroundEffect &&
        g_pGlobalState && g_pGlobalState->config.enabled->value();
    const auto old=element?element->m_data.blockBlurOptimization:std::optional<bool>{};
    const bool oldBlur=element && element->m_data.blur;
    const float oldAlpha=element?element->m_data.a:1,oldOverall=element?element->m_data.overallA:1;
    bool tiny=false;
    std::optional<Geometry> shape;
    auto pre=element?std::find_if(prepared.begin(),prepared.end(),[&](const auto &p){return p.surface.get()==element->m_data.surface.get() && p.box==element->m_data.box;}):prepared.end();
    if(pre!=prepared.end()){
        if(pre->ready){element->m_data.blur=false;element->m_data.a*=element->m_data.overallA;element->m_data.overallA=1;}
        reinterpret_cast<DrawFn>(texHook->m_original)(self,weak,damage);
        element->m_data.blur=oldBlur;element->m_data.a=oldAlpha;element->m_data.overallA=oldOverall;
        return;
    }
    if(use){
        shape=geometry(element,g_pHyprRenderer->m_renderData.pMonitor->m_scale);
        const int divisor=1<<steps[strength-1].first;
        tiny=!shape || std::lround(shape->logical.width/divisor)<1 || std::lround(shape->logical.height/divisor)<1;
        if(tiny){
            // KWin cannot allocate a zero-sized final pyramid level and leaves
            // the background unchanged. Never sample the current render target
            // back into itself as a purported "unblurred" texture.
            element->m_data.blur=false;element->m_data.a*=element->m_data.overallA;element->m_data.overallA=1;
        }else{context=element;contextGeometry=&*shape;contextRendered=false;element->m_data.blockBlurOptimization=true;}
    }
    reinterpret_cast<DrawFn>(texHook->m_original)(self,weak,damage);
    context=previous;contextGeometry=previousGeometry;contextRendered=previousRendered;
    if(element){element->m_data.blockBlurOptimization=old;if(tiny){element->m_data.blur=oldBlur;element->m_data.a=oldAlpha;element->m_data.overallA=oldOverall;}}
}
SP<ITexture> blurFramebuffer(CHyprGLRenderer *self,SP<IFramebuffer> source,float alpha,CRegion *damage) {
    if(context){if(auto result=render(source,*damage)){contextRendered=true;return result;}++fallbacks;}
    return reinterpret_cast<BlurFn>(blurHook->m_original)(self,source,alpha,damage);
}
void compose(CHyprOpenGLImpl *self,SP<ITexture> tex,const CBox &box,const CHyprOpenGLImpl::STextureRenderData &data) {
    auto call=reinterpret_cast<ComposeFn>(composeHook->m_original);
    if(!contextRendered || !output || tex.get()!=output->getTexture().get()){call(self,tex,box,data);return;}
    const double scale=g_pHyprRenderer->m_renderData.pMonitor->m_scale;
    CRegion native;
    const auto &g=*contextGeometry;
    const auto offset=g.origin-g.logical.pos();
    g.region.forEachRect([&](const auto &r){
        const int x=std::lround((r.x1+offset.x)*scale),y=std::lround((r.y1+offset.y)*scale);
        native.add(CBox{g.device.x+x,g.device.y+y,double(std::lround((r.x2+offset.x)*scale)-x),double(std::lround((r.y2+offset.y)*scale)-y)});
    });
    auto adapted=data;
    if(!context->m_data.clipRegion.empty())native.intersect(context->m_data.clipRegion);
    adapted.clipRegion=native;
    // Only the background-texture draw gets the native rounded shape. The
    // subsequent original SVG/surface draw keeps its own clip and antialiasing.
    call(self,tex,box,adapted);
}
int configure(lua_State *L) {
    luaL_checktype(L,1,LUA_TTABLE);
    lua_getfield(L,1,"enabled");enabled=lua_toboolean(L,-1);lua_pop(L,1);
    lua_getfield(L,1,"strength");strength=lua_isnumber(L,-1)?std::clamp(int(lua_tointeger(L,-1)),1,15):15;lua_pop(L,1);
    lua_getfield(L,1,"saturation");const double value=lua_isnumber(L,-1)?lua_tonumber(L,-1):150.;lua_pop(L,1);
    saturation=std::isfinite(value)?std::clamp(value/100.,0.,10.):1.5;
    lua_getfield(L,1,"noise");noise=lua_isnumber(L,-1)?std::clamp(int(lua_tointeger(L,-1)),0,255):5;lua_pop(L,1);
    lua_pushboolean(L,supported);
    return 1;
}
}
bool renderKWinBlurBeforeShadow(const CSurfacePassElement::SRenderData &data,const CBox &logicalBox) {
    if(!enabled || !supported || !g_pGlobalState || !g_pGlobalState->config.enabled->value() || !data.blur || !data.surface || !data.texture)return false;
    auto surface=Desktop::View::CWLSurface::fromResource(data.surface);
    if(!surface || !surface->m_hasBackgroundEffect || (data.texture->m_opaque && data.alpha*data.fadeAlpha*surface->m_alphaModifier*surface->m_overallOpacity>=1))return false;
    auto monitor=g_pHyprRenderer->m_renderData.pMonitor.lock();if(!monitor)return false;
    CBox box=logicalBox;box.scale(monitor->m_scale).round();
    CTexPassElement target({.tex=data.texture,.box=box,.surface=data.surface});
    auto shape=geometry(&target,monitor->m_scale);if(!shape)return false;
    CRegion dirty=g_pHyprRenderer->m_renderData.damage.copy();dirty.intersect(shape->device);
    if(dirty.empty())return false; // a repaint of only the outer shadow needs no blur work
    const int divisor=1<<steps[strength-1].first;
    if(std::lround(shape->logical.width/divisor)<1 || std::lround(shape->logical.height/divisor)<1)return false;
    auto previous=context;const auto previousGeometry=contextGeometry;const bool previousRendered=contextRendered;
    context=&target;contextGeometry=&*shape;contextRendered=false;
    auto tex=render(g_pHyprRenderer->m_renderData.currentFB,dirty);
    if(tex){
        contextRendered=true;
        const float opacity=data.alpha*data.fadeAlpha*surface->m_overallOpacity;
        const auto size=g_pHyprRenderer->m_renderData.currentFB->m_size;
        g_pHyprRenderer->blend(true);
        g_pHyprOpenGL->renderTexture(tex,{0,0,size.x,size.y},{.damage=&dirty,.a=opacity*opacity,.allowDim=false});
        ++beforeShadowFrames;
    }else ++fallbacks;
    prepared.push_back({data.surface,box,bool(tex)});
    context=previous;contextGeometry=previousGeometry;contextRendered=previousRendered;
    return bool(tex);
}
void initKWinBlur() {
    HyprlandAPI::addLuaFunction(PHANDLE,"breezebars","blur_config",configure);
    for(const auto &fn:HyprlandAPI::findFunctionsByName(PHANDLE,"drawTex"))if(fn.demangled.starts_with("Render::IElementRenderer::drawTex("))
        texHook=HyprlandAPI::createFunctionHook(PHANDLE,fn.address,reinterpret_cast<void*>(drawTex));
    for(const auto &fn:HyprlandAPI::findFunctionsByName(PHANDLE,"blurFramebuffer"))if(fn.demangled.starts_with("Render::GL::CHyprGLRenderer::blurFramebuffer("))
        blurHook=HyprlandAPI::createFunctionHook(PHANDLE,fn.address,reinterpret_cast<void*>(blurFramebuffer));
    for(const auto &fn:HyprlandAPI::findFunctionsByName(PHANDLE,"renderTextureInternal"))if(fn.demangled.starts_with("Render::GL::CHyprOpenGLImpl::renderTextureInternal("))
        composeHook=HyprlandAPI::createFunctionHook(PHANDLE,fn.address,reinterpret_cast<void*>(compose));
    supported=texHook && blurHook && composeHook && texHook->hook() && blurHook->hook() && composeHook->hook();
    if(!supported){if(texHook)texHook->unhook();if(blurHook)blurHook->unhook();if(composeHook)composeHook->unhook();}
    reload=Event::bus()->m_events.config.preReload.listen([]{enabled=false;prepared.clear();});
    cleanup=Event::bus()->m_events.render.pre.listen([](PHLMONITOR){
        prepared.clear();
        if(!program || (!enabled && captures.empty() && !output) || (enabled && std::none_of(captures.begin(),captures.end(),[](const auto &c){return !c.surface || c.monitor.expired();})))return;
        g_pHyprOpenGL->makeEGLCurrent();GLState state;
        if(!enabled){captures.clear();pyramid={};output.reset();}
        else std::erase_if(captures,[](const auto &c){return !c.surface || c.monitor.expired();});
    });
    command=HyprlandAPI::registerHyprCtlCommand(PHANDLE,{.name="breezebars-blur",.exact=true,.fn=[](eHyprCtlOutputFormat,std::string){
        return std::format(R"({{"version":1,"supported":{},"enabled":{},"frames":{},"beforeShadowFrames":{},"fallbacks":{},"captures":{},"shaderFailed":{},"glError":{}}})",supported,enabled,frames,beforeShadowFrames,fallbacks,captures.size(),shaderFailed,lastError);}});
}
void finishKWinBlur() {
    enabled=false;context=nullptr;contextGeometry=nullptr;contextRendered=false;reload.reset();cleanup.reset();
    prepared.clear();
    if(texHook)HyprlandAPI::removeFunctionHook(PHANDLE,texHook);texHook=nullptr;
    if(blurHook)HyprlandAPI::removeFunctionHook(PHANDLE,blurHook);blurHook=nullptr;
    if(composeHook)HyprlandAPI::removeFunctionHook(PHANDLE,composeHook);composeHook=nullptr;
    if(command)HyprlandAPI::unregisterHyprCtlCommand(PHANDLE,command);command.reset();
    if(program || output){g_pHyprOpenGL->makeEGLCurrent();captures.clear();pyramid={};output.reset();if(program)glDeleteProgram(program);if(vao)glDeleteVertexArrays(1,&vao);}
    program=0;vao=0;supported=false;shaderFailed=false;
}
