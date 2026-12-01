// SPDX-License-Identifier: GPL-2.0-or-later
// Test-only virtual pointer. Refuses every compositor except the runner's private child.
#include "test-virtual-pointer-client.h"
#include "test-virtual-keyboard-client.h"
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>
#include <sys/socket.h>
#include <sys/mman.h>
#include <unistd.h>
#include <chrono>
#include <cstring>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <sstream>
#include <string>
struct Input { wl_seat* seat=nullptr; zwlr_virtual_pointer_manager_v1* manager=nullptr;
               zwp_virtual_keyboard_manager_v1* keyboards=nullptr; };
int main() {
    const auto pidText=getenv("BWM_TRADITIONAL_PEER_PID"),configText=getenv("BWM_TRADITIONAL_CONFIG");
    if(!pidText||!configText||std::string(getenv("BWM_TRADITIONAL_NESTED")?:"")!="1")return 2;
    const auto config=std::filesystem::weakly_canonical(configText);
    if((!config.string().starts_with("/tmp/bwm-traditional-")&&!config.string().starts_with("/tmp/bwm-r6-surface-"))||config.filename()!="hyprland.lua")return 2;
    const pid_t expected=std::atoi(pidText);
    if(expected<=0)return 2;
    auto display=wl_display_connect(nullptr);if(!display)return 3;
    ucred peer{};socklen_t length=sizeof(peer);
    if(getsockopt(wl_display_get_fd(display),SOL_SOCKET,SO_PEERCRED,&peer,&length)||peer.uid!=getuid()||peer.pid!=expected)return 4;
    std::ifstream file("/proc/"+std::to_string(peer.pid)+"/cmdline",std::ios::binary);
    const std::string command((std::istreambuf_iterator<char>(file)),std::istreambuf_iterator<char>());
    const std::string wanted=std::string("--config")+'\0'+config.string()+'\0';
    if(command.find(wanted)==std::string::npos)return 5;
    Input input;auto registry=wl_display_get_registry(display);
    const wl_registry_listener listener{
        [](void* data,wl_registry* r,uint32_t id,const char* name,uint32_t) {
            auto& i=*static_cast<Input*>(data);
            if(!std::strcmp(name,"wl_seat"))i.seat=static_cast<wl_seat*>(wl_registry_bind(r,id,&wl_seat_interface,1));
            if(!std::strcmp(name,"zwlr_virtual_pointer_manager_v1"))i.manager=static_cast<zwlr_virtual_pointer_manager_v1*>(wl_registry_bind(r,id,&zwlr_virtual_pointer_manager_v1_interface,1));
            if(!std::strcmp(name,"zwp_virtual_keyboard_manager_v1"))i.keyboards=static_cast<zwp_virtual_keyboard_manager_v1*>(wl_registry_bind(r,id,&zwp_virtual_keyboard_manager_v1_interface,1));
        },[](void*,wl_registry*,uint32_t){}
    };
    wl_registry_add_listener(registry,&listener,&input);
    if(wl_display_roundtrip(display)<0||!input.seat||!input.manager||!input.keyboards)return 6;
    auto pointer=zwlr_virtual_pointer_manager_v1_create_virtual_pointer(input.manager,input.seat);
    auto keyboard=zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(input.keyboards,input.seat);
    auto context=xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    xkb_rule_names names{};names.layout="us";
    auto map=xkb_keymap_new_from_names(context,&names,XKB_KEYMAP_COMPILE_NO_FLAGS);
    if(!map)return 9;
    auto mapText=xkb_keymap_get_as_string(map,XKB_KEYMAP_FORMAT_TEXT_V1);
    const size_t mapSize=std::strlen(mapText)+1;
    const int fd=memfd_create("bwm-traditional-test-keymap",MFD_CLOEXEC);
    if(fd<0||write(fd,mapText,mapSize)!=ssize_t(mapSize))return 9;
    zwp_virtual_keyboard_v1_keymap(keyboard,WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1,fd,mapSize);
    close(fd);free(mapText);
    const auto alt=xkb_keymap_mod_get_index(map,XKB_MOD_NAME_ALT);
    if(alt==XKB_MOD_INVALID||alt>=32)return 9;
    xkb_keymap_unref(map);xkb_context_unref(context);
    if(wl_display_roundtrip(display)<0)return 8;
    std::cout<<"ready\n"<<std::flush;
    for(std::string line;std::getline(std::cin,line);) {
        std::istringstream stream(line);std::string op;stream>>op;
        auto time=uint32_t(std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
        if(op=="move") {
            uint32_t x,y,w,h;if(!(stream>>x>>y>>w>>h)||!w||!h)return 7;
            zwlr_virtual_pointer_v1_motion_absolute(pointer,time,x,y,w,h);
        } else if(op=="down"||op=="up") {
            zwlr_virtual_pointer_v1_button(pointer,time,0x110,op=="down"?WL_POINTER_BUTTON_STATE_PRESSED:WL_POINTER_BUTTON_STATE_RELEASED);
        } else if(op=="alt-down"||op=="alt-up") {
            const bool down=op=="alt-down";
            zwp_virtual_keyboard_v1_key(keyboard,time,56,down?WL_KEYBOARD_KEY_STATE_PRESSED:WL_KEYBOARD_KEY_STATE_RELEASED);
            zwp_virtual_keyboard_v1_modifiers(keyboard,down?(1u<<alt):0,0,0,0);
        } else return 7;
        zwlr_virtual_pointer_v1_frame(pointer);
        if(wl_display_roundtrip(display)<0)return 8;
        std::cout<<"ok\n"<<std::flush;
    }
    zwp_virtual_keyboard_v1_destroy(keyboard);
    zwlr_virtual_pointer_v1_destroy(pointer);wl_display_flush(display);wl_display_disconnect(display);
}
