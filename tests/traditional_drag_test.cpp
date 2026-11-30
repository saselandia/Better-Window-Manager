// SPDX-License-Identifier: GPL-2.0-or-later
#include "TraditionalDrag.hpp"
#include <cassert>
#include <limits>
int main() {
    using namespace BwmTraditional;
    Borders b{4,30,4,4};Point lo{1,1},hi{10000,10000};
    Box area{10,730,2540,1372},old{500,760,3300,1800};Point p{2000,745};
    auto r=fitDrag(old,area,b,p,lo,hi);assert(r&&r->w==2278&&r->h==1200);
    const double before=(p.x-old.x+b.left)/(old.w+b.left+b.right);
    const double after=(p.x-r->x+b.left)/(r->w+b.left+b.right);
    assert(std::abs(before-after)<.001);
    assert(r->w+b.left+b.right<=area.w*.90&&r->h+b.top+b.bottom<=area.h*.90);
    assert(!fitDrag({10,760,2400,1250},area,b,p,lo,hi)); // fits above 90%: keep manual choice
    assert(!fitDrag(*r,area,b,p,lo,hi)); // held still / next frame: no repeated shrink
    assert(!fitDrag(*r,{2560,0,3820,2092},b,p,lo,hi)); // never expand on return
    auto min=fitDrag(old,area,b,p,{3000,1600},hi);assert(min&&min->w==3000&&min->h==1600);
    assert(!fitDrag(old,{0,0,0,0},b,p,lo,hi));
    assert(!fitDrag(old,area,b,{std::numeric_limits<double>::quiet_NaN(),0},lo,hi));
    // Pure geometry accounts for portrait/scaled logical useful areas supplied by compositor.
    auto portrait=fitDrag(old,{0,0,780,1150},b,{700,50},lo,hi);
    assert(portrait&&portrait->w==694&&portrait->h==1001);
    for(int i=0;i<100;i++)assert(!fitDrag(*portrait,{0,0,780,1150},b,{700.,50.+i},lo,hi));
    DragMemory memory;
    const Box bigArea{2560,0,3820,2092};
    auto small=memory.adapt(old,area,b,p,lo,hi);assert(small&&memory.preferred);
    assert(!memory.adapt(*small,area,b,p,lo,hi));
    auto restored=memory.adapt(*small,bigArea,b,p,lo,hi);
    assert(restored&&restored->w==old.w&&restored->h==old.h&&!memory.preferred);
    for(int i=0;i<20;i++) {
        small=memory.adapt(*restored,area,b,p,lo,hi);assert(small);
        restored=memory.adapt(*small,bigArea,b,p,lo,hi);
        assert(restored&&restored->w==old.w&&restored->h==old.h);
    }
    small=memory.adapt(old,area,b,p,lo,hi);assert(small);
    Box manual=*small;manual.w-=100;
    assert(!memory.adapt(manual,bigArea,b,p,lo,hi)&&!memory.preferred);
    small=memory.adapt(old,area,b,p,lo,hi);assert(small);
    memory.clear();assert(!memory.adapt(*small,bigArea,b,p,lo,hi));
    // Intermediate monitors may recover part of the original size; the original stays intact.
    small=memory.adapt(old,{0,0,780,1150},b,p,lo,hi);assert(small);
    auto medium=memory.adapt(*small,area,b,p,lo,hi);assert(medium&&memory.preferred);
    restored=memory.adapt(*medium,bigArea,b,p,lo,hi);
    assert(restored&&restored->w==old.w&&restored->h==old.h);
    small=memory.adapt(old,area,b,p,lo,hi);assert(small);
    assert(!memory.adapt(*small,{0,0,0,0},b,p,lo,hi)&&memory.preferred);
}
