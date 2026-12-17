// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
// Hyprland 0.56.2 deliberately suppresses CSD and treats configure sizes as exact.
// A traditional floating window needs the xdg contract instead: normal states,
// client-chosen committed geometry, and the COMPLETE surface (including its shadow).
#include "ClientFrame.hpp"
#include "CSDDetect.hpp"
#include "barDeco.hpp"
#include "globals.hpp"
#include <hyprland/src/protocols/XDGShell.hpp>
#include <hyprland/src/protocols/core/Compositor.hpp>
#include <hyprland/src/protocols/core/Subcompositor.hpp>
#include <hyprland/src/desktop/view/Window.hpp>
#include <hyprland/src/desktop/view/WLSurface.hpp>
#include <hyprland/src/desktop/state/WindowState.hpp>
#include <hyprland/src/desktop/state/ViewHitTester.hpp>
#include <hyprland/src/desktop/Workspace.hpp>
#include <hyprland/src/desktop/rule/windowRule/WindowRuleApplicator.hpp>
#include <hyprland/src/managers/fullscreen/FullscreenController.hpp>
#include <hyprland/src/layout/LayoutManager.hpp>
#include <hyprland/src/layout/target/Target.hpp>
#include <hyprland/src/plugins/HookSystem.hpp>
#include <hyprland/src/render/Renderer.hpp>
#include <hyprland/src/render/ElementRenderer.hpp>
#include <hyprland/src/output/Monitor.hpp>
#include <hyprland/src/event/EventBus.hpp>
#include <hyprland/src/render/decorations/IHyprWindowDecoration.hpp>
#include <hyprland/src/render/decorations/DecorationPositioner.hpp>
#include <hyprland/src/render/pass/SurfacePassElement.hpp>
#include <algorithm>
#include <cmath>
#include <format>
#include <map>
extern "C" {
#include <lua.h>
#include <lauxlib.h>
}

