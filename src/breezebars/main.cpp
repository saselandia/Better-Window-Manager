#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#define WLR_USE_UNSTABLE

#include <unistd.h>
#include <elf.h>
#include </usr/include/link.h>
#include <dlfcn.h>

#define protected public
#include <hyprutils/signal/Signal.hpp>
#undef protected

#include <any>
#include <hyprland/src/desktop/state/WindowState.hpp>
#include <hyprland/src/desktop/state/ViewState.hpp>
#include <hyprland/src/desktop/state/ViewHitTester.hpp>
#include <hyprland/src/state/MonitorState.hpp>
#include <hyprland/src/managers/fullscreen/FullscreenController.hpp>
#include <hyprland/src/Compositor.hpp>
#include <hyprland/src/desktop/view/Window.hpp>
#include <hyprland/src/render/decorations/DecorationPositioner.hpp>
#include <hyprland/src/config/ConfigManager.hpp>
#include <hyprland/src/config/shared/parserUtils/ParserUtils.hpp>
#include <hyprland/src/render/Renderer.hpp>
#include <hyprland/src/event/EventBus.hpp>
#include <hyprland/src/desktop/rule/windowRule/WindowRuleEffectContainer.hpp>
#include <hyprland/src/config/lua/bindings/LuaBindingsInternal.hpp>
#include <hyprland/src/config/lua/types/LuaConfigColor.hpp>

#include <hyprutils/string/VarList.hpp>

#include <algorithm>
#include <set>

#include "barDeco.hpp"
#include "CSDDetect.hpp"
#include "CsdMove.hpp"
#include "SquareTop.hpp"
#include "TraditionalDrag.hpp"
#include "KWinSnap.hpp"
#include <hyprland/src/xwayland/XWayland.hpp>
#include <hyprland/src/xwayland/XSurface.hpp>
#include <hyprland/src/protocols/XDGShell.hpp>
#include <hyprland/src/config/shared/actions/ConfigActions.hpp>
#include <hyprland/src/managers/KeybindManager.hpp>
#include <hyprland/src/managers/input/InputManager.hpp>
#include <hyprland/src/desktop/state/FocusState.hpp>
#include "globals.hpp"
#include <hyprland/src/pointer/PointerController.hpp>
#include <hyprland/src/layout/LayoutManager.hpp>
#include "DecoClient.hpp"
#include "barRemote.hpp"
#include "KdeShadow.hpp"
#include "ClientFrame.hpp"
#include "KWinScale.hpp"
#include "KWinBlur.hpp"

extern "C" {
#include <lua.h>
#include <lauxlib.h>
}

// Quita sólo las etiquetas de encaje (snapped, snapped_<borde>, quick-tile.py). Antes se borraban
// todas las de la ventana, también las que ponen otros (reglas, scripts, modos de workspace).
static void clearSnapTags(PHLWINDOW window) {
    if (!window || !window->m_ruleApplicator)
        return;
    std::vector<std::string> snapTags;
    for (auto tag : window->m_ruleApplicator->m_tagKeeper.getTags()) {
        if (tag.ends_with('*'))
            continue; // las de reglas no se quitan a mano
        // y las de maximizado de kwin-window.py (F8): mover una ventana maximizada la restaura, como KWin
        if (tag == "snapped" || tag.starts_with("snapped_") || tag.starts_with("bwm-max"))
            snapTags.push_back(tag);
    }
    for (const auto& tag : snapTags)
        Config::Actions::tag("-" + tag, window);
}

// Do NOT change this function.
APICALL EXPORT std::string PLUGIN_API_VERSION() {
    return HYPRLAND_API_VERSION;
}

static void onNewWindow(PHLWINDOW window) {
    if (!g_pGlobalState || !Desktop::View::validMapped(window))
        return;

    if (std::ranges::any_of(window->m_windowDecorations, [](const auto& d) { return d->getDisplayName() == "Breezebar"; }))
        return;

    auto bar = makeUnique<CHyprBar>(window);
    g_pGlobalState->bars.emplace_back(bar);
    bar->m_self = bar;
    WP<CHyprBar> weak = bar;
    HyprlandAPI::addWindowDecoration(PHANDLE, window, std::move(bar));
    // Sombra de la decoración de KDE (sólo se dibuja con bwm-decorator)
    HyprlandAPI::addWindowDecoration(PHANDLE, window, makeUnique<CBreezeShadow>(window, weak));
    HyprlandAPI::addWindowDecoration(PHANDLE, window, makeUnique<CBreezeResizeOnly>(window, weak));
    addClientFrame(window);
}

