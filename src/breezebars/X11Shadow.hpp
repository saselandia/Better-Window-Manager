// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
// _KDE_NET_WM_SHADOW: eight ARGB pixmaps, then top/right/bottom/left offsets.
// Same wire contract as KWin's Shadow::init; all X replies here are asynchronous.
#include <xcb/xcb.h>
#include <xcb/xcbext.h>
#include <algorithm>
#include <array>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <memory>
#include <optional>
#include <span>
#include <vector>

namespace BwmX11 {
constexpr size_t MaxBytes=32*1024*1024;
struct Tile { uint16_t width=0,height=0;std::vector<uint8_t> pixels; };
struct Image { std::array<Tile,8> tiles;std::array<uint32_t,4> offsets{}; };
inline bool validHint(bool cardinal,uint8_t format,std::span<const uint32_t> words,uint32_t remaining) {
    return cardinal && format==32 && words.size()==12 && remaining==0 &&
        std::all_of(words.begin(),words.begin()+8,[](auto x){return x!=0;}) &&
        std::all_of(words.begin()+8,words.end(),[](auto x){auto n=int32_t(x);return n>=-8192 && n<=8192;});
}
inline bool validGeometry(uint16_t width,uint16_t height,uint8_t depth) {
    return width>0 && height>0 && width<=4096 && height<=4096 && depth==32 &&
        size_t(width)*height*4<=MaxBytes;
}
// KWin reads X11 tiles as QImage::Format_ARGB32, then uploads its atlas as
// ARGB32_Premultiplied. Normalize here before sharing the Wayland atlas path.
inline void premultiply(std::span<uint8_t> pixels) {
    for(size_t p=0;p+3<pixels.size();p+=4)for(size_t c=0;c<3;++c) {
        const unsigned product=unsigned(pixels[p+c])*pixels[p+3]+128;
        pixels[p+c]=uint8_t((product+(product>>8))>>8);
    }
}
struct Reader {
    unsigned hint=0;
    std::array<unsigned,8> geometry{},pixels{};
    std::array<uint32_t,8> pixmaps{};
    std::array<bool,8> geometryDone{},pixelsDone{};
    std::shared_ptr<Image> image;
    bool done=false;
    std::chrono::steady_clock::time_point deadline{};
};
inline void cancel(xcb_connection_t* c,Reader& r) {
    if(c) {
        if(r.hint)xcb_discard_reply(c,r.hint);
        for(auto s:r.geometry)if(s)xcb_discard_reply(c,s);
        for(auto s:r.pixels)if(s)xcb_discard_reply(c,s);
    }
    r={};
}
inline void begin(xcb_connection_t* c,Reader& r,xcb_atom_t atom,xcb_window_t window) {
    cancel(c,r);
    r.hint=xcb_get_property(c,0,window,atom,XCB_ATOM_CARDINAL,0,12).sequence;
    r.deadline=std::chrono::steady_clock::now()+std::chrono::seconds(2);
}
// nullopt = still pending; a null shared_ptr = absent/invalid/removed shadow.
inline std::optional<std::shared_ptr<Image>> poll(xcb_connection_t* c,Reader& r) {
    if(r.done)return std::nullopt;
    auto take=[&](unsigned& seq,void** raw) {
        if(!seq)return false;
        xcb_generic_error_t* error=nullptr;
        if(!xcb_poll_for_reply(c,seq,raw,&error))return false;
        free(error);seq=0;return true;
    };
    auto fail=[&]() -> std::optional<std::shared_ptr<Image>> {
        cancel(c,r);r.done=true;return std::shared_ptr<Image>{};
    };
    if(std::chrono::steady_clock::now()>=r.deadline)return fail();
    void* raw=nullptr;
    if(take(r.hint,&raw)) {
        auto reply=static_cast<xcb_get_property_reply_t*>(raw);
        const auto count=reply?size_t(xcb_get_property_value_length(reply)/4):0;
        const auto data=reply?static_cast<uint32_t*>(xcb_get_property_value(reply)):nullptr;
        if(!reply || !validHint(reply->type==XCB_ATOM_CARDINAL,reply->format,{data,count},reply->bytes_after)) {
            free(raw);return fail();
        }
        r.image=std::make_shared<Image>();
        std::copy(data,data+8,r.pixmaps.begin());std::copy(data+8,data+12,r.image->offsets.begin());
        free(raw);raw=nullptr;
        for(size_t i=0;i<8;++i)r.geometry[i]=xcb_get_geometry(c,r.pixmaps[i]).sequence;
        xcb_flush(c);
    }
    if(!r.image)return std::nullopt;
    for(size_t i=0;i<8;++i)if(take(r.geometry[i],&raw)) {
        auto reply=static_cast<xcb_get_geometry_reply_t*>(raw);
        if(!reply || !validGeometry(reply->width,reply->height,reply->depth)){free(raw);return fail();}
        auto& t=r.image->tiles[i];t.width=reply->width;t.height=reply->height;
        r.geometryDone[i]=true;free(raw);raw=nullptr;
    }
    if(!std::all_of(r.geometryDone.begin(),r.geometryDone.end(),[](bool x){return x;}))return std::nullopt;
    if(std::none_of(r.pixels.begin(),r.pixels.end(),[](auto x){return x;}) && !r.pixelsDone[0]) {
        size_t total=0;for(auto& t:r.image->tiles)total+=size_t(t.width)*t.height*4;
        if(total>MaxBytes)return fail();
        // A 32-bit pixmap must have four bytes per pixel, padded on a 32-bit boundary.
        bool format=false;auto formats=xcb_setup_pixmap_formats_iterator(xcb_get_setup(c));
        for(;formats.rem;xcb_format_next(&formats))if(formats.data->depth==32)
            format=formats.data->bits_per_pixel==32 && formats.data->scanline_pad==32;
        if(!format)return fail();
        for(size_t i=0;i<8;++i) {
            const auto& t=r.image->tiles[i];
            r.pixels[i]=xcb_get_image(c,XCB_IMAGE_FORMAT_Z_PIXMAP,r.pixmaps[i],0,0,t.width,t.height,~0u).sequence;
        }
        xcb_flush(c);
    }
    for(size_t i=0;i<8;++i)if(take(r.pixels[i],&raw)) {
        auto reply=static_cast<xcb_get_image_reply_t*>(raw);auto& t=r.image->tiles[i];
        const size_t bytes=size_t(t.width)*t.height*4;
        if(!reply || reply->depth!=32 || size_t(xcb_get_image_data_length(reply))!=bytes){free(raw);return fail();}
        auto data=xcb_get_image_data(reply);t.pixels.assign(data,data+bytes);
        if(xcb_get_setup(c)->image_byte_order!=XCB_IMAGE_ORDER_LSB_FIRST)
            for(size_t p=0;p<bytes;p+=4)std::reverse(t.pixels.begin()+p,t.pixels.begin()+p+4);
        premultiply(t.pixels);
        r.pixelsDone[i]=true;free(raw);raw=nullptr;
    }
    if(!std::all_of(r.pixelsDone.begin(),r.pixelsDone.end(),[](bool x){return x;}))return std::nullopt;
    r.done=true;return r.image;
}
}