namespace {
CFunctionHook *stateHook=nullptr, *commitHook=nullptr, *surfaceHook=nullptr, *uvHook=nullptr;
CFunctionHook *minHook=nullptr, *maxHook=nullptr;
CFunctionHook* hitHook=nullptr;
CFunctionHook* boxHook=nullptr;
CFunctionHook* damageHook=nullptr;
CFunctionHook* opaqueHook=nullptr;
SP<SHyprCtlCommand> command;
bool supported=false;
bool requested=false;
CHyprSignalListener preReload;
struct ChangedState { WP<CXDGToplevelResource> top;std::vector<xdgToplevelState> removed; };
std::map<CXDGToplevelResource*,ChangedState> changed;
// Clients seen drawing only a resize inset (Chromium/Electron frameless CSD) keep the
// TILED_* states: on a normal-state configure they switch to their own square-cornered
// shadow, which BWM cannot round. Tiled they keep the inset that BWM rounds and shadows.
std::map<CXDGToplevelResource*,WP<CXDGToplevelResource>> insetOnly;
// Guard one-shot TILED_* recovery probes for windows already caught in Chromium's
// asymmetric shadow mode so an unrelated client can never loop on configure.
std::map<CXDGToplevelResource*,WP<CXDGToplevelResource>> tiledProbed;
uint64_t adopted=0, rendered=0;

bool enabled() {
    return supported && requested && g_pGlobalState && g_pGlobalState->config.enabled->value();
}
bool clientWindow(PHLWINDOW w) {
    if (!enabled() || !w || w->m_isX11 || !w->m_xdgSurface || !w->m_ruleApplicator)
        return false;
    if (w->m_workspace && (w->m_workspace->m_id<=0 || w->m_workspace->m_id==99)) return false;
    for (const auto& tag:w->m_ruleApplicator->m_tagKeeper.getTags())
        if (tag.starts_with("bwm-kwin-rule-size-") || tag.starts_with("bwm-kwin-rule-position-") || tag.starts_with("bwm-kwin-rule-screen-")) return false;
    if (w->m_ruleApplicator->minSize().hasValue() && w->m_ruleApplicator->maxSize().hasValue() &&
        w->m_ruleApplicator->minSize().value()==w->m_ruleApplicator->maxSize().value()) return false;
    const auto d=detectDecorations(w);
    return d.ready && d.clientDraws && d.observed.decorate && !d.observed.noBar &&
        // Explicit geometry remains under its existing negotiation contract.
        !w->m_ruleApplicator->static_.size &&
        !w->m_ruleApplicator->m_tagKeeper.isTagged("bwm-keep-geometry");
}
bool floating(PHLWINDOW w) {
    return w->m_isFloating || (!w->m_isMapped && w->m_ruleApplicator->static_.floating.value_or(false));
}
bool constrained(PHLWINDOW w) {
    const auto& tags=w->m_ruleApplicator->m_tagKeeper;
    return Fullscreen::controller()->isFullscreen(w) || tags.isTagged("bwm-maximized") ||
        tags.isTagged("bwm-max-h") || tags.isTagged("bwm-max-v") || tags.isTagged("snapped");
}
std::optional<CBox> clientInputBox(PHLWINDOW w);
BwmCsd::ClientBufferMode bufferMode(PHLWINDOW w,bool requireClientFrames=true,BwmCsd::ClientBufferMetrics* out=nullptr);

class ClientFrameDecoration : public IHyprWindowDecoration {
    PHLWINDOWREF window;
    std::optional<CBox> previous;
    std::optional<CBox> positioned;
    bool input=false;
  public:
    explicit ClientFrameDecoration(PHLWINDOW w,bool inputOnly=false):IHyprWindowDecoration(w),window(w),input(inputOnly) {}
    SDecorationPositioningInfo getPositioningInfo() override {
        SDecorationPositioningInfo out;
        out.policy=DECORATION_POSITION_ABSOLUTE;
        out.edges=DECORATION_EDGE_TOP|DECORATION_EDGE_BOTTOM|DECORATION_EDGE_LEFT|DECORATION_EDGE_RIGHT;
        out.reserved=false;
        auto w=window.lock();
        if (auto box=input?clientInputBox(w):clientFrameBox(w); box && w) {
            const auto pos=w->position(Desktop::View::IGeometric::GEOMETRIC_CURRENT);
            const auto size=w->size(Desktop::View::IGeometric::GEOMETRIC_CURRENT);
            out.desiredExtents={{std::max(0.,pos.x-box->x),std::max(0.,pos.y-box->y)},
                {std::max(0.,box->x+box->w-pos.x-size.x),std::max(0.,box->y+box->h-pos.y-size.y)}};
        }
        return out;
    }
    void onPositioningReply(const SDecorationPositioningReply&) override {}
    void draw(PHLMONITOR,float const&) override {
        if (input) return;
        auto cur=clientFrameBox(window.lock());
        if (cur!=previous) {
            if (previous) g_pHyprRenderer->damageBox(previous->copy().expand(2));
            previous=cur;
            if (previous) g_pHyprRenderer->damageBox(previous->copy().expand(2));
        }
    }
    eDecorationType getDecorationType() override { return DECORATION_CUSTOM; }
    void updateWindow(PHLWINDOW w) override {
        auto box=input?clientInputBox(w):clientFrameBox(w);
        if (box==positioned)return;
        positioned=box;
        g_pDecorationPositioner->repositionDeco(this);
        if (!input)damageEntire();
    }
    void damageEntire() override {
        if (previous) g_pHyprRenderer->damageBox(previous->copy().expand(2));
        previous=clientFrameBox(window.lock());
        if (previous) g_pHyprRenderer->damageBox(previous->copy().expand(2));
    }
    eDecorationLayer getDecorationLayer() override { return DECORATION_LAYER_BOTTOM; }
    uint64_t getDecorationFlags() override { return DECORATION_NON_SOLID|(input?DECORATION_ALLOWS_MOUSE_INPUT:0); }
    std::string getDisplayName() override { return input?"BwmClientFrameInput":"BwmClientFrame"; }
};

bool normalize(CXDGToplevelResource* top) {
    auto w=top->m_window.lock();
    const auto previous=top->m_pendingApply.states;
    std::erase_if(changed,[](const auto& entry){return entry.second.top.expired();});
    std::erase_if(insetOnly,[](const auto& entry){return entry.second.expired();});
    std::erase_if(tiledProbed,[](const auto& entry){return entry.second.expired();});
    if (clientWindow(w) && floating(w) && !constrained(w)) {
        BwmCsd::ClientBufferMetrics cm{};
        const auto rawMode=bufferMode(w,false,&cm);
        if (rawMode==BwmCsd::ClientBufferMode::ResizeInsetOnly) {
            insetOnly[top]=top->m_self;
        } else if (!insetOnly.contains(top) && !tiledProbed.contains(top) &&
                   BwmCsd::isChromiumAsymmetricShadow(cm)) {
            tiledProbed[top]=top->m_self;
            insetOnly[top]=top->m_self;
        }
        const bool knownInset=insetOnly.contains(top);
        // Do not strip TILED_* before the window is mapped and its first buffer can be
        // classified; refreshClientFrame() reconciles immediately on map/commit.
        const bool keepTiled=knownInset || !w->m_isMapped;
        std::erase_if(top->m_pendingApply.states, [top,keepTiled](auto s) {
            const bool tiled=s==XDG_TOPLEVEL_STATE_TILED_LEFT || s==XDG_TOPLEVEL_STATE_TILED_RIGHT ||
                s==XDG_TOPLEVEL_STATE_TILED_TOP || s==XDG_TOPLEVEL_STATE_TILED_BOTTOM;
            const bool remove=s==XDG_TOPLEVEL_STATE_MAXIMIZED || (tiled && !keepTiled);
            if (remove) {
                auto& record=changed[top];record.top=top->m_self;
                if (std::ranges::find(record.removed,s)==record.removed.end()) record.removed.push_back(s);
            }
            return remove;
        });
        if (knownInset) {
            for (auto s : {XDG_TOPLEVEL_STATE_TILED_LEFT, XDG_TOPLEVEL_STATE_TILED_RIGHT,
                           XDG_TOPLEVEL_STATE_TILED_TOP, XDG_TOPLEVEL_STATE_TILED_BOTTOM}) {
                if (std::ranges::find(top->m_pendingApply.states,s)==top->m_pendingApply.states.end())
                    top->m_pendingApply.states.push_back(s);
            }
        }
    } else if (auto it=changed.find(top);it!=changed.end()) {
        for (auto state:it->second.removed)
            if (std::ranges::find(top->m_pendingApply.states,state)==top->m_pendingApply.states.end())top->m_pendingApply.states.push_back(state);
    }
    return previous!=top->m_pendingApply.states;
}
void schedule(CXDGToplevelResource* top) {
    normalize(top);
    reinterpret_cast<void(*)(CXDGToplevelResource*)>(stateHook->m_original)(top);
}
Vector2D minimum(CXDGToplevelResource* top) {
    auto w=top->m_window.lock();
    if (clientWindow(w) && floating(w) && !constrained(w))
        return {top->m_current.minSize.x>1?top->m_current.minSize.x:0,top->m_current.minSize.y>1?top->m_current.minSize.y:0};
    return reinterpret_cast<Vector2D(*)(CXDGToplevelResource*)>(minHook->m_original)(top);
}
Vector2D maximum(CXDGToplevelResource* top) {
    auto w=top->m_window.lock();
    if (clientWindow(w) && floating(w) && !constrained(w))
        return {top->m_current.maxSize.x>1?top->m_current.maxSize.x:0,top->m_current.maxSize.y>1?top->m_current.maxSize.y:0};
    return reinterpret_cast<Vector2D(*)(CXDGToplevelResource*)>(maxHook->m_original)(top);
}

void commit(Desktop::View::CWindow* raw) {
    auto weak=raw->m_self;
    const auto prevMode=bufferMode(weak.lock(),false);
    reinterpret_cast<void(*)(Desktop::View::CWindow*)>(commitHook->m_original)(raw);
    auto w=weak.lock();
    // Surface commits can change only the resize input margin or the shadow.
    // Keep positioning caches current even if the frame size is unchanged.
    if (clientWindow(w) && w->m_isMapped && !w->isHidden())
        for (auto& deco:w->m_windowDecorations)
            if (auto* frame=dynamic_cast<ClientFrameDecoration*>(deco.get()))frame->updateWindow(w);
    // Remember ResizeInsetOnly unconditionally (including when opened tiled, in another
    // skin, maximized, or before m_isMapped) so later skin/state transitions keep TILED_*.
    if (w && !w->m_isX11 && w->m_xdgSurface && w->m_xdgSurface->m_toplevel) {
        BwmCsd::ClientBufferMetrics cm{};
        const auto rawMode=bufferMode(w,false,&cm);
        if (auto top=w->m_xdgSurface->m_toplevel.lock()) {
            std::erase_if(insetOnly,[](const auto& entry){return entry.second.expired();});
            std::erase_if(tiledProbed,[](const auto& entry){return entry.second.expired();});
            if (rawMode==BwmCsd::ClientBufferMode::ResizeInsetOnly) {
                insetOnly[top.get()]=top;
            } else if (clientWindow(w) && w->m_isMapped && floating(w) && !constrained(w) &&
                       !insetOnly.contains(top.get()) && !tiledProbed.contains(top.get()) &&
                       BwmCsd::isChromiumAsymmetricShadow(cm)) {
                tiledProbed[top.get()]=top;
                insetOnly[top.get()]=top;
                if (normalize(top.get())) top->setSize(top->m_pendingApply.size);
            }
        }
        if (rawMode!=prevMode && g_pGlobalState) {
            for (auto& b:g_pGlobalState->bars)
                if (auto* bar=b.get(); bar && bar->getOwner()==w)
                    bar->updateRules();
            g_pHyprRenderer->damageWindow(w,true);
        }
    }
    if (!clientWindow(w) || !w->m_isMapped || !floating(w) || constrained(w) || w->isHidden() ||
        !w->m_pendingSizeAcks.empty() || g_layoutManager->dragController()->target()==w->layoutTarget())
        return;
    const auto actual=w->m_xdgSurface->m_current.geometry.size();
    if (!std::isfinite(actual.x) || !std::isfinite(actual.y) || actual.x<5 || actual.y<5 || actual.x>16384 || actual.y>16384)
        return;
    const auto current=w->size(Desktop::View::IGeometric::GEOMETRIC_GOAL);
    if (std::abs(actual.x-current.x)<1 && std::abs(actual.y-current.y)<1)
        return;
    // Never force a smaller/larger client geometry through min/max rules.
    if (auto min=w->minSize(); min && (actual.x<min->x || actual.y<min->y)) return;
    if (auto max=w->maxSize(); max && (actual.x>max->x || actual.y>max->y)) return;
    g_pHyprRenderer->damageWindow(w,true);
    w->m_reportedSize=actual;
    w->m_pendingReportedSize=actual;
    w->layoutTarget()->setPositionGlobal(CBox{w->position(Desktop::View::IGeometric::GEOMETRIC_GOAL),actual},
        Layout::TARGET_UPDATE_NO_CLIENT_CONFIGURE);
    w->sizeAnimation()->setValueAndWarp(actual);
    w->updateWindowDecos();
    g_pHyprRenderer->damageWindow(w,true);
    ++adopted;
}

std::optional<BwmCsd::ClientBufferMetrics> bufferMetrics(PHLWINDOW w) {
    if (!w || w->m_isX11 || !w->m_xdgSurface) return {};
    auto surface=w->resource();
    if (!surface || surface->m_current.size.x<=0 || surface->m_current.size.y<=0) return {};
    const auto g=w->m_xdgSurface->m_current.geometry;
    const auto size=surface->m_current.size;
    auto inBox=surface->m_current.effectiveInputRegion().getExtents();
    CRegion combinedOpaque;
    surface->breadthfirst([&](SP<CWLSurfaceResource> s,const Vector2D& offset,void*) {
        if (!s || s->m_current.size.x<=0 || s->m_current.size.y<=0) return;
        auto op=s->m_current.opaque.copy().intersect(CBox{{},s->m_current.size});
        if (s->m_current.texture && s->m_current.texture->m_opaque)
            op=CRegion(CBox{{},s->m_current.size});
        if (!op.empty()) {
            op.translate(offset);
            combinedOpaque.add(op);
        }
    },nullptr);
    const bool hasOpaque=!combinedOpaque.empty();
    // Sample 1 logical px inside each corner so a 1px fractional-scale floor on the
    // right/bottom edge (e.g. Chromium at 1.25x) is not misread as client-rounded corners,
    // while genuine rounded CSD frames (GTK3 5px, Libadwaita 15px) remain outside opaque.
    const double ci=(g.w>=4.0 && g.h>=4.0) ? 1.0 : 0.0;
    const bool opaqueCorners=hasOpaque && g.w>=1 && g.h>=1 &&
        combinedOpaque.containsPoint({std::floor(g.x+ci),std::floor(g.y+ci)}) &&
        combinedOpaque.containsPoint({std::floor(g.x+g.w-1.0-ci),std::floor(g.y+ci)}) &&
        combinedOpaque.containsPoint({std::floor(g.x+ci),std::floor(g.y+g.h-1.0-ci)}) &&
        combinedOpaque.containsPoint({std::floor(g.x+g.w-1.0-ci),std::floor(g.y+g.h-1.0-ci)});
    return BwmCsd::ClientBufferMetrics{size.x,size.y,g.x,g.y,g.w,g.h,inBox.x,inBox.y,inBox.w,inBox.h,hasOpaque,opaqueCorners};
}
BwmCsd::ClientBufferMode bufferMode(PHLWINDOW w,bool requireClientFrames,BwmCsd::ClientBufferMetrics* out) {
    if (requireClientFrames && (!clientWindow(w) || !floating(w) || constrained(w)))
        return BwmCsd::ClientBufferMode::None;
    auto metrics=bufferMetrics(w);
    if (!metrics) return BwmCsd::ClientBufferMode::None;
    if (out) *out=*metrics;
    return BwmCsd::classifyClientBuffer(*metrics);
}
std::optional<CBox> localBuffer(PHLWINDOW w) {
    if (bufferMode(w)!=BwmCsd::ClientBufferMode::VisualShadow) return {};
    const auto g=w->m_xdgSurface->m_current.geometry;
    const auto size=w->resource()->m_current.size;
    return CBox{-g.x,-g.y,size.x,size.y};
}
bool hasInsetBuffer(PHLWINDOW w) {
    return bufferMode(w)!=BwmCsd::ClientBufferMode::None;
}
std::optional<CBox> clientInputBox(PHLWINDOW w) {
    if (!hasInsetBuffer(w))return {};
    const auto g=w->m_xdgSurface->m_current.geometry;
    auto box=w->resource()->m_current.effectiveInputRegion().getExtents();
    box.translate(-g.pos()+w->position(Desktop::View::IGeometric::GEOMETRIC_CURRENT));
    return box;
}
PHLWINDOW surfaceOwner(SP<CWLSurfaceResource> surface) {
    // Follow the protocol tree, never guess an owner by position or class. Popups
    // have a different role and retain their existing global coordinates.
    for (int depth=0;surface && depth<32;++depth) {
        if (auto hl=Desktop::View::CWLSurface::fromResource(surface))
            if (auto w=Desktop::View::CWindow::fromView(hl->view()))return w;
        auto role=dynamicPointerCast<CSubsurfaceRole>(surface->m_role);
        if (!role || !role->m_subsurface)return nullptr;
        surface=role->m_subsurface->m_parent.lock();
    }
    return nullptr;
}
}