// F7: one authoritative frame snapshot for IPC and placement.lua. Addresses always carry PID.
struct SFrameSnapshot {
    SDecoDetection detection;
    bool visible=false;
    double left=0,top=0,right=0,bottom=0;
    BwmDeco::SExtents resizeOnly; // KDecoration resizeOnlyBorders added to the input region
    std::string kind="none";
    std::string shadow="none"; // "kde" (decoration), "shadow-only" (CSD window), "none"
    bool active=false;         // KWin activeWindow (keyboard on a layer/lock deactivates)
};
static SFrameSnapshot frameSnapshot(PHLWINDOW w) {
    SFrameSnapshot s;s.detection=detectDecorations(w);
    if(!g_pGlobalState||!g_pGlobalState->config.enabled->value())return s;
    for(auto& b:g_pGlobalState->bars)if(b&&b->getOwner()==w) {
        b->updateRules();s.visible=!b->m_hidden;
        if(s.visible) {
            const auto info=b->getPositioningInfo();
            s.left=info.desiredExtents.topLeft.x;s.top=info.desiredExtents.topLeft.y;
            s.right=info.desiredExtents.bottomRight.x;s.bottom=info.desiredExtents.bottomRight.y;
            s.kind=b->remoteActive()?"kde":"flat";
            s.resizeOnly=b->inputExtents();
        }
        if(b->shadowReady())s.shadow=b->remoteActive()?"kde":"shadow-only";
        if(auto surface=w->resource();surface && hasKdeShadow(surface.get()) && !b->remoteActive())
            s.shadow=w->m_isX11?"x11-protocol":"wayland-protocol";
        if(clientFrameBox(w))s.shadow="client-buffer";
        s.active=b->keyboardActive();
        break;
    }
    return s;
}
// Metadata is read from native objects, never inferred from an application-name list.
struct SWindowMetadata { std::string role; bool known=false,parent=false; uint32_t mask=1; };
static SWindowMetadata windowMetadata(PHLWINDOW w) {
    SWindowMetadata result;
    auto& [role,known,parent,mask]=result;
    if(w->m_isX11) {
        if(auto x=w->m_xwaylandSurface.lock()) {
            known=true;parent=x->m_transient||bool(x->m_parent);role=x->m_role;
            const std::pair<const char*,uint32_t> types[]={
                {"NORMAL",1},{"DESKTOP",2},{"DOCK",4},{"TOOLBAR",8},{"MENU",16},{"DIALOG",32},
                {"OVERRIDE",64},{"TOPMENU",128},{"UTILITY",256},{"SPLASH",512},
                {"DROPDOWN_MENU",1024},{"POPUP_MENU",2048},{"TOOLTIP",4096},{"NOTIFICATION",8192},
                {"COMBO",16384},{"DND",32768}};
            for(auto [name,bit]:types) {
                auto it=HYPRATOMS.find(std::string("_NET_WM_WINDOW_TYPE_")+name);
                if(it!=HYPRATOMS.end()&&std::ranges::find(x->m_atoms,it->second)!=x->m_atoms.end()){mask=bit;break;}
            }
        }
    } else if(auto surf=w->m_xdgSurface.lock())if(auto top=surf->m_toplevel.lock()) {
        known=true;parent=bool(top->m_parent);mask=parent?32:1;
    }
    return result;
}
// Explicitly enabled by the traditional skin adapter; off again before each config reload.
static bool s_traditionalDragFit=false;
static double s_traditionalDragMargin=10;
struct STraditionalDragMemory { PHLWINDOWREF window; BwmTraditional::DragMemory size; };
static std::vector<STraditionalDragMemory> s_traditionalDragSizes;
static void forgetTraditionalDrag(PHLWINDOW w) {
    std::erase_if(s_traditionalDragSizes,[&](const auto& record){return !record.window.lock()||record.window.lock()==w;});
}
static int luaTraditionalDragFit(lua_State* L) {
    luaL_checktype(L,1,LUA_TTABLE);
    lua_getfield(L,1,"enabled");s_traditionalDragFit=lua_toboolean(L,-1);lua_pop(L,1);
    if(!s_traditionalDragFit)s_traditionalDragSizes.clear();
    lua_getfield(L,1,"margin");
    const double margin=lua_isnumber(L,-1)?lua_tonumber(L,-1):10;lua_pop(L,1);
    s_traditionalDragMargin=std::isfinite(margin)?std::clamp(margin,0.,100.):10;
    return 0;
}
void bwmFitTraditionalDrag(PHLWINDOW w,const Vector2D& pointer) {
    auto& drag=g_layoutManager->dragController();
    // Also observe the native resize path, including Alt+right button. Even a resize that
    // ends at the old dimensions expresses a new manual choice.
    if(drag&&(drag->mode()==MBIND_RESIZE||drag->mode()==MBIND_RESIZE_FORCE_RATIO||drag->mode()==MBIND_RESIZE_BLOCK_RATIO)&&drag->target()&&drag->target()->window()==w) {
        forgetTraditionalDrag(w);return;
    }
    if(!s_traditionalDragFit||!g_pGlobalState||!g_pGlobalState->config.enabled->value()||
       !Desktop::View::validMapped(w)||!w->m_isFloating||w->m_pinned||w->isHidden()||
       Fullscreen::controller()->isFullscreen(w)||!w->m_workspace||w->m_workspace->m_id<=0||w->m_workspace->m_id==99)return;
    if(Fullscreen::controller()->hasFullscreen(w->m_workspace)&&!w->isAllowedOverFullscreen())return;
    auto& rules=*w->m_ruleApplicator;
    const auto& tags=rules.m_tagKeeper;
    if(!tags.isTagged("bwm-fit-drag")||tags.isTagged("bwm-keep-geometry")||tags.isTagged("bwm-ignore-kwin-rules")||
       tags.isTagged("snapped")||rules.static_.size||rules.static_.position||rules.static_.center.value_or(false))return;
    for(const auto& tag:tags.getTags())
        if(tag.starts_with("snapped_")||tag.starts_with("bwm-max")||tag.starts_with("bwm-kwin-rule-size-")||
           tag.starts_with("bwm-kwin-rule-position-")||tag.starts_with("bwm-kwin-rule-screen-"))return;
    const auto metadata=windowMetadata(w);
    if(!metadata.known||metadata.mask!=1||metadata.parent||w->isModal()||w->isX11OverrideRedirect())return;
    if(!drag||drag->mode()!=MBIND_MOVE||!drag->target()||drag->target()->window()!=w)return;
    // Mouse keybind processing resets this flag after beginning a modifier drag. With a
    // disabled threshold (0), native motion never sets it again; the active move is enough.
    static auto dragThreshold=CConfigValue<Config::INTEGER>("binds:drag_threshold");
    if(*dragThreshold>0&&!drag->dragThresholdReached())return;
    const auto mon=State::monitorState()->query().vec(pointer).run();
    if(!mon)return;
    auto area=mon->m_reservedArea.apply(CBox{mon->m_position,mon->m_size});
    area.x+=s_traditionalDragMargin;area.y+=s_traditionalDragMargin;
    area.w-=2*s_traditionalDragMargin;area.h-=2*s_traditionalDragMargin;
    const auto frame=frameSnapshot(w);
    if(!frame.detection.ready)return;
    const auto box=w->layoutTarget()->position();
    const auto lo=w->minSize().value_or(Vector2D{1,1}),hi=w->maxSize().value_or(Vector2D{1e9,1e9});
    if(hi.x<=lo.x&&hi.y<=lo.y)return;
    std::erase_if(s_traditionalDragSizes,[](const auto& record){return !Desktop::View::validMapped(record.window.lock());});
    auto record=std::ranges::find_if(s_traditionalDragSizes,[&](const auto& record){return record.window.lock()==w;});
    if(record==s_traditionalDragSizes.end())record=s_traditionalDragSizes.insert(s_traditionalDragSizes.end(),{w,{}});
    const auto next=record->size.adapt({box.x,box.y,box.w,box.h},{area.x,area.y,area.w,area.h},
        {frame.left,frame.top,frame.right,frame.bottom},{pointer.x,pointer.y},{lo.x,lo.y},{hi.x,hi.y});
    if(!next)return;
    const CBox target{next->x,next->y,next->w,next->h};
    g_pHyprRenderer->damageWindow(w,true);
    w->layoutTarget()->setPositionGlobal(target);
    g_layoutManager->setTargetGeom(target,w->layoutTarget());
    w->layoutTarget()->warpPositionSize(); // synchronous size/position: never start a resize animation
    // Public API rebases the held move onto the new box without ending/restarting it. Keeps
    // drag mode, threshold, device grab and pointer capture; next motion cannot undo the anchor.
    drag->updateDragWindow();
    w->updateWindowDecos();
    g_pHyprRenderer->damageWindow(w,true);
}
static std::string kdeMetadata(PHLWINDOW w) {
    const auto [role,known,parent,mask]=windowMetadata(w);
    return std::format("{{\"known\":{},\"role\":\"{}\",\"parent\":{},\"typeMask\":{}}}",known,escapeJSONStrings(role),parent,mask);
}
static std::string csdReport(eHyprCtlOutputFormat format,std::string) {
    const bool json=format==FORMAT_JSON;
    std::string out=json?"{\"version\":1,\"api\":\"breezebars-csd\",\"enabled\":"+std::string(g_pGlobalState->config.enabled->value()?"true":"false")+",\"windows\":[":std::format("bwm-decorator: {} | csd-api=1\n",g_pDecoClient?g_pDecoClient->status():"no client");
    bool first=true;
    for(auto& w:Desktop::windowState()->windows()) {
        if(!w->m_isMapped)continue;
        auto s=frameSnapshot(w);const auto& d=s.detection;
        const auto address=std::format("0x{:x}",reinterpret_cast<uintptr_t>(w.get()));
        auto reason=!g_pGlobalState->config.enabled->value()?"skin inactive: breezebars disabled":d.reason;
        if(json) {
            if(!first)out+=",";first=false;
            out+=std::format(R"({{"address":"{}","pid":{},"class":"{}","title":"{}","visible":{},"ready":{},"reason":"{}","kind":"{}","shadow":"{}","active":{},"xdgRequested":{},"kdeRequested":{},"sent":{},"applied":{},"observed":{{"x11":{},"xdg":{},"kde":{},"kdeExplicit":{},"gtkFrameExtents":{},"motifNoBorder":{},"special":{},"noBar":{},"decorate":{},"fullscreen":{}}},"borders":{{"left":{},"top":{},"right":{},"bottom":{}}}}})",
                address,w->getPID(),escapeJSONStrings(w->m_class),escapeJSONStrings(w->m_title),s.visible,d.ready,escapeJSONStrings(reason),s.kind,s.shadow,s.active,d.xdgRequested,d.kdeRequested,d.sent,d.applied,d.observed.x11,d.observed.xdg,d.observed.kde,d.observed.kdeExplicit,d.observed.gtkFrameExtents,d.observed.motifNoBorder,d.observed.overrideRedirect||d.observed.x11Special,d.observed.noBar,d.observed.decorate,d.observed.fullscreen,s.left,s.top,s.right,s.bottom);
            out.pop_back();out+=std::format(",\"resizeOnly\":{{\"left\":{},\"top\":{},\"right\":{},\"bottom\":{}}}",
                s.resizeOnly.left,s.resizeOnly.top,s.resizeOnly.right,s.resizeOnly.bottom);
            out+=",\"kdeMetadata\":"+kdeMetadata(w)+
                std::format(",\"gtkShadowExtents\":{},\"shadowAllowed\":{}",d.observed.gtkShadowExtents,
                    !w->m_ruleApplicator->noShadow().valueOrDefault() && d.observed.decorate && !d.observed.fullscreen)+"}";
        } else out+=std::format("{} | {} | barra={} ({}) | address={} pid={} | xdg={} kde={} sent={} applied={} | {}\n",w->m_class,w->m_title.substr(0,40),s.visible?"si":"no",s.kind,address,w->getPID(),d.xdgRequested,d.kdeRequested,d.sent,d.applied,reason);
    }
    if(json)out+="]}";
    return out;
}
static int luaSnapConfig(lua_State* L) {
    luaL_checktype(L,1,LUA_TTABLE);
    auto number=[&](const char* key,double fallback,double low,double high){lua_getfield(L,1,key);double n=lua_isnumber(L,-1)?lua_tonumber(L,-1):fallback;lua_pop(L,1);return std::isfinite(n)?std::clamp(n,low,high):fallback;};
    auto boolean=[&](const char* key,bool fallback){lua_getfield(L,1,key);bool b=lua_isboolean(L,-1)?lua_toboolean(L,-1):fallback;lua_pop(L,1);return b;};
    g_kwinSnapZones={number("border",10,0,1000),number("window",10,0,1000),number("center",0,0,1000),boolean("overlapOnly",false)};
    g_kwinCornerRatio=number("cornerRatio",.25,0,.5);
    g_kwinQuickTile=boolean("quickTile",true);g_kwinMaximize=boolean("maximize",true);
    return 0;
}
static int luaSnapTiles(lua_State* L) {
    luaL_checktype(L,1,LUA_TTABLE);g_kwinCustomTiles.clear();
    size_t count=std::min<size_t>(lua_rawlen(L,1),4096);
    for(size_t i=1;i<=count;i++) {
        lua_rawgeti(L,1,i);
        if(!lua_istable(L,-1)){lua_pop(L,1);continue;}
        SCustomTile tile;
        lua_getfield(L,-1,"description");if(lua_isstring(L,-1))tile.description=lua_tostring(L,-1);lua_pop(L,1);
        auto num=[&](const char* field,double def){lua_getfield(L,-1,field);double n=lua_isnumber(L,-1)?lua_tonumber(L,-1):def;lua_pop(L,1);return n;};
        tile.workspace=num("workspace",1);tile.rect={num("x",0),num("y",0),num("width",1),num("height",1)};tile.padding=num("padding",4);
        auto r=tile.rect;
        if(std::isfinite(r.x)&&std::isfinite(r.y)&&std::isfinite(r.w)&&std::isfinite(r.h)&&r.x>=0&&r.y>=0&&r.w>0&&r.h>0&&r.right()<=1.00001&&r.bottom()<=1.00001&&tile.padding>=0&&tile.padding<=100&&tile.workspace>0)g_kwinCustomTiles.push_back(tile);
        lua_pop(L,1);
    }
    return 0;
}
// Lets the Breeze rules leave no_blur to this plugin (only windows that do not ask for blur).
static int luaBlurOnRequest(lua_State* L) {
    lua_pushboolean(L, true);
    return 1;
}

