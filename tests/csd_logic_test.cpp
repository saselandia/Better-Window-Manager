#include "CSDLogic.hpp"
#include "X11Shadow.hpp"
#include "CsdMove.hpp"
#include <cassert>
#include <array>
#include <iostream>
using namespace BwmCsd;
int main() {
    assert(acceptMoveRequest(8,1,true,true,true,false,true));
    assert(acceptMoveRequest(8,0,true,true,true,false,true));   // Chromium/Electron X11 mouse drag sends button=0
    assert(!acceptMoveRequest(8,0,false,true,true,false,true)); // Physical BTN_LEFT still required
    assert(!acceptMoveRequest(8,1,false,true,true,false,true));
    assert(!acceptMoveRequest(8,1,true,true,true,false,false));
    assert(!acceptMoveRequest(8,1,true,true,true,true,true));
    assert(!acceptMoveRequest(8,1,true,false,true,false,true));
    assert(!acceptMoveRequest(8,1,true,true,false,false,true));
    assert(!acceptMoveRequest(8,2,true,true,true,false,true));
    assert(!acceptMoveRequest(8,3,true,true,true,false,true));
    assert(!acceptMoveRequest(0,1,true,true,true,false,true));
    for(uint32_t dir=0;dir<=7;++dir) {
        assert(acceptResizeRequest(dir,0,true,true,true,false,true));
        assert(acceptResizeRequest(dir,1,true,true,true,false,true));
        assert(!acceptResizeRequest(dir,0,false,true,true,false,true));
        assert(!acceptResizeRequest(dir,3,true,true,true,false,true));
    }
    assert(!acceptResizeRequest(8,0,true,true,true,false,true));
    assert(!acceptResizeRequest(9,0,true,true,true,false,true));
    assert(!acceptResizeRequest(11,0,true,true,true,false,true));

    Input i;assert(!decide(i).bar); // No negotiation: CSD, without any class/title input.
    i.xdg=true;i.applied=Server;assert(decide(i).bar);
    for(uint32_t request:{0u,1u,2u}) {
        assert(desiredXdg(request)==(request==Client?Client:Server));
        i.requested=request;i.applied=desiredXdg(request);assert(decide(i).bar==(request!=Client));
    }
    i.noBar=true;assert(!decide(i).bar);assert(desiredXdg(Client,true)==Server);
    i.noBar=false;i.decorate=false;assert(!decide(i).bar);
    i.decorate=true;i.fullscreen=true;assert(!decide(i).bar);
    i.fullscreen=false;i.applied=0;assert(!decide(i).ready&&!decide(i).bar);
    i.xdg=false;i.kde=true;
    assert(desiredKde(0,false)==Server);assert(desiredKde(0,true)==0);
    assert(desiredKde(Client,true)==Client);assert(desiredKde(Server,true)==Server);
    assert(desiredKde(Client,true,true)==0);i.applied=0;assert(!decide(i).bar);
    i.kde=false;i.x11=true;i.applied=Server;
    assert(decide(i).bar);i.x11Ready=false;assert(!decide(i).bar&&!decide(i).ready);
    i.x11Ready=true;i.gtkFrameExtents=true;assert(!decide(i).bar);
    i.gtkFrameExtents=false;i.motifNoBorder=true;assert(!decide(i).bar);
    i.motifNoBorder=false;i.overrideRedirect=true;assert(!decide(i).bar);
    i.overrideRedirect=false;i.x11Special=true;assert(!decide(i).bar);
    std::array<uint32_t,5> motif{2,0,0,0,0};assert(motifHasNoFrame(motif,32));
    motif[0]=0;assert(!motifHasNoFrame(motif,32));motif[0]=2;motif[2]=1;assert(!motifHasNoFrame(motif,32));
    motif[2]=0;assert(!motifHasNoFrame({motif.data(),2},32));assert(!motifHasNoFrame(motif,8));
    assert(gtkHasFrameHint(true,32,4));assert(!gtkHasFrameHint(true,32,3));assert(!gtkHasFrameHint(false,32,4));assert(!gtkHasFrameHint(true,8,4));
    std::array<uint32_t,4> extents{};assert(!gtkHasShadowExtents(extents));
    for(size_t n=0;n<4;++n){extents[n]=10;assert(gtkHasShadowExtents(extents));extents[n]=0;}
    assert(!gtkHasShadowExtents({extents.data(),3}));
    Input shadow;
    assert(shadowOnly(shadow,true,true,false,false)); // Wayland CSD without a shadow.
    shadow.x11=true;shadow.motifNoBorder=true;
    assert(shadowOnly(shadow,true,true,false,false)); // X11 Motif, any app/class.
    shadow.gtkFrameExtents=true;
    assert(shadowOnly(shadow,true,true,false,false)); // Valid zero GTK extents still mean CSD.
    shadow.gtkShadowExtents=true;assert(!shadowOnly(shadow,true,true,false,false));
    shadow.gtkShadowExtents=false;
    assert(!shadowOnly(shadow,true,true,true,false)); // Client buffer already owns its margin.
    assert(!shadowOnly(shadow,true,true,false,true)); // Native KDE tiles take precedence.
    assert(!shadowOnly(shadow,false,true,false,false)); // SSD draws its own decoration shadow.
    assert(!shadowOnly(shadow,true,false,false,false)); // Wait for asynchronous properties.
    shadow.x11Special=true;assert(!shadowOnly(shadow,true,true,false,false));shadow.x11Special=false;
    Input toolbar;toolbar.x11=true;toolbar.shadowSpecial=true;
    assert(decide(toolbar).bar); // Fallback exclusions do not alter existing titlebar policy.
    assert(!shadowOnly(toolbar,true,true,false,false));
    shadow.overrideRedirect=true;assert(!shadowOnly(shadow,true,true,false,false));shadow.overrideRedirect=false;
    shadow.noBar=true;assert(!shadowOnly(shadow,true,true,false,false));shadow.noBar=false;
    shadow.decorate=false;assert(!shadowOnly(shadow,true,true,false,false));shadow.decorate=true;
    shadow.fullscreen=true;assert(!shadowOnly(shadow,true,true,false,false));
    std::array<uint32_t,12> hint{1,2,3,4,5,6,7,8,10,10,10,10};
    assert(BwmX11::validHint(true,32,hint,0));
    assert(!BwmX11::validHint(false,32,hint,0));assert(!BwmX11::validHint(true,8,hint,0));
    assert(!BwmX11::validHint(true,32,{hint.data(),11},0));assert(!BwmX11::validHint(true,32,hint,4));
    hint[0]=0;assert(!BwmX11::validHint(true,32,hint,0));hint[0]=1;
    hint[8]=8193;assert(!BwmX11::validHint(true,32,hint,0));
    hint[8]=uint32_t(-10);assert(BwmX11::validHint(true,32,hint,0));
    hint[8]=uint32_t(-8193);assert(!BwmX11::validHint(true,32,hint,0));
    assert(BwmX11::validGeometry(12,12,32));assert(!BwmX11::validGeometry(0,12,32));
    assert(!BwmX11::validGeometry(4097,1,32));assert(!BwmX11::validGeometry(4096,4096,32));
    assert(!BwmX11::validGeometry(12,12,24));
    std::array<uint8_t,16> color{255,96,0,96,255,255,255,128,255,255,255,0,255,128,32,255};
    BwmX11::premultiply(color);
    assert((color==std::array<uint8_t,16>{96,36,0,96,128,128,128,128,0,0,0,0,255,128,32,255}));
    ModeState initial;initial.deferInitial(Server);initial.deferInitial(Client);
    assert(initial.pending.empty());initial.initialCommit(8);assert(initial.pending.back().second==Client);
    initial.ack(8);initial.commit();assert(initial.applied==Client);
    ModeState s;s.applied=Client;s.configure(10,Server);
    s.commit();assert(s.applied==Client); // No dual bars before ack.
    s.ack(9);s.commit();assert(s.applied==Client);
    s.ack(10);assert(s.applied==Client);s.commit();assert(s.applied==Server);
    s.configure(11,Client);s.ack(12);assert(s.applied==Server);s.commit();assert(s.applied==Client);
    s.configure(20,Server);s.configure(20,Client);s.ack(20);s.commit();assert(s.applied==Client); // coalesced configure
    s.configure(0xfffffff0,Server);s.ack(0xfffffff0);s.commit();assert(s.applied==Server);
    s.configure(2,Client);s.ack(2);s.commit();assert(s.applied==Client);
    for(uint32_t n=100;n<220;n++)s.configure(n,n%2?Client:Server);
    assert(s.pending.size()<=64);s.ack(219);s.commit();assert(s.applied==Client);
    LegacyModeState legacy;
    for(int n=0;n<30;n++){auto mode=n%2?Client:Server;legacy.configure(mode);assert(legacy.waiting);legacy.commit();assert(legacy.applied==mode);}

    // Client buffer classification: visual shadow vs resize-only inset (pure Wayland protocol).
    ClientBufferMetrics noInset{800,600, 0,0,800,600, 0,0,800,600, true,true};
    assert(classifyClientBuffer(noInset)==ClientBufferMode::None);
    // GTK3 Breeze (Firefox, CachyOS Hello): 45px shadow margin, 10px input resize handles, rounded corners.
    ClientBufferMetrics gtkBreeze{890,690, 45,45,800,600, 35,35,820,620, true,false};
    assert(classifyClientBuffer(gtkBreeze)==ClientBufferMode::VisualShadow);
    // GTK4 Libadwaita (Nautilus): 25px shadow margin, 12px input resize handles, rounded corners.
    ClientBufferMetrics gtk4Adw{550,400, 25,25,500,350, 13,13,524,374, true,false};
    assert(classifyClientBuffer(gtk4Adw)==ClientBufferMode::VisualShadow);
    // Small visual shadow (12px) that still extends past 6px input handles.
    ClientBufferMetrics smallShadow{824,624, 12,12,800,600, 6,6,812,612, true,true};
    assert(classifyClientBuffer(smallShadow)==ClientBufferMode::VisualShadow);
    // Modest 10px inset fully covered by input, but client carved rounded corners out of opaque region.
    ClientBufferMetrics shapedClient{820,620, 10,10,800,600, 0,0,820,620, true,false};
    assert(classifyClientBuffer(shapedClient)==ClientBufferMode::VisualShadow);
    // Large inset (>16px) even with infinite/full input stays VisualShadow.
    ClientBufferMetrics largeInset{840,640, 20,20,800,600, 0,0,840,640, false,false};
    assert(classifyClientBuffer(largeInset)==ClientBufferMode::VisualShadow);
    // Frameless Electron/Chromium resize border: 10px inset fully covered by input, square opaque corners.
    ClientBufferMetrics electronResize{820,620, 10,10,800,600, 0,0,820,620, true,true};
    assert(classifyClientBuffer(electronResize)==ClientBufferMode::ResizeInsetOnly);
    // Same with empty opaque region (e.g. client did not declare opaque).
    ClientBufferMetrics electronNoOpaque{820,620, 10,10,800,600, 0,0,820,620, false,false};
    assert(classifyClientBuffer(electronNoOpaque)==ClientBufferMode::ResizeInsetOnly);
    // Fractional scale (1.25x) 1px rounding slack between viewport size and integer wl_region input.
    ClientBufferMetrics electronFractional{1554.4,1047.2, 10,10,1534,1027, 0,0,1553,1046, true,true};
    assert(classifyClientBuffer(electronFractional)==ClientBufferMode::ResizeInsetOnly);
    assert(!isChromiumAsymmetricShadow(electronFractional));

    // Chromium/Electron fallen into non-tiled asymmetric shadow (16/10/16/32, inY=0, square corners):
    // must be distinguished from GTK3/GTK4/Firefox CSD shadows so TILED_* recovery can fire once.
    ClientBufferMetrics chromiumFallen{1248,1210, 16,10,1216,1168, 6,0,1236,1188, true,false};
    assert(classifyClientBuffer(chromiumFallen)==ClientBufferMode::VisualShadow);
    assert(isChromiumAsymmetricShadow(chromiumFallen));
    ClientBufferMetrics claudeFallen{1546,829, 16,10,1514,787, 6,0,1534,807, true,false};
    assert(isChromiumAsymmetricShadow(claudeFallen));
    // GTK3 Breeze, GTK4 Libadwaita, small/shaped/no-inset clients must NEVER match Chromium recovery.
    assert(!isChromiumAsymmetricShadow(gtkBreeze));
    assert(!isChromiumAsymmetricShadow(gtk4Adw));
    assert(!isChromiumAsymmetricShadow(smallShadow));
    assert(!isChromiumAsymmetricShadow(shapedClient));
    assert(!isChromiumAsymmetricShadow(largeInset));
    assert(!isChromiumAsymmetricShadow(noInset));
    assert(!isChromiumAsymmetricShadow(electronResize));

    std::cout<<"ok policy, X11 properties, ack/commit, legacy toggles, serial wrap, client buffer\n";
}