std::optional<CBox> clientFrameBox(PHLWINDOW w) {
    auto box=localBuffer(w);
    if (box) {
        const auto scale=w->size(Desktop::View::IGeometric::GEOMETRIC_CURRENT)/w->m_xdgSurface->m_current.geometry.size();
        box->x*=scale.x;box->y*=scale.y;box->w*=scale.x;box->h*=scale.y;
        box->translate(w->position(Desktop::View::IGeometric::GEOMETRIC_CURRENT));
    }
    return box;
}
bool clientHasVisualShadow(PHLWINDOW w) {
    return bufferMode(w,false)==BwmCsd::ClientBufferMode::VisualShadow;
}

void addClientFrame(PHLWINDOW w) {
    HyprlandAPI::addWindowDecoration(PHANDLE,w,makeUnique<ClientFrameDecoration>(w));
    // GTK's resize handles extend beyond xdg geometry, but its shadow does not
    // accept clicks. Only the client's actual input region enlarges hit testing.
    HyprlandAPI::addWindowDecoration(PHANDLE,w,makeUnique<ClientFrameDecoration>(w,true));
}

void refreshClientFrame(PHLWINDOW w) {
    if (!w || !w->m_xdgSurface || !w->m_xdgSurface->m_toplevel) return;
    auto top=w->m_xdgSurface->m_toplevel.lock();
    // The initial forced MAXIMIZED can be queued before mapping/decoration negotiation.
    // Reconcile it as soon as the committed decoration policy becomes known, not only
    // on the next focus change (which otherwise makes the first frame shadowless).
    if (top && normalize(top.get())) top->setSize(top->m_pendingApply.size);
}

