// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: BSD-3-Clause
// Synthetic X11 CSD hints and real native straight-ARGB pixmaps, on a guarded private display.
#include <xcb/xcb.h>
#include <cstdlib>
#include <cstring>
#include <string>
#include <array>
#include <csignal>
#include <poll.h>
#include <unistd.h>
static volatile sig_atomic_t step=0;
int main(int argc,char **argv) {
    const char *display=getenv("DISPLAY"),*expected=getenv("BWM_R6_X11_DISPLAY");
    const char *root=getenv("XDG_CONFIG_HOME");
    if(!display || !expected || strcmp(display,expected) || !root || std::string(root).find("/tmp/bwm-r6-nested-")!=0 || argc!=2)return 2;
    auto *c=xcb_connect(display,nullptr);if(xcb_connection_has_error(c))return 3;
    auto *s=xcb_setup_roots_iterator(xcb_get_setup(c)).data;auto w=xcb_generate_id(c);
    std::string mode=argv[1];const bool override=mode=="override";
    const uint32_t values[]={0x707070,XCB_EVENT_MASK_EXPOSURE},overrideValues[]={0x707070,1,XCB_EVENT_MASK_EXPOSURE};
    xcb_create_window(c,XCB_COPY_FROM_PARENT,w,s->root,220,180,500,300,0,XCB_WINDOW_CLASS_INPUT_OUTPUT,s->root_visual,
        XCB_CW_BACK_PIXEL|XCB_CW_EVENT_MASK|(override?XCB_CW_OVERRIDE_REDIRECT:0),override?overrideValues:values);
    auto atom=[&](const char *name){auto *r=xcb_intern_atom_reply(c,xcb_intern_atom(c,0,strlen(name),name),nullptr);auto a=r?r->atom:0;free(r);return a;};
    const char cls[]="bwm-r6-window\0bwm-r6-window\0";
    xcb_change_property(c,XCB_PROP_MODE_REPLACE,w,XCB_ATOM_WM_CLASS,XCB_ATOM_STRING,8,sizeof(cls)-1,cls);
    const char title[]="BWM R6 X11 fixture";
    xcb_change_property(c,XCB_PROP_MODE_REPLACE,w,XCB_ATOM_WM_NAME,XCB_ATOM_STRING,8,sizeof(title)-1,title);
    const uint32_t pid=getpid();xcb_change_property(c,XCB_PROP_MODE_REPLACE,w,atom("_NET_WM_PID"),XCB_ATOM_CARDINAL,32,1,&pid);
    std::array<xcb_pixmap_t,8> pixmaps{};
    const auto shadow=atom("_KDE_NET_WM_SHADOW");
    auto apply=[&](const std::string& kind) {
        xcb_delete_property(c,w,atom("_GTK_FRAME_EXTENTS"));xcb_delete_property(c,w,shadow);
        for(auto& p:pixmaps)if(p){xcb_free_pixmap(c,p);p=0;}
        if(kind=="gtk" || kind=="gtk-zero") {
            const uint32_t extents[]={kind=="gtk"?8u:0u,kind=="gtk"?8u:0u,kind=="gtk"?28u:0u,kind=="gtk"?8u:0u};
            xcb_change_property(c,XCB_PROP_MODE_REPLACE,w,atom("_GTK_FRAME_EXTENTS"),XCB_ATOM_CARDINAL,32,4,extents);
        }
        if(kind!="ssd") {const uint32_t hints[]={2,0,0,0,0};const auto a=atom("_MOTIF_WM_HINTS");xcb_change_property(c,XCB_PROP_MODE_REPLACE,w,a,a,32,5,hints);}
        if(kind=="special") {const uint32_t type=atom("_NET_WM_WINDOW_TYPE_NOTIFICATION");xcb_change_property(c,XCB_PROP_MODE_REPLACE,w,atom("_NET_WM_WINDOW_TYPE"),XCB_ATOM_ATOM,32,1,&type);}
        if(kind.starts_with("native")) {
            const uint16_t width=kind=="native-oversize"?4097:kind=="native-atlas"?1024:12;
            const uint16_t height=kind=="native-atlas"?1024:12;
            std::array<uint32_t,12> data{};
            for(size_t n=0;n<8;++n) {
                auto p=xcb_generate_id(c);pixmaps[n]=p;xcb_create_pixmap(c,32,p,s->root,width,height);
                auto gc=xcb_generate_id(c);const uint32_t color=kind=="native-alt"?0x60000060:0x90000000;
                xcb_create_gc(c,gc,p,XCB_GC_FOREGROUND,&color);xcb_rectangle_t rect{0,0,width,height};
                xcb_poly_fill_rectangle(c,p,gc,1,&rect);xcb_free_gc(c,gc);data[n]=p;
            }
            for(size_t n=8;n<12;++n)data[n]=16;
            if(kind=="native-bad")data[0]=0;
            if(kind=="native-freed") {xcb_free_pixmap(c,pixmaps[0]);pixmaps[0]=0;}
            xcb_change_property(c,XCB_PROP_MODE_REPLACE,w,shadow,XCB_ATOM_CARDINAL,32,12,data.data());
        }
        xcb_flush(c);
    };
    const std::array<std::string,9> sequence{"native","native-alt","motif","native-bad","native","native-atlas","native-oversize","native-freed","gtk-zero"};
    if(mode=="cycle") {std::signal(SIGUSR1,[](int){step=step+1;});apply(sequence[0]);}
    else apply(mode);
    xcb_map_window(c,w);xcb_flush(c);
    sig_atomic_t previous=0;
    while(!xcb_connection_has_error(c)) {
        while(auto *event=xcb_poll_for_event(c))free(event);
        if(mode=="cycle" && step!=previous) {previous=step;apply(sequence[size_t(step)%sequence.size()]);}
        pollfd fd{xcb_get_file_descriptor(c),POLLIN,0};poll(&fd,1,50);
    }
    xcb_disconnect(c);return 0;
}
