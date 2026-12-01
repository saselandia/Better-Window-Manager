// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
// A real GTK CSD, only on the fresh compositor authenticated by its socket peer.
#include <gtk/gtk.h>
#include <gdk/gdkwayland.h>
#include <wayland-client.h>
#include <sys/socket.h>
#include <sys/mman.h>
#include <unistd.h>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QDir>
#include <cstdlib>
#include <algorithm>
#include <vector>
#include <cstring>

static QString root;
static GtkWidget *window=nullptr,*second=nullptr;
static GtkWidget* canvas=nullptr;
static wl_surface* child=nullptr;
static void addSubsurface() {
    const bool opaque=qEnvironmentVariableIsSet("BWM_R6_CSD_OPAQUE_SUBSURFACE");
    if(child || (!opaque && !qEnvironmentVariableIsSet("BWM_R6_CSD_SUBSURFACE")))return;
    auto* display=gdk_wayland_display_get_wl_display(gdk_display_get_default());
    struct Globals {wl_compositor* compositor=nullptr;wl_subcompositor* sub=nullptr;wl_shm* shm=nullptr;} globals;
    auto* registry=wl_display_get_registry(display);
    const wl_registry_listener listener{
        [](void* data,wl_registry* registry,uint32_t id,const char* name,uint32_t){
            auto& g=*static_cast<Globals*>(data);
            if(!std::strcmp(name,"wl_compositor"))g.compositor=static_cast<wl_compositor*>(wl_registry_bind(registry,id,&wl_compositor_interface,3));
            if(!std::strcmp(name,"wl_subcompositor"))g.sub=static_cast<wl_subcompositor*>(wl_registry_bind(registry,id,&wl_subcompositor_interface,1));
            if(!std::strcmp(name,"wl_shm"))g.shm=static_cast<wl_shm*>(wl_registry_bind(registry,id,&wl_shm_interface,1));
        },[](void*,wl_registry*,uint32_t){}
    };
    wl_registry_add_listener(registry,&listener,&globals);wl_display_roundtrip(display);
    if(!globals.compositor||!globals.sub||!globals.shm)std::abort();
    child=wl_compositor_create_surface(globals.compositor);
    auto* parent=gdk_wayland_window_get_wl_surface(gtk_widget_get_window(window));
    auto* sub=wl_subcompositor_get_subsurface(globals.sub,child,parent);
    int x=0,y=0;gtk_widget_translate_coordinates(canvas,window,0,0,&x,&y);
    int frameW=0,contentH=0;gtk_window_get_size(GTK_WINDOW(window),&frameW,&contentH);
    const int headerH=gtk_widget_get_allocated_height(gtk_window_get_titlebar(GTK_WINDOW(window)));
    wl_subsurface_set_position(sub,opaque?x:x+60,opaque?y-headerH:y+60);wl_subsurface_set_desync(sub);
    auto* input=wl_compositor_create_region(globals.compositor);wl_surface_set_input_region(child,input);wl_region_destroy(input);
    const int scale=gdk_window_get_scale_factor(gtk_widget_get_window(window));
    const int logicalW=opaque?frameW:36,logicalH=opaque?contentH+headerH:24;
    const int w=logicalW*scale,h=logicalH*scale;
    std::vector<uint32_t> pixels(w*h,opaque?0:0xffe89037);
    if(opaque){
        // A browser-like content surface spans the frame, but declares only its
        // painted content opaque. Its transparent header must retain the GTK frame.
        std::fill(pixels.begin()+headerH*scale*w,pixels.end(),0xff2a6f97);
        auto* region=wl_compositor_create_region(globals.compositor);
        wl_region_add(region,0,headerH,frameW,contentH);
        wl_surface_set_opaque_region(child,region);wl_region_destroy(region);
    }
    const int fd=memfd_create("bwm-csd-sub-test",MFD_CLOEXEC);
    if(fd<0||write(fd,pixels.data(),pixels.size()*4)!=ssize_t(pixels.size()*4))std::abort();
    auto* pool=wl_shm_create_pool(globals.shm,fd,pixels.size()*4);
    auto* buffer=wl_shm_pool_create_buffer(pool,0,w,h,w*4,WL_SHM_FORMAT_ARGB8888);
    wl_surface_set_buffer_scale(child,scale);wl_surface_attach(child,buffer,0,0);wl_surface_damage(child,0,0,logicalW,logicalH);wl_surface_commit(child);
    wl_shm_pool_destroy(pool);close(fd);wl_registry_destroy(registry);
    gtk_widget_queue_draw(window);wl_display_flush(display);
}
static int sequence=-1;
static int clicks=0;
static double clickX=0,clickY=0;
static gboolean clicked(GtkWidget*,GdkEventButton* event,gpointer) {
    ++clicks;clickX=event->x;clickY=event->y;return FALSE;
}
static gboolean paint(GtkWidget*,cairo_t* cr,gpointer) {
    cairo_set_source_rgb(cr,42./255,111./255,151./255);cairo_paint(cr);return TRUE;
}
static gboolean tick(gpointer) {
    QFile file(root+"/command.json");if(!file.open(QIODevice::ReadOnly))return G_SOURCE_CONTINUE;
    auto doc=QJsonDocument::fromJson(file.readAll()).object();int next=doc["sequence"].toInt(-1);
    if(next<=sequence)return G_SOURCE_CONTINUE;
    sequence=next;
    addSubsurface();
    if(doc["quit"].toBool()){gtk_main_quit();return G_SOURCE_REMOVE;}
    if(doc.contains("size")){auto size=doc["size"].toArray();gtk_window_resize(GTK_WINDOW(window),size[0].toInt(),size[1].toInt());}
    if(doc.contains("second")){
        if(doc["second"].toBool()&&!second){second=gtk_window_new(GTK_WINDOW_TOPLEVEL);gtk_window_set_titlebar(GTK_WINDOW(second),gtk_header_bar_new());gtk_window_set_default_size(GTK_WINDOW(second),120,80);gtk_widget_show_all(second);gtk_window_present(GTK_WINDOW(second));}
        else if(!doc["second"].toBool()&&second){gtk_widget_destroy(second);second=nullptr;gtk_window_present(GTK_WINDOW(window));}
    }
    if(doc.contains("maximized")){if(doc["maximized"].toBool())gtk_window_maximize(GTK_WINDOW(window));else gtk_window_unmaximize(GTK_WINDOW(window));}
    if(doc.contains("visible")){if(doc["visible"].toBool())gtk_widget_show(window);else gtk_widget_hide(window);}
    // Flush state after GTK has processed the resize and the compositor's configure.
    g_timeout_add(400,[](gpointer data)->gboolean {
        auto* value=static_cast<int*>(data);
        int w=0,h=0;gtk_window_get_size(GTK_WINDOW(window),&w,&h);
        QJsonObject out{{"sequence",*value},{"created",true},{"theme",qEnvironmentVariable("BWM_R6_GTK_THEME","adw-gtk3-dark")},
            {"width",w},{"height",h},{"dpr",gdk_window_get_scale_factor(gtk_widget_get_window(window))},
            {"frameWidth",gtk_widget_get_allocated_width(window)},{"frameHeight",gtk_widget_get_allocated_height(window)},
            {"headerHeight",gtk_widget_get_allocated_height(gtk_window_get_titlebar(GTK_WINDOW(window)))},
            {"clicks",clicks},{"clickX",clickX},{"clickY",clickY},
            {"active",bool(gtk_window_is_active(GTK_WINDOW(window)))}};
        QFile state(root+"/state.json");if(state.open(QIODevice::WriteOnly))state.write(QJsonDocument(out).toJson());
        delete value;return G_SOURCE_REMOVE;
    },new int(sequence));
    return G_SOURCE_CONTINUE;
}
int main(int argc,char** argv) {
    root=QFileInfo(qEnvironmentVariable("BWM_R6_TEST_ROOT")).canonicalFilePath();
    if(!root.startsWith(QDir::tempPath()+"/bwm-r6-surface-")||qEnvironmentVariable("WAYLAND_DISPLAY")!=qEnvironmentVariable("BWM_R6_WAYLAND_DISPLAY"))return 2;
    for(auto key:{"XDG_CONFIG_HOME","XDG_DATA_HOME","XDG_CACHE_HOME"})if(!QFileInfo(qEnvironmentVariable(key)).canonicalFilePath().startsWith(root+"/"))return 2;
    g_set_prgname("bwm-csd-native");
    if(!gtk_init_check(&argc,&argv))return 3;
    auto* display=gdk_display_get_default();if(!GDK_IS_WAYLAND_DISPLAY(display))return 4;
    auto* wl=gdk_wayland_display_get_wl_display(display);ucred cred{};socklen_t n=sizeof(cred);
    if(getsockopt(wl_display_get_fd(wl),SOL_SOCKET,SO_PEERCRED,&cred,&n)||cred.uid!=getuid()||cred.pid!=qEnvironmentVariableIntValue("BWM_R6_COMPOSITOR_PID"))return 5;
    auto theme=qEnvironmentVariable("BWM_R6_GTK_THEME","adw-gtk3-dark").toUtf8();
    g_object_set(gtk_settings_get_default(),"gtk-theme-name",theme.constData(),"gtk-font-name","Noto Sans 10",nullptr);
    window=gtk_window_new(GTK_WINDOW_TOPLEVEL);gtk_window_set_default_size(GTK_WINDOW(window),420,280);
    auto* header=gtk_header_bar_new();gtk_header_bar_set_title(GTK_HEADER_BAR(header),"BWM native frame");gtk_header_bar_set_show_close_button(GTK_HEADER_BAR(header),TRUE);gtk_window_set_titlebar(GTK_WINDOW(window),header);
    auto* area=gtk_drawing_area_new();canvas=area;g_signal_connect(area,"draw",G_CALLBACK(paint),nullptr);gtk_container_add(GTK_CONTAINER(window),area);
    gtk_widget_add_events(area,GDK_BUTTON_PRESS_MASK);g_signal_connect(area,"button-press-event",G_CALLBACK(clicked),nullptr);
    gtk_widget_set_size_request(area,180,90);
    gtk_widget_show_all(window);g_timeout_add(50,tick,nullptr);gtk_main();return 0;
}