namespace {
void restore() {
    requested=false;
    auto records=std::move(changed);changed.clear();
    // Keep live insetOnly entries across config reloads (preReload -> configure):
    // a window that is maximized/minimized during `hyprctl reload` cannot be re-detected
    // as ResizeInsetOnly until it is restored, at which point it would otherwise lose TILED_*.
    std::erase_if(insetOnly,[](const auto& entry){return entry.second.expired();});
    std::erase_if(tiledProbed,[](const auto& entry){return entry.second.expired();});
    for (auto& [_,record]:records)if(auto top=record.top.lock(); top && top->m_owner && top->m_window && top->m_window->m_isMapped) {
        for(auto state:record.removed)
            if(std::ranges::find(top->m_pendingApply.states,state)==top->m_pendingApply.states.end())top->m_pendingApply.states.push_back(state);
        top->setSize(top->m_pendingApply.size);
    }
}
int configure(lua_State* L) {
    luaL_checktype(L,1,LUA_TTABLE);
    lua_getfield(L,1,"enabled");const bool on=lua_toboolean(L,-1);lua_pop(L,1);
    if (!on) restore();else requested=supported;
    for (auto& w:Desktop::windowState()->windows()) {
        refreshClientFrame(w);w->updateWindowDecos();g_pHyprRenderer->damageWindow(w,true);
    }
    lua_pushboolean(L,supported);return 1;
}
}