static int luaDecoration(lua_State* L) {
    const std::string address=luaL_checkstring(L,1);
    const pid_t pid=lua_gettop(L)>1?luaL_checkinteger(L,2):0;
    for(auto& w:Desktop::windowState()->windows()) {
        if(!w->m_isMapped||std::format("0x{:x}",reinterpret_cast<uintptr_t>(w.get()))!=address||(pid&&w->getPID()!=pid))continue;
        // Lua window.open listeners may run before the plugin's open listener. Attach once first.
        onNewWindow(w);
        auto s=frameSnapshot(w);
        lua_newtable(L);
        lua_pushboolean(L,s.visible);lua_setfield(L,-2,"visible");
        lua_pushboolean(L,s.detection.ready);lua_setfield(L,-2,"ready");
        lua_pushinteger(L,w->getPID());lua_setfield(L,-2,"pid");
        lua_pushstring(L,s.detection.reason.c_str());lua_setfield(L,-2,"reason");
        lua_newtable(L);
        for(auto [key,value]:{std::pair{"left",s.left},{"top",s.top},{"right",s.right},{"bottom",s.bottom}}) {lua_pushnumber(L,value);lua_setfield(L,-2,key);}
        lua_setfield(L,-2,"borders");
        // Read-only placement authority: never guess a dialog from PID or a drag from motion.
        // All queries stay in-process; no X roundtrip, file IO or synchronous external action.
        const auto metadata=windowMetadata(w);
        const auto lo=w->minSize().value_or(Vector2D{1,1});
        const auto hi=w->maxSize().value_or(Vector2D{1e9,1e9});
        const auto& rules=w->m_ruleApplicator->static_;
        const auto drag=g_layoutManager->dragController()->target();
        lua_newtable(L);
        auto boolean=[&](const char* key,bool value){lua_pushboolean(L,value);lua_setfield(L,-2,key);};
        boolean("liveFit",true);
        boolean("normal",metadata.known&&metadata.mask==1&&!w->isModal()&&!w->isX11OverrideRedirect());
        boolean("parent",metadata.parent);
        boolean("fixed",hi.x<=lo.x&&hi.y<=lo.y);
        boolean("interactive",g_pInputManager->hasHeldButtons()||(drag&&drag->window()==w));
        boolean("explicitGeometry",rules.size.has_value()||rules.position.has_value()||rules.center.value_or(false));
        for(auto [key,value]:{std::pair{"minWidth",lo.x},{"minHeight",lo.y},{"maxWidth",hi.x},{"maxHeight",hi.y}}) {
            lua_pushnumber(L,value);lua_setfield(L,-2,key);
        }
        lua_setfield(L,-2,"geometry");return 1;
    }
    lua_pushnil(L);return 1;
}

static void onPreConfigReload() {
    s_traditionalDragFit=false;
    s_traditionalDragSizes.clear();
    if (!g_pGlobalState)
        return;
    g_pGlobalState->buttons.clear();
    hideSnapPreview();
    clearKWinTarget();
    g_kwinResizeWindow.reset();
    g_kwinAfterInput.reset();
}

static void onConfigReloaded() {
    if (!g_pGlobalState)
        return;
    for (auto& b : g_pGlobalState->bars) {
        if (!b)
            continue;

        b->onConfigReloaded();
    }
}

static void onUpdateWindowRules(PHLWINDOW window) {
    if (!g_pGlobalState)
        return;
    const auto BARIT = std::find_if(g_pGlobalState->bars.begin(), g_pGlobalState->bars.end(), [window](const auto& bar) { return bar->getOwner() == window; });

    if (BARIT == g_pGlobalState->bars.end())
        return;

    (*BARIT)->updateRules();
    window->updateWindowDecos();
}

