// SPDX-License-Identifier: GPL-2.0-or-later
// Own BWM geometry policy; no application-name heuristics or compositor state here.
#pragma once
#include <algorithm>
#include <cmath>
#include <optional>
namespace BwmTraditional {
struct Box { double x,y,w,h; };
struct Point { double x,y; };
struct Borders { double left,top,right,bottom; };
inline Box anchorSize(Box content, Point size, Borders b, Point pointer) {
    const double rx=std::clamp((pointer.x-content.x+b.left)/(content.w+b.left+b.right),0.,1.);
    const double ry=std::clamp((pointer.y-content.y+b.top)/(content.h+b.top+b.bottom),0.,1.);
    return {std::round(pointer.x-rx*(size.x+b.left+b.right)+b.left),
            std::round(pointer.y-ry*(size.y+b.top+b.bottom)+b.top),size.x,size.y};
}
inline std::optional<Box> fitDrag(Box content, Box area, Borders b, Point pointer,
                                  Point minimum, Point maximum) {
    for(double n:{content.x,content.y,content.w,content.h,area.x,area.y,area.w,area.h,
                  b.left,b.top,b.right,b.bottom,pointer.x,pointer.y,minimum.x,minimum.y,maximum.x,maximum.y})
        if(!std::isfinite(n))return {};
    if(content.w<=0||content.h<=0||area.w<=0||area.h<=0)return {};
    // Only a window exceeding the destination needs adapting. Preserve deliberately large
    // windows that already fit; after a reduction leave breathing room instead of filling it.
    if(content.w+b.left+b.right<=area.w&&content.h+b.top+b.bottom<=area.h)return {};
    constexpr double adaptedFrameFraction=.90;
    const double w=std::min(content.w,std::max(minimum.x,std::min(maximum.x,area.w*adaptedFrameFraction-b.left-b.right)));
    const double h=std::min(content.h,std::max(minimum.y,std::min(maximum.y,area.h*adaptedFrameFraction-b.top-b.bottom)));
    if(w<=0||h<=0||(std::abs(w-content.w)<.5&&std::abs(h-content.h)<.5))return {};
    const double fw=content.w+b.left+b.right,fh=content.h+b.top+b.bottom;
    if(fw<=0||fh<=0)return {};
    // Preserve the grabbed frame point. Do not clamp the position while a move owns it.
    return anchorSize(content,{std::floor(w),std::floor(h)},b,pointer);
}
// Remember only sizes reduced by BWM. A manual/client size change supersedes that memory;
// positions never form part of it. The owner ties this state to a weak native window identity.
struct DragMemory {
    std::optional<Point> preferred;
    Point applied{};
    void clear() { preferred.reset(); }
    static bool same(Point a,Point b) { return std::abs(a.x-b.x)<.5&&std::abs(a.y-b.y)<.5; }
    std::optional<Box> adapt(Box content,Box area,Borders b,Point pointer,Point minimum,Point maximum) {
        if(preferred&&!same({content.w,content.h},applied))clear();
        if(!preferred) {
            auto next=fitDrag(content,area,b,pointer,minimum,maximum);
            if(next) {preferred=Point{content.w,content.h};applied={next->w,next->h};}
            return next;
        }
        // Validate the area and protocol data through the same pure fit calculation.
        Box wanted=content;wanted.w=preferred->x;wanted.h=preferred->y;
        for(double n:{content.x,content.y,content.w,content.h,area.x,area.y,area.w,area.h,minimum.x,minimum.y,maximum.x,maximum.y,
                      b.left,b.top,b.right,b.bottom,pointer.x,pointer.y})if(!std::isfinite(n))return {};
        if(content.w<=0||content.h<=0||area.w<=0||area.h<=0||
           content.w+b.left+b.right<=0||content.h+b.top+b.bottom<=0)return {};
        wanted.w=std::max(minimum.x,std::min(wanted.w,maximum.x));
        wanted.h=std::max(minimum.y,std::min(wanted.h,maximum.y));
        if(auto fitted=fitDrag(wanted,area,b,pointer,minimum,maximum)) {
            wanted.w=fitted->w;wanted.h=fitted->h;
        }
        const Point size{wanted.w,wanted.h};
        if(same(size,{content.w,content.h}))return {};
        applied=size;
        if(same(size,*preferred))clear();
        return anchorSize(content,size,b,pointer);
    }
};
}