namespace {
// SurfacePassElement's native opaqueRegion translates by pos+localPos, but the
// CSD texture box also removes xdg geometry's inset (and scales subsurfaces).
// Occlusion must use that SAME box: otherwise an opaque content subsurface hides
// the background under the right/bottom shadow, leaving rectangular cut-outs.
CRegion opaqueRegion(CSurfacePassElement* element) {
    auto& d=element->m_data;
    const auto mode=!d.popup && d.pWindow && surfaceOwner(d.surface)==d.pWindow ? bufferMode(d.pWindow) : BwmCsd::ClientBufferMode::None;
    if (mode!=BwmCsd::ClientBufferMode::None) {
        auto hl=Desktop::View::CWLSurface::fromResource(d.surface);
        const float alpha=d.alpha*d.fadeAlpha*(hl?hl->m_alphaModifier*hl->m_overallOpacity:1.F);
        if (alpha<1.F)return {};
        const auto size=d.surface->m_current.size;
        if (size.x<=0 || size.y<=0)return {};
        const auto box=element->getTexBox();
        auto opaque=d.surface->m_current.opaque.copy().intersect(CBox{{},size});
        // A declared opaque texture is also safe, even without an opaque hint.
        if(d.texture && d.texture->m_opaque)opaque=CRegion(CBox{{},size});
        if (mode==BwmCsd::ClientBufferMode::ResizeInsetOnly && d.surface==d.pWindow->resource()) {
            const auto g=d.pWindow->m_xdgSurface->m_current.geometry;
            opaque.intersect(g).translate(-g.pos());
            opaque.scale(box.size()/g.size());
        } else {
            opaque.scale(box.size()/size);
        }
        opaque.translate(box.pos());
        // Conservative integer bounds: never mark a fractional-scale seam or translucent
        // shadow edge as opaque, which would cause CRenderPass occlusion to flicker/drop it.
        const double ix1=std::ceil(box.x), iy1=std::ceil(box.y);
        const double ix2=std::floor(box.x+box.w), iy2=std::floor(box.y+box.h);
        if (ix2>ix1 && iy2>iy1)
            opaque.intersect(CBox{ix1,iy1,ix2-ix1,iy2-iy1});
        else
            opaque.clear();
        if (mode==BwmCsd::ClientBufferMode::ResizeInsetOnly && !d.dontRound && d.rounding>0) {
            const double scale=d.pMonitor && d.pMonitor->m_scale>0 ? d.pMonitor->m_scale : 1.0;
            const double r=std::ceil(d.rounding/scale)+1.0;
            opaque.intersect(CBox{ix1,iy1+r,std::max(0.0,ix2-ix1),std::max(0.0,iy2-iy1-2.0*r)});
        }
        return opaque;
    }
    return reinterpret_cast<CRegion(*)(CSurfacePassElement*)>(opaqueHook->m_original)(element);
}
void damageSurface(Render::IHyprRenderer* renderer,SP<CWLSurfaceResource> surface,double x,double y,double scale) {
    if (auto w=surfaceOwner(surface);hasInsetBuffer(w)) {
        const auto inset=w->m_xdgSurface->m_current.geometry.pos();
        x-=inset.x*scale;y-=inset.y*scale;
    }
    reinterpret_cast<void(*)(Render::IHyprRenderer*,SP<CWLSurfaceResource>,double,double,double)>(damageHook->m_original)(renderer,surface,x,y,scale);
}
std::optional<CBox> surfaceBox(Desktop::View::CWLSurface* surface) {
    auto box=reinterpret_cast<std::optional<CBox>(*)(Desktop::View::CWLSurface*)>(boxHook->m_original)(surface);
    auto w=surfaceOwner(surface->resource());
    const auto mode=bufferMode(w);
    if (mode==BwmCsd::ClientBufferMode::VisualShadow) {
        if (auto native=clientFrameBox(w)) {
            if(surface->resource()==w->resource())return native;
            if(box)box->translate(-w->m_xdgSurface->m_current.geometry.pos());
        }
    } else if (mode==BwmCsd::ClientBufferMode::ResizeInsetOnly && surface->resource()!=w->resource()) {
        if (box) box->translate(-w->m_xdgSurface->m_current.geometry.pos());
    }
    return box;
}
SP<CWLSurfaceResource> surfaceAt(Desktop::CViewHitTester* self,const Vector2D& pos,PHLWINDOW w,Vector2D& local) {
    if (hasInsetBuffer(w) && !w->hasPopupAt(pos)) {
        // windowSurfaceAt omits the geometry inset, whereas surfaceLocalAt already
        // includes it. Use the same buffer origin for enter and subsequent motion.
        auto [surface,coords]=w->resource()->at(pos-w->position(Desktop::View::IGeometric::GEOMETRIC_GOAL)+
            w->m_xdgSurface->m_current.geometry.pos(),true);
        if (surface) local=coords;
        return surface;
    }
    return reinterpret_cast<SP<CWLSurfaceResource>(*)(Desktop::CViewHitTester*,const Vector2D&,PHLWINDOW,Vector2D&)>(hitHook->m_original)(self,pos,w,local);
}
CBox textureBox(CSurfacePassElement* s) {
    auto& d=s->m_data;
    if (enabled() && d.popup && d.pWindow && !d.pWindow->m_isX11 && d.pWindow->m_xdgSurface) {
        // Hyprland's renderWindow subtracts pWindow->m_xdgSurface->m_current.geometry.pos()
        // from rdata.pos before traversing m_popupHead->breadthfirst(), whereas xdg_positioner,
        // CPopup::coordsGlobal(), hit-testing, and damage all anchor popups to the parent's
        // window geometry. Restore that offset so popups render where input and damage expect them.
        const auto inset=d.pWindow->m_xdgSurface->m_current.geometry.pos();
        if (inset.x!=0.0 || inset.y!=0.0) {
            auto box=reinterpret_cast<CBox(*)(CSurfacePassElement*)>(surfaceHook->m_original)(s);
            box.translate(inset);
            return box;
        }
    }
    if (enabled() && !d.popup && d.pWindow && surfaceOwner(d.surface)==d.pWindow) {
        const auto mode=bufferMode(d.pWindow);
        if (mode!=BwmCsd::ClientBufferMode::None && d.surface!=d.pWindow->resource()) {
            d.squishOversized=false;
            const auto g=d.pWindow->m_xdgSurface->m_current.geometry;
            const bool coversFrame=mode==BwmCsd::ClientBufferMode::ResizeInsetOnly &&
                std::abs(d.localPos.x-g.x)<=2.5 && std::abs(d.localPos.y-g.y)<=2.5 &&
                std::abs(d.surface->m_current.size.x-g.w)<=2.5 && std::abs(d.surface->m_current.size.y-g.h)<=2.5;
            if (coversFrame && d.pMonitor && d.pWindow->rounding()>0) {
                d.dontRound=false;
                d.rounding=static_cast<int>(std::round(d.pWindow->rounding()*d.pMonitor->m_scale));
                d.roundingPower=d.pWindow->roundingPower();
            } else {
                d.dontRound=true;
            }
            auto box=reinterpret_cast<CBox(*)(CSurfacePassElement*)>(surfaceHook->m_original)(s);
            const Vector2D ratio{d.w/g.w,d.h/g.h};
            box.translate(d.localPos*(ratio-Vector2D{1,1})-g.pos()*ratio);
            box.w=d.surface->m_current.size.x*ratio.x;
            box.h=d.surface->m_current.size.y*ratio.y;
            return box;
        }
        if (d.surface==d.pWindow->resource()) {
            if (mode==BwmCsd::ClientBufferMode::VisualShadow) {
                auto buffer=localBuffer(d.pWindow);
                if (buffer) {
                    // A CSD's xdg geometry excludes its shadow, but its buffer does not. Render
                    // that buffer at its own logical size instead of stretching it into the frame.
                    if (d.mainSurface) {
                        d.pos+=buffer->pos();
                        d.mainSurface=false;
                        d.squishOversized=false;
                        d.dontRound=true;
                        ++rendered;
                    }
                    const auto g=d.pWindow->m_xdgSurface->m_current.geometry;
                    const Vector2D ratio{d.w/g.w,d.h/g.h};
                    auto box=reinterpret_cast<CBox(*)(CSurfacePassElement*)>(surfaceHook->m_original)(s);
                    box.x+=g.x*(1-ratio.x);box.y+=g.y*(1-ratio.y);
                    box.w=buffer->w*ratio.x;box.h=buffer->h*ratio.y;
                    return box;
                }
            } else if (mode==BwmCsd::ClientBufferMode::ResizeInsetOnly) {
                // Clip the transparent resize-handle inset to xdg_geometry so theme rounding
                // and KDecoration shadow-only apply cleanly while keeping resize handles in input.
                d.squishOversized=false;
                if (d.pMonitor && d.pWindow->rounding()>0) {
                    d.dontRound=false;
                    d.rounding=static_cast<int>(std::round(d.pWindow->rounding()*d.pMonitor->m_scale));
                    d.roundingPower=d.pWindow->roundingPower();
                }
            }
        }
    }
    return reinterpret_cast<CBox(*)(CSurfacePassElement*)>(surfaceHook->m_original)(s);
}
void textureUV(Render::IElementRenderer* self,PHLWINDOW w,SP<CWLSurfaceResource> surface,PHLMONITOR monitor,
    bool main,const Vector2D& projected,const Vector2D& logical,bool misaligned) {
    const auto mode=surfaceOwner(surface)==w ? bufferMode(w) : BwmCsd::ClientBufferMode::None;
    if (mode==BwmCsd::ClientBufferMode::VisualShadow ||
        (mode==BwmCsd::ClientBufferMode::ResizeInsetOnly && surface!=w->resource())) {
        auto& data=g_pHyprRenderer->m_renderData;
        // Keep the entire client buffer, including during size/scale animation.
        // The native crop-to-configure heuristic would cut its shadow off again.
        if (surface->m_current.viewport.hasSource) {
            const auto box=surface->m_current.viewport.source;
            const auto size=surface->m_current.bufferSize;
            data.primarySurfaceUVTopLeft=box.pos()/size;
            data.primarySurfaceUVBottomRight=(box.pos()+box.size())/size;
        } else {
            data.primarySurfaceUVTopLeft=data.primarySurfaceUVBottomRight={-1,-1};
        }
        return;
    }
    if (mode==BwmCsd::ClientBufferMode::ResizeInsetOnly && surface==w->resource()) {
        auto& data=g_pHyprRenderer->m_renderData;
        const auto g=w->m_xdgSurface->m_current.geometry;
        const auto lsize=surface->m_current.size;
        if (lsize.x>0 && lsize.y>0) {
            if (surface->m_current.viewport.hasSource && surface->m_current.bufferSize.x>0 && surface->m_current.bufferSize.y>0) {
                const auto src=surface->m_current.viewport.source;
                const auto bsize=surface->m_current.bufferSize;
                const Vector2D tl=src.pos()+Vector2D{src.w*(g.x/lsize.x),src.h*(g.y/lsize.y)};
                const Vector2D br=src.pos()+Vector2D{src.w*((g.x+g.w)/lsize.x),src.h*((g.y+g.h)/lsize.y)};
                data.primarySurfaceUVTopLeft=tl/bsize;
                data.primarySurfaceUVBottomRight=br/bsize;
            } else {
                data.primarySurfaceUVTopLeft=g.pos()/lsize;
                data.primarySurfaceUVBottomRight=(g.pos()+g.size())/lsize;
            }
            return;
        }
    }
    reinterpret_cast<void(*)(Render::IElementRenderer*,PHLWINDOW,SP<CWLSurfaceResource>,PHLMONITOR,bool,const Vector2D&,const Vector2D&,bool)>
        (uvHook->m_original)(self,w,surface,monitor,main,projected,logical,misaligned);
}
}