Hyprlang::CParseResult onNewButton(const char* K, const char* V) {
    std::string                 v = V;
    Hyprutils::String::CVarList vars(v);

    Hyprlang::CParseResult      result;

    // hyprbars-button = bgcolor, size, icon, action, fgcolor

    if (vars[0].empty() || vars[1].empty()) {
        result.setError("bgcolor and size cannot be empty");
        return result;
    }

    float size = 10;
    try {
        size = std::stof(vars[1]);
    } catch (std::exception& e) {
        result.setError("failed to parse size");
        return result;
    }

    bool userfg  = false;
    auto fgcolor = Config::ParserUtils::parseColor("rgb(ffffff)");
    auto bgcolor = Config::ParserUtils::parseColor(vars[0]);

    if (!bgcolor) {
        result.setError("invalid bgcolor");
        return result;
    }

    if (vars.size() == 5) {
        userfg  = true;
        fgcolor = Config::ParserUtils::parseColor(vars[4]);
    }

    if (!fgcolor) {
        result.setError("invalid fgcolor");
        return result;
    }

    SHyprButton button{vars[3], userfg, *fgcolor, *bgcolor, size, vars[2]};
    if (button.icon.starts_with("breeze:"))
        button.breezeKind = button.icon.substr(7);
    g_pGlobalState->buttons.push_back(std::move(button));

    for (auto& b : g_pGlobalState->bars) {
        b->m_bButtonsDirty = true;
    }

    return result;
}

int newLuaButton(lua_State* L) {
    if (!lua_istable(L, 1))
        return Config::Lua::Bindings::Internal::configError(L, "add_button: expected a table { bg_color, fg_color, size, icon, action }");

    SHyprButton button;

    {
        Hyprutils::Utils::CScopeGuard x([L] { lua_pop(L, 1); });

        lua_getfield(L, 1, "bg_color");

        Config::Lua::CLuaConfigColor parser(0);
        auto                         err = parser.parse(L);
        if (err.errorCode != Config::Lua::PARSE_ERROR_OK)
            return Config::Lua::Bindings::Internal::configError(L, "add_button: failed to parse bg_color");

        button.bgcol = parser.parsed();
    }

    {
        Hyprutils::Utils::CScopeGuard x([L] { lua_pop(L, 1); });

        lua_getfield(L, 1, "fg_color");

        Config::Lua::CLuaConfigColor parser(0);
        auto                         err = parser.parse(L);
        if (err.errorCode != Config::Lua::PARSE_ERROR_OK)
            return Config::Lua::Bindings::Internal::configError(L, "add_button: failed to parse fg_color");

        button.fgcol = parser.parsed();
    }

    {
        Hyprutils::Utils::CScopeGuard x([L] { lua_pop(L, 1); });

        lua_getfield(L, 1, "size");

        if (!lua_isnumber(L, -1))
            return Config::Lua::Bindings::Internal::configError(L, "add_button: size must be an integer");

        button.size = lua_tointeger(L, -1);
    }

    {
        Hyprutils::Utils::CScopeGuard x([L] { lua_pop(L, 1); });

        lua_getfield(L, 1, "icon");

        if (!lua_isstring(L, -1))
            return Config::Lua::Bindings::Internal::configError(L, "add_button: icon must be a string");

        button.icon = lua_tostring(L, -1);
        if (button.icon.starts_with("breeze:"))
            button.breezeKind = button.icon.substr(7);
    }

    {
        Hyprutils::Utils::CScopeGuard x([L] { lua_pop(L, 1); });

        lua_getfield(L, 1, "action");

        if (!lua_isstring(L, -1))
            return Config::Lua::Bindings::Internal::configError(L, "add_button: action must be a string");

        button.cmd = lua_tostring(L, -1);
    }

    g_pGlobalState->buttons.push_back(std::move(button));

    for (auto& b : g_pGlobalState->bars) {
        b->m_bButtonsDirty = true;
    }

    return 0;
}


static bool         s_bAltDragging       = false;
static PHLWINDOWREF s_pAltDraggedWindow;
static PHLWINDOWREF s_pNativeDraggedWindow;
static PHLWINDOWREF s_pNativeResizedWindow;
static bool         s_bHasLastDraggedBox = false;
static CBox         s_lastDraggedBox;

static bool s_leftHeld = false;

static Layout::eRectCorner ewmhResizeCorner(uint32_t direction) {
    switch (direction) {
        case 0: return Layout::CORNER_TOPLEFT;
        case 1: return Layout::CORNER_TOP;
        case 2: return Layout::CORNER_TOPRIGHT;
        case 3: return Layout::CORNER_RIGHT;
        case 4: return Layout::CORNER_BOTTOMRIGHT;
        case 5: return Layout::CORNER_BOTTOM;
        case 6: return Layout::CORNER_BOTTOMLEFT;
        case 7: return Layout::CORNER_LEFT;
        default: return Layout::CORNER_NONE;
    }
}

// Electron/GTK XWayland request move/resize via EWMH. Hyprland 0.56.2 advertises this
// atom but ignores its ClientMessage. Honor it without forcing an extra SSD bar.
void handleClientMoveResize(PHLWINDOW window, uint32_t direction, uint32_t button) {
    if (!g_pGlobalState || !g_pGlobalState->config.enabled->value() || !window || !g_layoutManager)
        return;
    if (direction == 11) { // _NET_WM_MOVERESIZE_CANCEL: only cancel this window's drag.
        auto target = g_layoutManager->dragController()->target();
        if (target && target->window() == window &&
            (s_pNativeDraggedWindow.lock() == window || s_pNativeResizedWindow.lock() == window)) {
            g_layoutManager->endDragTarget();
            s_pNativeDraggedWindow.reset();
            s_pNativeResizedWindow.reset();
            hideSnapPreview();
        }
        return;
    }
    auto hit = Desktop::CViewHitTester{*Desktop::viewState()}.windowAt(
        g_pInputManager->getMouseCoordsInternal(), Desktop::View::RESERVED_EXTENTS | Desktop::View::INPUT_EXTENTS | Desktop::View::ALLOW_FLOATING);
    const bool validMapped = Desktop::View::validMapped(window);
    const bool floating    = window->m_isFloating;
    const bool fullscreen  = Fullscreen::controller()->isFullscreen(window);
    const bool underPtr    = hit == window;
    const bool isMove      = BwmCsd::acceptMoveRequest(direction, button, s_leftHeld, validMapped, floating, fullscreen, underPtr);
    const bool isResize    = BwmCsd::acceptResizeRequest(direction, button, s_leftHeld, validMapped, floating, fullscreen, underPtr);
    if (!isMove && !isResize)
        return;
    if (g_layoutManager->dragController()->target())
        return; // A native Wayland/SSD move/resize already owns this gesture.
    Desktop::focusState()->fullWindowFocus(window, Desktop::FOCUS_REASON_CLICK);
    Desktop::windowState()->raise(window);
    const CBox curBox = window->layoutTarget()->position();
    const bool wasSnapped = window->m_ruleApplicator &&
        (window->m_ruleApplicator->m_tagKeeper.isTagged("snapped") ||
         window->m_ruleApplicator->m_tagKeeper.isTagged("bwm-max-v") ||
         window->m_ruleApplicator->m_tagKeeper.isTagged("bwm-max-h"));
    clearSnapTags(window);
    window->updateWindowData();
    if (isMove) {
        if (wasSnapped) {
            Vector2D targetSize = getAndConsumePreSnapSize(window).value_or(Vector2D{900, 600});
            Vector2D mousePos   = g_pInputManager->getMouseCoordsInternal();
            float    ratioX     = curBox.w > 0 ? std::clamp((double)((mousePos.x - curBox.x) / curBox.w), 0.05, 0.95) : 0.5f;
            float    ratioY     = curBox.h > 0 ? std::clamp((double)((mousePos.y - curBox.y) / curBox.h), 0.05, 0.95) : 0.5f;
            Vector2D newPos     = {mousePos.x - targetSize.x * ratioX, mousePos.y - targetSize.y * ratioY};
            CBox     newBox     = {newPos.round(), targetSize};
            window->layoutTarget()->setPositionGlobal(newBox);
            g_layoutManager->setTargetGeom(newBox, window->layoutTarget());
            window->layoutTarget()->warpPositionSize();
            window->updateWindowDecos();
            g_pHyprRenderer->damageWindow(window, true);
        }
        s_pNativeDraggedWindow = window;
        g_layoutManager->beginDragTarget(window->layoutTarget(), MBIND_MOVE);
    } else {
        s_pNativeResizedWindow = window;
        g_layoutManager->beginDragTarget(window->layoutTarget(), MBIND_RESIZE, ewmhResizeCorner(direction));
    }
}

