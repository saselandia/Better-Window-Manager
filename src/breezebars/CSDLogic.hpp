#pragma once
// BWM F7: pure policy/state from KWin v6.7.5 decoration negotiation (no class heuristics).
#include <algorithm>
#include <cstdint>
#include <deque>
#include <optional>
#include <span>
#include <string_view>
namespace BwmCsd {
constexpr uint32_t Client=1, Server=2;
struct Input {
    bool x11=false, overrideRedirect=false, x11Special=false;
    bool shadowSpecial=false; // Extra fallback exclusions; never change SSD negotiation.
    bool x11Ready=true, motifNoBorder=false, gtkFrameExtents=false, gtkShadowExtents=false;
    bool xdg=false, kde=false, kdeExplicit=false;
    uint32_t requested=0, applied=Server;
    bool noBar=false, decorate=true, fullscreen=false;
};
struct Decision { bool bar; bool ready; std::string_view reason; };
inline Decision decide(const Input& i) {
    if(i.noBar)return {false,true,"override: breezebars:no_bar"};
    if(!i.decorate)return {false,true,"override: decorate=false (no frame)"};
    if(i.fullscreen)return {false,true,"fullscreen: no frame"};
    if(i.x11) {
        if(i.overrideRedirect||i.x11Special)return {false,true,"x11: unmanaged/special surface"};
        if(!i.x11Ready)return {false,false,"x11: awaiting properties"};
        if(i.gtkFrameExtents)return {false,true,"x11: _GTK_FRAME_EXTENTS"};
        if(i.motifNoBorder)return {false,true,"x11: _MOTIF_WM_HINTS decorations=0"};
        return {true,true,"x11: WM decoration requested/default"};
    }
    if(!i.xdg&&!i.kde)return {false,true,"wayland: no decoration protocol (CSD)"};
    if(i.applied==0&&i.xdg)return {false,false,"xdg-decoration: awaiting ack/commit"};
    if(i.xdg)return {i.applied==Server,true,i.applied==Client?"xdg-decoration: committed client-side":"xdg-decoration: committed server-side"};
    if(i.applied==0)return {false,true,"kde-server-decoration: None"};
    return {i.applied==Server,true,i.applied==Client?"kde-server-decoration: client-side":"kde-server-decoration: server-side"};
}
inline uint32_t desiredXdg(uint32_t request,bool suppress=false) { return !suppress&&request==Client?Client:Server; }
inline uint32_t desiredKde(uint32_t request,bool explicitRequest,bool suppress=false) {
    if(suppress)return 0;
    return explicitRequest&&request<=Server?request:Server;
}
inline bool motifHasNoFrame(std::span<const uint32_t> words,uint8_t format) { return format==32&&words.size()>=3&&(words[0]&2)&&words[2]==0; }
inline bool gtkHasFrameHint(bool cardinal,uint8_t format,size_t words) { return cardinal&&format==32&&words==4; }
inline bool gtkHasShadowExtents(std::span<const uint32_t> extents) {
    return extents.size()==4 && std::any_of(extents.begin(),extents.end(),[](auto n){return n>0;});
}
// App-independent BWM fallback. A CSD frame does not imply a client shadow.
// Protocol/buffer shadows take precedence, as do explicit user no-frame rules.
inline bool shadowOnly(const Input& i,bool clientDraws,bool ready,bool insetBuffer,bool nativeShadow) {
    return clientDraws && ready && i.decorate && !i.noBar && !i.fullscreen &&
        !i.overrideRedirect && !i.x11Special && !i.shadowSpecial && !i.gtkShadowExtents && !insetBuffer && !nativeShadow;
}
enum class ClientBufferMode { None, VisualShadow, ResizeInsetOnly };
struct ClientBufferMetrics {
    double surfW=0,surfH=0;
    double gx=0,gy=0,gw=0,gh=0;
    double inX=0,inY=0,inW=0,inH=0;
    bool hasOpaque=false;
    bool opaqueCoversCorners=false;
};
// Pure Wayland protocol classification for CSD surfaces whose buffer exceeds xdg_geometry:
// - VisualShadow: client paints a visual shadow/halo beyond its interactive input region,
//   uses a margin larger than a resize border (>16 logical px), or carves out corners from
//   its declared opaque region (client draws its own rounded/shaped frame).
// - ResizeInsetOnly: modest inset (<=16 logical px per side) fully covered by input with no
//   visual halo outside input and no client-carved transparent corners (e.g. frameless
//   Chromium/Electron resize handles). Keeps resize handles and xdg states while clipping
//   rendering to xdg_geometry so theme rounding and shadow-only decoration apply.
inline ClientBufferMode classifyClientBuffer(const ClientBufferMetrics& m) {
    if (m.gx<0 || m.gy<0 || m.gw<5 || m.gh<5 || m.surfW>16384 || m.surfH>16384)
        return ClientBufferMode::None;
    if (m.gx+m.gw>m.surfW+1.0 || m.gy+m.gh>m.surfH+1.0)
        return ClientBufferMode::None;
    if (m.surfW<=m.gw && m.surfH<=m.gh)
        return ClientBufferMode::None;
    const double rightMargin=std::max(0.0,m.surfW-(m.gx+m.gw));
    const double bottomMargin=std::max(0.0,m.surfH-(m.gy+m.gh));
    const double maxMargin=std::max({m.gx,m.gy,rightMargin,bottomMargin});
    // Allow up to 2 logical px of rounding slack between integer wl_region input
    // coordinates and fractional-scale (e.g. 1.25) viewport surface dimensions.
    const bool hasVisualOutsideInput=
        m.inX>2.0 || m.inY>2.0 || (m.inX+m.inW)<(m.surfW-2.0) || (m.inY+m.inH)<(m.surfH-2.0);
    if (hasVisualOutsideInput || maxMargin>16.0)
        return ClientBufferMode::VisualShadow;
    if (m.hasOpaque && !m.opaqueCoversCorners)
        return ClientBufferMode::VisualShadow;
    return ClientBufferMode::ResizeInsetOnly;
}
// Chromium/Electron Ozone in non-tiled CSD mode paints an asymmetric drop shadow with no
// visual halo above the top resize border (inY <= 2, gy <= 16) and a deeper bottom halo
// (bottomMargin > gy + 8, inY + inH < surfH - 2), leaving square content corners and
// client-side shadow flicker on NVIDIA. Genuine GTK3/GTK4/Libadwaita/Firefox CSD shadows
// always extend a visual halo above the top input edge (inY >= 10).
inline bool isChromiumAsymmetricShadow(const ClientBufferMetrics& m) {
    if (classifyClientBuffer(m) != ClientBufferMode::VisualShadow)
        return false;
    const double bottomMargin = std::max(0.0, m.surfH - (m.gy + m.gh));
    const double rightMargin = std::max(0.0, m.surfW - (m.gx + m.gw));
    const bool noTopHalo = m.inY <= 2.0 && m.gy <= 16.0;
    const bool deeperBottomHalo = (m.inY + m.inH) < (m.surfH - 2.0) && bottomMargin > m.gy + 8.0;
    const bool symmetricSides = std::abs(m.gx - rightMargin) <= 2.0 && m.gx <= 24.0;
    return noTopHalo && deeperBottomHalo && symmetricSides;
}
struct LegacyModeState {
    uint32_t applied=Server,pending=Server;bool waiting=false;
    void configure(uint32_t mode){pending=mode;waiting=true;}
    bool commit(){if(!waiting)return false;bool changed=applied!=pending;applied=pending;waiting=false;return changed;}
};
// An xdg mode is applied only after the configure is acknowledged AND its surface commits.
// Serial comparisons use the Wayland half-range rule, including uint32 wraparound.
struct ModeState {
    uint32_t applied=0;
    std::optional<uint32_t> initial;
    void deferInitial(uint32_t mode){initial=mode;}
    void initialCommit(uint32_t serial){if(initial){configure(serial,*initial);initial.reset();}}
    std::deque<std::pair<uint32_t,uint32_t>> pending;
    std::optional<uint32_t> acknowledged;
    void configure(uint32_t serial,uint32_t mode) {
        if(!pending.empty()&&pending.back().first==serial)pending.back().second=mode;
        else pending.emplace_back(serial,mode);
        if(pending.size()>64)pending.pop_front();
    }
    void ack(uint32_t serial) {
        while(!pending.empty()&&static_cast<int32_t>(serial-pending.front().first)>=0) {
            acknowledged=pending.front().second;pending.pop_front();
        }
    }
    bool commit() {
        if(!acknowledged)return false;
        bool changed=applied!=*acknowledged;applied=*acknowledged;acknowledged.reset();return changed;
    }
};
}