void initClientFrames() {
    HyprlandAPI::addLuaFunction(PHANDLE,"breezebars","client_frames",configure);
    const auto find=[](const char* name,const char* signature)->void* {
        for (auto& f:HyprlandAPI::findFunctionsByName(PHANDLE,name))
            if (f.demangled==signature) return f.address;
        return nullptr;
    };
    auto a=find("scheduleStateApplication","CXDGToplevelResource::scheduleStateApplication()");
    auto b=find("commitWindow","Desktop::View::CWindow::commitWindow()");
    auto c=find("getTexBox","CSurfacePassElement::getTexBox()");
    auto lo=find("layoutMinSize","CXDGToplevelResource::layoutMinSize()");
    auto hi=find("layoutMaxSize","CXDGToplevelResource::layoutMaxSize()");
    auto box=find("getSurfaceBoxGlobal","Desktop::View::CWLSurface::getSurfaceBoxGlobal() const");
    auto opaque=find("opaqueRegion","CSurfacePassElement::opaqueRegion()");
    void* damage=nullptr;
    for (auto& f:HyprlandAPI::findFunctionsByName(PHANDLE,"damageSurface"))
        if(f.demangled.starts_with("Render::IHyprRenderer::damageSurface("))damage=f.address;
    void* hit=nullptr;
    for (auto& f:HyprlandAPI::findFunctionsByName(PHANDLE,"windowSurfaceAt"))
        if(f.demangled.starts_with("Desktop::CViewHitTester::windowSurfaceAt("))hit=f.address;
    void* uv=nullptr;
    for (auto& f:HyprlandAPI::findFunctionsByName(PHANDLE,"calculateUVForSurface"))
        if(f.demangled.starts_with("Render::IElementRenderer::calculateUVForSurface("))uv=f.address;
    if (a && b && c && uv && lo && hi && hit && box && damage && opaque) {
        stateHook=HyprlandAPI::createFunctionHook(PHANDLE,a,reinterpret_cast<void*>(schedule));
        commitHook=HyprlandAPI::createFunctionHook(PHANDLE,b,reinterpret_cast<void*>(commit));
        surfaceHook=HyprlandAPI::createFunctionHook(PHANDLE,c,reinterpret_cast<void*>(textureBox));
        uvHook=HyprlandAPI::createFunctionHook(PHANDLE,uv,reinterpret_cast<void*>(textureUV));
        minHook=HyprlandAPI::createFunctionHook(PHANDLE,lo,reinterpret_cast<void*>(minimum));
        maxHook=HyprlandAPI::createFunctionHook(PHANDLE,hi,reinterpret_cast<void*>(maximum));
        hitHook=HyprlandAPI::createFunctionHook(PHANDLE,hit,reinterpret_cast<void*>(surfaceAt));
        boxHook=HyprlandAPI::createFunctionHook(PHANDLE,box,reinterpret_cast<void*>(surfaceBox));
        damageHook=HyprlandAPI::createFunctionHook(PHANDLE,damage,reinterpret_cast<void*>(damageSurface));
        opaqueHook=HyprlandAPI::createFunctionHook(PHANDLE,opaque,reinterpret_cast<void*>(opaqueRegion));
        supported=stateHook && commitHook && surfaceHook && uvHook && minHook && maxHook && hitHook && boxHook && damageHook && opaqueHook && stateHook->hook() && commitHook->hook() && surfaceHook->hook() && uvHook->hook() && minHook->hook() && maxHook->hook() && hitHook->hook() && boxHook->hook() && damageHook->hook() && opaqueHook->hook();
    }
    if (!supported) {
        if (stateHook) stateHook->unhook();
        if (commitHook) commitHook->unhook();
        if (surfaceHook) surfaceHook->unhook();
        if (uvHook) uvHook->unhook();
        if (minHook) minHook->unhook();
        if (maxHook) maxHook->unhook();
        if (hitHook) hitHook->unhook();
        if (boxHook) boxHook->unhook();
        if (damageHook) damageHook->unhook();
        if (opaqueHook) opaqueHook->unhook();
    }
    preReload=Event::bus()->m_events.config.preReload.listen([]{restore();});
    command=HyprlandAPI::registerHyprCtlCommand(PHANDLE,SHyprCtlCommand{.name="breezebars-client-frame",.exact=true,
        .fn=[](eHyprCtlOutputFormat,std::string) {
            std::string windows;
            for(auto& [_,record]:changed)if(auto top=record.top.lock())if(auto w=top->m_window.lock()) {
                if (!w->m_xdgSurface)continue;
                const auto g=w->m_xdgSurface->m_current.geometry;
                const auto size=w->size(Desktop::View::IGeometric::GEOMETRIC_GOAL);
                const auto reported=w->getReportedSize();
                BwmCsd::ClientBufferMetrics m{};
                const auto mode=bufferMode(w,true,&m);
                const char* modeStr=mode==BwmCsd::ClientBufferMode::VisualShadow?"visual-shadow":
                    (mode==BwmCsd::ClientBufferMode::ResizeInsetOnly?"resize-inset":"none");
                const bool isInsetOnly=insetOnly.contains(top.get());
                if(!windows.empty())windows+=",";
                windows+=std::format(R"({{"address":"0x{:x}","pid":{},"mode":"{}","insetOnly":{},"window":[{},{}],"surface":[{},{}],"geometry":[{},{},{},{}],"input":[{},{},{},{}],"opaqueCorners":{},"reported":[{},{}]}})",
                    reinterpret_cast<uintptr_t>(w.get()),w->getPID(),modeStr,isInsetOnly,size.x,size.y,m.surfW,m.surfH,g.x,g.y,g.w,g.h,m.inX,m.inY,m.inW,m.inH,m.opaqueCoversCorners,reported.x,reported.y);
            }
            return std::format("{{\"version\":1,\"surfaceRegionsVersion\":1,\"resizeInsetVersion\":5,\"supported\":{},\"enabled\":{},\"adopted\":{},\"rendered\":{},\"windows\":[{}]}}",supported,requested,adopted,rendered,windows);
        }});
}
void finishClientFrames() {
    // At compositor teardown some xdg resources have already lost their owner.
    // Reload/explicit disable restore the live protocol; exit only releases state.
    requested=false;changed.clear();insetOnly.clear();tiledProbed.clear();preReload.reset();
    supported=false;
    if (stateHook) HyprlandAPI::removeFunctionHook(PHANDLE,stateHook);
    if (commitHook) HyprlandAPI::removeFunctionHook(PHANDLE,commitHook);
    if (surfaceHook) HyprlandAPI::removeFunctionHook(PHANDLE,surfaceHook);
    if (uvHook) HyprlandAPI::removeFunctionHook(PHANDLE,uvHook);
    if (minHook) HyprlandAPI::removeFunctionHook(PHANDLE,minHook);
    if (maxHook) HyprlandAPI::removeFunctionHook(PHANDLE,maxHook);
    if (hitHook) HyprlandAPI::removeFunctionHook(PHANDLE,hitHook);
    if (boxHook) HyprlandAPI::removeFunctionHook(PHANDLE,boxHook);
    if (damageHook) HyprlandAPI::removeFunctionHook(PHANDLE,damageHook);
    if (opaqueHook) HyprlandAPI::removeFunctionHook(PHANDLE,opaqueHook);
    stateHook=commitHook=surfaceHook=uvHook=minHook=maxHook=hitHook=boxHook=damageHook=opaqueHook=nullptr;
    if (command) HyprlandAPI::unregisterHyprCtlCommand(PHANDLE,command);
    command.reset();
}