// §457: a press in the universal resize band starts a native resize; its release is ours too.
static bool s_edgeResizing = false, s_edgeSwallowRelease = false;

static void onGlobalMouseMove(const Vector2D& coords) {
    const Vector2D mousePos = g_pInputManager->getMouseCoordsInternal();

    PHLWINDOW draggedWin = s_bAltDragging ? s_pAltDraggedWindow.lock() : nullptr;
    bool      barHandled = false;

    if (g_pGlobalState) {
        for (const auto& bar : g_pGlobalState->bars) {
            if (bar && bar->isDragging()) {
                if (!draggedWin)
                    draggedWin = bar->getOwner();
                barHandled = true;
                break;
            }
        }
    }

    if (!draggedWin && g_layoutManager && g_layoutManager->dragController()) {
        if (g_layoutManager->dragController()->mode() == MBIND_MOVE) {
            if (auto target = g_layoutManager->dragController()->target()) {
                draggedWin = target->window();
                if (!barHandled && !s_bAltDragging)
                    s_pNativeDraggedWindow = draggedWin;
            }
        }
    }

    queueKWinAfterInput(draggedWin);
    bwmEdgeHover(mousePos, s_edgeResizing, !s_edgeResizing && (draggedWin || (g_layoutManager && g_layoutManager->dragController()->target())));
    if (Desktop::View::validMapped(draggedWin)) {
        if (s_bHasLastDraggedBox)
            g_pHyprRenderer->damageBox(s_lastDraggedBox);

        g_pHyprRenderer->damageWindow(draggedWin, true);
        CBox curBox = draggedWin->layoutTarget()->position();
        curBox.expand(48);
        s_lastDraggedBox     = curBox;
        s_bHasLastDraggedBox = true;

        applyKWinMagnet(draggedWin,mousePos);
        updateSnapPreview(mousePos,draggedWin);
    } else {
        if (s_bHasLastDraggedBox) {
            g_pHyprRenderer->damageBox(s_lastDraggedBox);
            s_bHasLastDraggedBox = false;
        }
        if (g_bSnapPreviewActive)
            hideSnapPreview();
    }
}

// «Mover» y «Redimensionar» del menú de la ventana (F9, KWin UnrestrictedMoveOp/ResizeOp): la ventana
// sigue al puntero hasta el siguiente clic. hyprctl breezebars-interactive move|resize <dirección>
static bool s_interactiveDrag = false, s_swallowRelease = false;

static std::string interactiveCommand(eHyprCtlOutputFormat, std::string request) {
    Hyprutils::String::CVarList vars(request, 0, ' ');
    if (vars.size() < 3)
        return "uso: breezebars-interactive move|resize <dirección>";
    const auto op = vars[1], addr = vars[2];
    PHLWINDOW  target;
    for (auto& w : Desktop::windowState()->windows())
        if (w && w->m_isMapped && std::format("0x{:x}", (uintptr_t)w.get()) == addr)
            target = w;
    if (!Desktop::View::validMapped(target) || Fullscreen::controller()->isFullscreen(target) || g_layoutManager->dragController()->target())
        return "no se puede";
    if (Desktop::focusState()->window() != target)
        Desktop::focusState()->fullWindowFocus(target, Desktop::FOCUS_REASON_CLICK);
    Desktop::windowState()->raise(target);
    const CBox box = target->getWindowMainSurfaceBox();
    if (op == "resize") {
        Pointer::pointerController()->warpTo(Vector2D{box.x + box.w - 2, box.y + box.h - 2}, true);
        g_layoutManager->beginDragTarget(target->layoutTarget(), MBIND_RESIZE, Layout::CORNER_BOTTOMRIGHT);
    } else {
        // Al centro de la barra de título (encima del contenido)
        double top = 0;
        for (auto& b : g_pGlobalState->bars)
            if (b && b->getOwner() == target && !b->m_hidden) {
                if (auto frame = b->frameBoxGlobal(false))
                    top = box.y - frame->y;
                if (top <= 0)
                    top = g_pGlobalState->config.barHeight->value();
            }
        Pointer::pointerController()->warpTo(Vector2D{box.x + box.w / 2, box.y - std::max(1.0, top / 2)}, true);
        g_layoutManager->beginDragTarget(target->layoutTarget(), MBIND_MOVE);
    }
    s_interactiveDrag = true;
    return "ok";
}

static void onGlobalMouseButton(Event::SCallbackInfo& info, IPointer::SButtonEvent e) {
    if (e.button == BTN_LEFT) s_leftHeld = e.state == WL_POINTER_BUTTON_STATE_PRESSED;
    if(e.state==WL_POINTER_BUTTON_STATE_RELEASED)syncAdjacentResize(true);
    else recordPressFrames();
    if (s_interactiveDrag || s_swallowRelease) {
        if (s_interactiveDrag && e.state == WL_POINTER_BUTTON_STATE_PRESSED) {
            if (g_layoutManager->dragController()->target())
                g_layoutManager->endDragTarget();
            s_interactiveDrag = false;
            s_swallowRelease  = true;
            info.cancelled    = true;
            return;
        }
        if (s_swallowRelease && e.state != WL_POINTER_BUTTON_STATE_PRESSED) {
            s_swallowRelease = false;
            info.cancelled   = true;
            return;
        }
    }
    const auto MODS = g_pInputManager->getModsFromAllKBs();
    const auto ALTMASK = g_pKeybindManager->stringToModMask("ALT");
    const auto SUPERMASK = g_pKeybindManager->stringToModMask("SUPER");

    if (e.button == BTN_LEFT && e.state == WL_POINTER_BUTTON_STATE_PRESSED && (MODS & (ALTMASK | SUPERMASK)) == 0 && g_layoutManager &&
        !g_layoutManager->dragController()->target()) {
        if (const auto hit = bwmEdgeHitAt(g_pInputManager->getMouseCoordsInternal()); hit.edges) {
            // As a press on a KWin decoration edge: activate, raise and resize, nothing reaches the client
            info.cancelled       = true;
            s_edgeSwallowRelease = true;
            s_edgeResizing       = true;
            if (Desktop::focusState()->window() != hit.window)
                Desktop::focusState()->fullWindowFocus(hit.window, Desktop::FOCUS_REASON_CLICK);
            Desktop::windowState()->raise(hit.window);
            s_pNativeResizedWindow = hit.window;
            g_layoutManager->beginDragTarget(hit.window->layoutTarget(), MBIND_RESIZE, static_cast<Layout::eRectCorner>(hit.edges));
            return;
        }
    }
    if (e.button == BTN_LEFT && e.state != WL_POINTER_BUTTON_STATE_PRESSED && s_edgeSwallowRelease) {
        s_edgeSwallowRelease = false;
        info.cancelled       = true;
    }

    if (e.button == BTN_LEFT) {
        if (e.state == WL_POINTER_BUTTON_STATE_PRESSED) {
            if ((MODS & ALTMASK) != 0 || (MODS & SUPERMASK) != 0) {
                auto pWindow = Desktop::CViewHitTester{*Desktop::viewState()}.windowAt(
                    g_pInputManager->getMouseCoordsInternal(),
                    Desktop::View::RESERVED_EXTENTS | Desktop::View::INPUT_EXTENTS | Desktop::View::ALLOW_FLOATING);
                if (!pWindow)
                    pWindow = Desktop::focusState()->window();

                if (Desktop::View::validMapped(pWindow)) {
                    s_bAltDragging = true;
                    s_pAltDraggedWindow = pWindow;

                    CBox curBox = pWindow->layoutTarget()->position();
                    bool wasFullscreen = Fullscreen::controller()->isFullscreen(pWindow);
                    bool wasSnapped = pWindow->m_ruleApplicator && (pWindow->m_ruleApplicator->m_tagKeeper.isTagged("snapped") || pWindow->m_ruleApplicator->m_tagKeeper.isTagged("bwm-max-v") || pWindow->m_ruleApplicator->m_tagKeeper.isTagged("bwm-max-h"));

                    g_pHyprRenderer->damageWindow(pWindow, true);

                    if (wasFullscreen)
                        Fullscreen::controller()->setFullscreenMode(pWindow, Fullscreen::FSMODE_NONE);

                    clearSnapTags(pWindow);
                    pWindow->updateWindowData();

                    if (wasSnapped || wasFullscreen) {
                        Vector2D targetSize = pWindow->layoutTarget()->position().size();
                        if (wasSnapped) {
                            auto optSize = getAndConsumePreSnapSize(pWindow);
                            targetSize = optSize.value_or(Vector2D{900, 600});
                        }

                        Vector2D mousePos = g_pInputManager->getMouseCoordsInternal();
                        float ratioX = curBox.w > 0 ? std::clamp((double)((mousePos.x - curBox.x) / curBox.w), 0.05, 0.95) : 0.5f;
                        float ratioY = curBox.h > 0 ? std::clamp((double)((mousePos.y - curBox.y) / curBox.h), 0.05, 0.95) : 0.5f;

                        Vector2D newPos = {mousePos.x - targetSize.x * ratioX, mousePos.y - targetSize.y * ratioY};
                        CBox newBox = {newPos.round(), targetSize};

                        pWindow->layoutTarget()->setPositionGlobal(newBox);
                        g_layoutManager->setTargetGeom(newBox, pWindow->layoutTarget());
                        pWindow->layoutTarget()->warpPositionSize();
                        pWindow->updateWindowDecos();
                        g_pHyprRenderer->damageWindow(pWindow, true);
                    }
                }
            }
        } else {
            // Button release
            if (s_bHasLastDraggedBox) {
                g_pHyprRenderer->damageBox(s_lastDraggedBox);
                s_bHasLastDraggedBox = false;
            }
            hideSnapPreview();
            if (s_bAltDragging) {
                s_bAltDragging = false;
                auto pWin = s_pAltDraggedWindow.lock();
                s_pAltDraggedWindow.reset();
                s_pNativeDraggedWindow.reset();
                if (g_layoutManager && g_layoutManager->dragController() && g_layoutManager->dragController()->mode() == MBIND_MOVE)
                    g_pKeybindManager->changeMouseBindMode(MBIND_INVALID);
                if (Desktop::View::validMapped(pWin)) {
                    checkAndTriggerEdgeSnap(pWin, g_pInputManager->getMouseCoordsInternal());
                }
            } else if (auto pNativeWin = s_pNativeDraggedWindow.lock()) {
                s_pNativeDraggedWindow.reset();
                bool anyBarDragging = false;
                if (g_pGlobalState) {
                    for (const auto& bar : g_pGlobalState->bars) {
                        if (bar && bar->isDragging()) {
                            anyBarDragging = true;
                            break;
                        }
                    }
                }
                if (!anyBarDragging && Desktop::View::validMapped(pNativeWin)) {
                    if (g_layoutManager && g_layoutManager->dragController() && g_layoutManager->dragController()->mode() == MBIND_MOVE)
                        g_pKeybindManager->changeMouseBindMode(MBIND_INVALID);
                    checkAndTriggerEdgeSnap(pNativeWin, g_pInputManager->getMouseCoordsInternal());
                }
            } else if (auto pNativeResizeWin = s_pNativeResizedWindow.lock()) {
                s_pNativeResizedWindow.reset();
                if (g_layoutManager && g_layoutManager->dragController() && g_layoutManager->dragController()->mode() == MBIND_RESIZE)
                    g_layoutManager->endDragTarget();
            }
            if (s_edgeResizing) {
                s_edgeResizing = false;
                s_pNativeResizedWindow.reset();
                if (g_layoutManager && g_layoutManager->dragController()->target())
                    g_layoutManager->endDragTarget();
                bwmEdgeHover(g_pInputManager->getMouseCoordsInternal(), false, false);
            }
        }
    } else if (e.button == BTN_RIGHT) {
        if (e.state == WL_POINTER_BUTTON_STATE_PRESSED && (MODS & ALTMASK) != 0) {
            auto pWindow = Desktop::CViewHitTester{*Desktop::viewState()}.windowAt(
                g_pInputManager->getMouseCoordsInternal(),
                Desktop::View::RESERVED_EXTENTS | Desktop::View::INPUT_EXTENTS | Desktop::View::ALLOW_FLOATING);
            if (!pWindow)
                pWindow = Desktop::focusState()->window();

            if (Desktop::View::validMapped(pWindow)) {
                clearSnapTags(pWindow);
                pWindow->updateWindowData();
            }
        }
    }
}

static void cleanupLegacyPinnedModule() {
    std::set<std::pair<void*, void*>> activePairs;
    auto collectFrom = [&](auto& sig) {
        for (const auto& w : sig.m_vListeners) {
            if (w.impl_ && w.m_data)
                activePairs.insert({(void*)w.impl_, w.m_data});
        }
    };

    if (Event::bus()) {
        collectFrom(Event::bus()->m_events.window.open);
        collectFrom(Event::bus()->m_events.window.updateRules);
        collectFrom(Event::bus()->m_events.input.mouse.button);
        collectFrom(Event::bus()->m_events.input.mouse.move);
        collectFrom(Event::bus()->m_events.render.stage);
        collectFrom(Event::bus()->m_events.config.preReload);
        collectFrom(Event::bus()->m_events.config.reloaded);
    }

    dl_iterate_phdr(
        [](struct dl_phdr_info* info, size_t, void* data) -> int {
            if (!info->dlpi_name || std::string(info->dlpi_name).find("hyprbars") == std::string::npos)
                return 0;

            uintptr_t selfAddr = (uintptr_t)&cleanupLegacyPinnedModule;
            for (int i = 0; i < info->dlpi_phnum; ++i) {
                const auto& ph = info->dlpi_phdr[i];
                if (ph.p_type == PT_LOAD) {
                    uintptr_t start = info->dlpi_addr + ph.p_vaddr;
                    uintptr_t end   = start + ph.p_memsz;
                    if (selfAddr >= start && selfAddr < end)
                        return 0; // Skip our own module
                }
            }

            auto* pairs = static_cast<std::set<std::pair<void*, void*>>*>(data);
            for (int i = 0; i < info->dlpi_phnum; ++i) {
                const auto& ph = info->dlpi_phdr[i];
                if (ph.p_type == PT_LOAD && (ph.p_flags & PF_W)) {
                    uintptr_t start = info->dlpi_addr + ph.p_vaddr;
                    uintptr_t end   = start + ph.p_memsz;
                    for (uintptr_t addr = (start + 7) & ~uintptr_t(7); addr + sizeof(CHyprSignalListener) <= end; addr += 8) {
                        auto* cand = reinterpret_cast<CHyprSignalListener*>(addr);
                        if (cand->impl_ && cand->m_data && pairs->contains({(void*)cand->impl_, cand->m_data})) {
                            cand->reset();
                        }
                    }
                }
            }
            return 0;
        },
        &activePairs);
}

APICALL EXPORT PLUGIN_DESCRIPTION_INFO PLUGIN_INIT(HANDLE handle) {
    PHANDLE = handle;

    const std::string HASH        = __hyprland_api_get_hash();
    const std::string CLIENT_HASH = __hyprland_api_get_client_hash();

    if (HASH != CLIENT_HASH) {
        HyprlandAPI::addNotification(PHANDLE, "[breezebars] Failure in initialization: Version mismatch (headers ver is not equal to running hyprland ver)",
                                     CHyprColor{1.0, 0.2, 0.2, 1.0}, 5000);
        throw std::runtime_error("[hb] Version mismatch");
    }

    cleanupLegacyPinnedModule();

    g_pGlobalState                    = makeUnique<SGlobalState>();
    g_pGlobalState->nobarRuleIdx      = Desktop::Rule::windowEffects()->registerEffect("breezebars:no_bar");
    g_pGlobalState->barColorRuleIdx   = Desktop::Rule::windowEffects()->registerEffect("breezebars:bar_color");
    g_pGlobalState->titleColorRuleIdx = Desktop::Rule::windowEffects()->registerEffect("breezebars:title_color");

    g_pGlobalState->pOpenListener        = Event::bus()->m_events.window.open.listen([](PHLWINDOW w) { onNewWindow(w); });
    g_pGlobalState->pUpdateRulesListener = Event::bus()->m_events.window.updateRules.listen([](PHLWINDOW w) { onUpdateWindowRules(w); });
    g_pGlobalState->pMouseButtonListener = Event::bus()->m_events.input.mouse.button.listen([](IPointer::SButtonEvent e, Event::SCallbackInfo& info) { onGlobalMouseButton(info, e); });
    g_pGlobalState->pMouseMoveListener   = Event::bus()->m_events.input.mouse.move.listen([](Vector2D coords, Event::SCallbackInfo& info) { onGlobalMouseMove(coords); });
    g_pGlobalState->pRenderListener      = Event::bus()->m_events.render.stage.listen([](eRenderStage stage) {
        if (stage == RENDER_POST_WINDOWS)
            squareBarredWindowTops();
        renderSnapPreviewOverlay(stage);
        renderDecorationToolTip(stage);
        if(stage==RENDER_LAST_MOMENT)insertKdeShadows();
    });

    g_pGlobalState->config.barColor            = makeShared<Config::Values::CColorValue>("plugin:breezebars:bar_color", "Change the bar color", 0x88333333);
    g_pGlobalState->config.textColor           = makeShared<Config::Values::CColorValue>("plugin:breezebars:col.text", "Change the text color", 0xffffffff);
    g_pGlobalState->config.inactiveButtonColor = makeShared<Config::Values::CColorValue>(
        "plugin:breezebars:inactive_button_color", "Change the inactive button's color. 0x00000000 means unset", 0x00000000);
    g_pGlobalState->config.inactiveBarColor =
        makeShared<Config::Values::CColorValue>("plugin:breezebars:inactive_bar_color", "Bar color of unfocused windows. 0x00000000 means same as bar_color", 0x00000000);
    g_pGlobalState->config.inactiveTextColor =
        makeShared<Config::Values::CColorValue>("plugin:breezebars:col.inactive_text", "Title/icon color of unfocused windows. 0x00000000 means same as col.text", 0x00000000);
    g_pGlobalState->config.barHeight       = makeShared<Config::Values::CIntValue>("plugin:breezebars:bar_height", "Change the bar's height", 15);
    g_pGlobalState->config.barTextSize     = makeShared<Config::Values::CIntValue>("plugin:breezebars:bar_text_size", "Change the bar's text size", 10);
    g_pGlobalState->config.barTitleEnabled = makeShared<Config::Values::CBoolValue>("plugin:breezebars:bar_title_enabled", "Whether to enable titles in the bar", true);
    g_pGlobalState->config.barBlur         = makeShared<Config::Values::CBoolValue>("plugin:breezebars:bar_blur", "Whether to enable blur of the bar", false);
    g_pGlobalState->config.barTextFont     = makeShared<Config::Values::CStringValue>("plugin:breezebars:bar_text_font", "Bar's text font", "Sans");
    g_pGlobalState->config.barTextAlign    = makeShared<Config::Values::CStringValue>("plugin:breezebars:bar_text_align", "Bar's text alignment", "center");
    g_pGlobalState->config.barPartOfWindow =
        makeShared<Config::Values::CBoolValue>("plugin:breezebars:bar_part_of_window", "Whether the bar is a part of the window (reserves space)", true);
    g_pGlobalState->config.barPrecedenceOverBorder =
        makeShared<Config::Values::CBoolValue>("plugin:breezebars:bar_precedence_over_border", "Whether the bar is before, or after the border", false);
    g_pGlobalState->config.barButtonsAlignment = makeShared<Config::Values::CStringValue>("plugin:breezebars:bar_buttons_alignment", "Alignment of the bar buttons", "right");
    g_pGlobalState->config.barPadding          = makeShared<Config::Values::CIntValue>("plugin:breezebars:bar_padding", "Padding of the bar", 7);
    g_pGlobalState->config.barButtonPadding    = makeShared<Config::Values::CIntValue>("plugin:breezebars:bar_button_padding", "Padding of the bar buttons", 5);
    g_pGlobalState->config.enabled             = makeShared<Config::Values::CBoolValue>("plugin:breezebars:enabled", "Whether bars are enabled", true);
    g_pGlobalState->config.resizeBand          = makeShared<Config::Values::CIntValue>(
        "plugin:breezebars:resize_band", "Logical pixels around the visible frame of any floating window that resize it (0 disables)", 10);
    g_pGlobalState->config.iconOnHover         = makeShared<Config::Values::CBoolValue>("plugin:breezebars:icon_on_hover", "Whether to use an icon on hover of the buttons", false);
    g_pGlobalState->config.onDoubleClick       = makeShared<Config::Values::CStringValue>("plugin:breezebars:on_double_click", "Action to execute on double click of the bar", "");
    g_pGlobalState->config.onWheel             = makeShared<Config::Values::CStringValue>(
        "plugin:breezebars:on_wheel", "Mouse wheel on the title bar, as kwinrc CommandTitlebarWheel (Raise/Lower, Maximize/Restore, Previous/Next Desktop, Nothing)", "Nothing");

    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barColor);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.textColor);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.inactiveButtonColor);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.inactiveBarColor);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.inactiveTextColor);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barHeight);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barTextSize);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barTitleEnabled);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barBlur);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barTextFont);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barTextAlign);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barPartOfWindow);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barPrecedenceOverBorder);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barButtonsAlignment);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barPadding);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.barButtonPadding);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.enabled);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.resizeBand);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.iconOnHover);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.onDoubleClick);
    HyprlandAPI::addConfigValueV2(PHANDLE, g_pGlobalState->config.onWheel);

    // Conexión con bwm-decorator (decoraciones de KDE). Nunca bloquea: si no está, barra plana.
    g_pDecoClient = std::make_unique<CDecoClient>();
    // Cambiar de ventana activa o de título repinta las barras (y así se envía el estado nuevo)
    g_pGlobalState->pActiveListener = Event::bus()->m_events.window.active.listen([](PHLWINDOW, Desktop::eFocusReason) {
        for (auto& b : g_pGlobalState->bars)
            if (b)
                b->damageEntire();
    });
    // The keyboard moving to a layer (launcher, panel popup) or back deactivates/activates the
    // focused window like KWin: repaint its decoration and shadow, which follow keyboardActive().
    g_pGlobalState->pKeyboardFocusListener = Event::bus()->m_events.input.keyboard.focus.listen([](SP<CWLSurfaceResource>) {
        for (auto& b : g_pGlobalState->bars)
            if (b) {
                b->damageEntire();
                if (auto w = b->getOwner())
                    g_pHyprRenderer->damageWindow(w);
            }
    });
    g_pGlobalState->pTitleListener = Event::bus()->m_events.window.title.listen([](PHLWINDOW w) {
        for (auto& b : g_pGlobalState->bars)
            if (b && b->getOwner() == w)
                b->damageEntire();
    });

    if (Config::mgr()->type() == Config::CONFIG_LEGACY)
        HyprlandAPI::addConfigKeyword(PHANDLE, "plugin:breezebars:breezebars-button", onNewButton, Hyprlang::SHandlerOptions{});
    else
        HyprlandAPI::addLuaFunction(PHANDLE, "breezebars", "add_button", ::newLuaButton);
    g_pGlobalState->csdCommand = HyprlandAPI::registerHyprCtlCommand(PHANDLE, SHyprCtlCommand{.name = "hyprbars-csd", .exact = true, .fn = csdReport});
    g_pGlobalState->breezeCsdCommand = HyprlandAPI::registerHyprCtlCommand(PHANDLE, SHyprCtlCommand{.name="breezebars-csd",.exact=true,.fn=csdReport});
    g_pGlobalState->interactiveCommand = HyprlandAPI::registerHyprCtlCommand(PHANDLE, SHyprCtlCommand{.name = "breezebars-interactive", .exact = false, .fn = interactiveCommand});
    HyprlandAPI::addLuaFunction(PHANDLE,"breezebars","decoration",luaDecoration);
    HyprlandAPI::addLuaFunction(PHANDLE,"breezebars","drag_fit",luaTraditionalDragFit);
    HyprlandAPI::addLuaFunction(PHANDLE,"breezebars","blur_on_request",luaBlurOnRequest);
    HyprlandAPI::addLuaFunction(PHANDLE,"breezebars","snap_config",luaSnapConfig);
    HyprlandAPI::addLuaFunction(PHANDLE,"breezebars","snap_tiles",luaSnapTiles);
    g_pGlobalState->pPreReloadListener = Event::bus()->m_events.config.preReload.listen([] { onPreConfigReload(); });
    g_pGlobalState->pReloadedListener  = Event::bus()->m_events.config.reloaded.listen([] { onConfigReloaded(); });

    // F7: install negotiation callbacks before attaching decorations.
    try { initDecorationDetection(); initKdeShadows(); initKWinScale(); initKWinBlur(); initClientFrames(); }
    catch (...) { finishClientFrames(); finishKWinBlur(); finishKWinScale(); finishKdeShadows(); closeDecorationDetection(); throw; }

    // add deco to existing windows
    for (auto& w : Desktop::windowState()->windows()) {
        if (w->isHidden() || !w->m_isMapped)
            continue;

        onNewWindow(w);
    }

    HyprlandAPI::reloadConfig();

    // Nombre propio (no «hyprbars»): el de Retro es el plugin de Omarchy, que se registra como hyprbars, y
    // los dos pueden estar cargados a la vez.
    return {"breezebars", "Breeze (KDE) title bars for BWM, a fork of hyprbars.", "Vaxry, BWM", "1.0"};
}

// Hyprland 0.56.2 unloads plugins before it destroys windows, and its own cleanup
// (CPluginSystem::unloadPlugin -> removeWindowDecoration) only queues the removal:
// CWindow::updateWindowDecos returns early for unmapped or hidden windows. At logout
// bwm-power closes every window first, so they still own our bars and shadows when
// the .so is gone and their UniquePointer deleter jumps into unmapped code (SIGSEGV,
// "segfault at X ip X error 14", BWM_CONTEXT §376). Destroy them ourselves while the
// plugin code is still loaded.
static void dropOwnDecorations() {
    const auto own = [](IHyprWindowDecoration* d) { return dynamic_cast<CHyprBar*>(d) || dynamic_cast<CBreezeShadow*>(d) || dynamic_cast<CBreezeResizeOnly*>(d) || d->getDisplayName().starts_with("BwmClientFrame"); };
    auto windows=Desktop::windowState()->windows();
    // A closed window may have left WindowState while a render/snapshot still owns it.
    // Its bars remain observable through their native weak references; retire those
    // decorations too, before dlclose removes their vtables. Never lock a unique bar.
    if(g_pGlobalState)for(auto& weak:g_pGlobalState->bars)if(auto* bar=weak.get()) {
        auto w=bar->getOwner();
        if(w && std::ranges::find(windows,w)==windows.end())windows.push_back(w);
    }
    for (const auto& w : windows) {
        if (!w)
            continue;
        std::erase_if(w->m_decosToRemove, own);
        for (auto it = w->m_windowDecorations.begin(); it != w->m_windowDecorations.end();) {
            if (own(it->get())) {
                g_pDecorationPositioner->uncacheDecoration(it->get());
                it = w->m_windowDecorations.erase(it);
            } else
                ++it;
        }
    }
}

APICALL EXPORT void PLUGIN_EXIT() {
    bwmEdgeShutdown();
    dropOwnDecorations();
    finishKWinBlur();
    finishKWinScale();
    finishClientFrames();
    finishKdeShadows();
    g_kwinAfterInput.reset();
    stopInnerDwellTimer();
    g_pDecoClient.reset();
    clearDecorationToolTip();
    hideSnapPreview();
    closeDecorationDetection();
    for (auto& m : State::monitorState()->monitors())
        m->m_scheduledRecalc = true;

    g_pHyprRenderer->m_renderPass.removeAllOfType("CBarPassElement");

    g_pHyprRenderer->m_renderPass.removeAllOfType("CBreezeShadowPassElement");
    g_pHyprRenderer->m_renderPass.removeAllOfType("CBreezeToolTipPassElement");
    removeSquareTopElements();

    if (g_pGlobalState) {
        g_pGlobalState->pOpenListener.reset();
        g_pGlobalState->pUpdateRulesListener.reset();
        g_pGlobalState->pMouseButtonListener.reset();
        g_pGlobalState->pMouseMoveListener.reset();
        g_pGlobalState->pRenderListener.reset();
        g_pGlobalState->pPreReloadListener.reset();
        g_pGlobalState->pReloadedListener.reset();
        g_pGlobalState->pActiveListener.reset();
        g_pGlobalState->pKeyboardFocusListener.reset();
        g_pGlobalState->pTitleListener.reset();
        if (g_pGlobalState->csdCommand)
            HyprlandAPI::unregisterHyprCtlCommand(PHANDLE, g_pGlobalState->csdCommand);

        if(g_pGlobalState->breezeCsdCommand)HyprlandAPI::unregisterHyprCtlCommand(PHANDLE,g_pGlobalState->breezeCsdCommand);
        if (g_pGlobalState->interactiveCommand)
            HyprlandAPI::unregisterHyprCtlCommand(PHANDLE, g_pGlobalState->interactiveCommand);
        Desktop::Rule::windowEffects()->unregisterEffect(g_pGlobalState->barColorRuleIdx);
        Desktop::Rule::windowEffects()->unregisterEffect(g_pGlobalState->titleColorRuleIdx);
        Desktop::Rule::windowEffects()->unregisterEffect(g_pGlobalState->nobarRuleIdx);
    }
}
