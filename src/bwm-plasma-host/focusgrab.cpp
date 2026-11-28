// SPDX-License-Identifier: GPL-2.0-or-later
#include "focusgrab.h"
#include "qwayland-hyprland-focus-grab-v1.h"
#include <QGuiApplication>
#include <QWaylandClientExtensionTemplate>
#include <QWindow>
#include <QPlatformSurfaceEvent>
#include <QTimer>
#include <qpa/qplatformnativeinterface.h>

namespace {
class Manager : public QWaylandClientExtensionTemplate<Manager>, public QtWayland::hyprland_focus_grab_manager_v1 {
public:
    Manager():QWaylandClientExtensionTemplate<Manager>(1){initialize();}
    ~Manager() override{if(isActive())destroy();}
};
Manager *manager() {
    if(!QGuiApplication::platformName().startsWith(QLatin1String("wayland")))return nullptr;
    static Manager *instance=new Manager; // Lives with the Wayland connection of the process.
    return instance->isActive() ? instance : nullptr;
}
wl_surface *surfaceFor(QWindow *window) {
    if(!window || !window->handle() || !window->isVisible() || !window->isExposed())return nullptr;
    auto *native=QGuiApplication::platformNativeInterface();
    return native ? static_cast<wl_surface*>(native->nativeResourceForWindow("surface",window)) : nullptr;
}
}

class FocusGrabClient : public QtWayland::hyprland_focus_grab_v1 {
public:
    FocusGrabClient(::hyprland_focus_grab_v1 *object,FocusGrab *owner):QtWayland::hyprland_focus_grab_v1(object),m_owner(owner){}
    ~FocusGrabClient() override{destroy();}
protected:
    void hyprland_focus_grab_v1_cleared() override{
        const QPointer<FocusGrab> owner=m_owner;
        if(owner)owner->onCompositorCleared();
    }
private:
    QPointer<FocusGrab> m_owner;
};

FocusGrab::FocusGrab(QObject *parent):QObject(parent){}
FocusGrab::~FocusGrab(){stop();}
bool FocusGrab::available(){return manager();}
bool FocusGrab::start(const QList<QWindow*> &windows,const QList<QWindow*> &transient) {
    stop();
    for(auto *window:transient)m_transientRequested.append(window);
    auto *m=manager();
    if(!m || windows.isEmpty() || !windows.first() || windows.first()->flags().testFlag(Qt::WindowDoesNotAcceptFocus))return false;
    QList<wl_surface*> surfaces;
    for(auto *window:windows) {
        auto *surface=surfaceFor(window);
        if(!surface)return false; // Never silently commit a partial whitelist.
        if(!surfaces.contains(surface))surfaces.append(surface);
    }
    QList<QPair<QWindow*,wl_surface*>> extra;
    auto whitelisted=surfaces;
    QList<QWindow*> companions=transient;
    // A click outside a Hyprland grab is delivered to the old pointer surface,
    // then dismisses the grab. Whitelist the other panels too, so switching to
    // their launcher/applets works with that same click (also from an explorer
    // or desktop side panel). They are optional companions: hiding/removing an
    // unrelated panel must not close this popup. Application/desktop surfaces
    // stay outside, preserving native dismissal and click-to-focus.
    for(auto *window:QGuiApplication::allWindows())
        if(window->property("bwmLayerPanel").toBool() && !companions.contains(window))companions.append(window);
    for(auto *window:companions) {
        if(!window || windows.contains(window))continue;
        auto *surface=surfaceFor(window);
        if(surface && !whitelisted.contains(surface)) {
            whitelisted.append(surface);
            extra.append({window,surface}); // Optional.
        }
    }
    m_client=new FocusGrabClient(m->create_grab(),this);
    // Hyprland 0.56.2 CFocusGrab::refocusKeyboard gives the keyboard to the first committed
    // surface of an unordered map when the focused one is not whitelisted. With the panel in
    // the same commit it could pick the panel: Qt then reports the panel view as the focus
    // window and PopupPlasmaWindow hides the popup it just opened (launcher closing at once).
    // Commit the destination alone first, so refocusKeyboard can only choose it; the next
    // commit finds that surface focused and committed and keeps it.
    m_client->add_surface(surfaces.first());
    m_client->commit();
    if(surfaces.size()>1 || !extra.isEmpty()) {
        for(int i=1;i<surfaces.size();++i)m_client->add_surface(surfaces.at(i));
        for(const auto &pair:extra)m_client->add_surface(pair.second);
        m_client->commit();
    }
    for(auto *window:windows) {
        if(m_windows.contains(window))continue;
        m_windows.append(window);
        window->installEventFilter(this);
        m_connections.append(connect(window,&QWindow::visibleChanged,this,[this](bool visible){if(!visible)stop();}));
        m_connections.append(connect(window,&QObject::destroyed,this,[this]{stop();}));
    }
    for(const auto &pair:extra) {
        QWindow *window=pair.first;
        m_transient.insert(window,pair.second);
        window->installEventFilter(this);
        m_connections.append(connect(window,&QWindow::visibleChanged,this,[this,window](bool visible){if(!visible)dropTransient(window);}));
        m_connections.append(connect(window,&QObject::destroyed,this,[this,window]{m_transient.remove(window);}));
    }
    return true;
}
void FocusGrab::dropTransient(QWindow *window) {
    auto it=m_transient.find(window);
    if(it==m_transient.end())return;
    window->removeEventFilter(this);
    if(m_client){m_client->remove_surface(it.value());m_client->commit();}
    m_transient.erase(it);
}
void FocusGrab::onCompositorCleared(){
    if(suspendForChildPopup())return;
    stop();
    Q_EMIT cleared();
}
static bool isPopupWindow(QWindow *window){
    return window && (window->flags() & Qt::WindowType_Mask)==Qt::Popup && window->isVisible();
}
QWindow *FocusGrab::childPopup()const{
    QWindow *fallback=nullptr;
    for(auto *window:QGuiApplication::allWindows()) {
        if(!isPopupWindow(window))continue;
        for(auto *parent=window->transientParent();parent;parent=parent->transientParent())
            for(const auto &member:m_windows)if(member==parent)return window;
        for(auto *parent=window->transientParent();parent;parent=parent->transientParent())
            for(const auto &member:m_suspendedWindows)if(member==parent)return window;
        if(!fallback)fallback=window;
    }
    // Qt may parent the menu to another of our windows; only this process can have created
    // the xdg_popup grab that ended ours while it pointer-grabbed the seat.
    return fallback;
}
bool FocusGrab::suspendForChildPopup(){
    QWindow *popup=childPopup();
    if(!popup)return false;
    if(!m_suspended) {
        m_suspendedWindows=m_windows;
        m_suspendedTransient=m_transientRequested;
    }
    // The compositor already ended the grab: drop our object and watchers, keep the plan.
    const auto windows=m_suspendedWindows;const auto transient=m_suspendedTransient;
    stop();
    m_suspendedWindows=windows;m_suspendedTransient=transient;m_suspended=true;
    m_childPopup=popup;
    disconnect(m_childConnection);
    m_childConnection=connect(popup,&QWindow::visibleChanged,this,[this](bool visible){
        if(!visible)QTimer::singleShot(0,this,[this]{resumeAfterChildPopup();});
    });
    // A primary window closing meanwhile (an action of the menu, Escape) ends the plan.
    for(const auto &window:m_suspendedWindows)
        if(window)m_connections.append(connect(window,&QWindow::visibleChanged,this,[this](bool visible){if(!visible)stop();}));
    return true;
}
void FocusGrab::resumeAfterChildPopup(){
    if(!m_suspended)return;
    if(QWindow *other=childPopup()) {
        // A submenu or a new menu is still open: wait for that one.
        m_childPopup=other;disconnect(m_childConnection);
        m_childConnection=connect(other,&QWindow::visibleChanged,this,[this](bool visible){
            if(!visible)QTimer::singleShot(0,this,[this]{resumeAfterChildPopup();});
        });
        return;
    }
    QList<QWindow*> windows,transient;
    for(const auto &window:m_suspendedWindows) {
        if(!window || !window->isVisible()){stop();return;}
        windows.append(window);
    }
    for(const auto &window:m_suspendedTransient)if(window)transient.append(window);
    const int attempts=m_resumeAttempts;
    if(start(windows,transient)){m_resumeAttempts=0;return;}
    if(attempts>=20) {
        // Never left exposed again: behave as before, like a click outside.
        m_resumeAttempts=0;stop();Q_EMIT cleared();return;
    }
    {
        // Not exposed yet after the menu: Hyprland refocused the parent layer; retry briefly.
        m_resumeAttempts=attempts+1;
        m_suspendedWindows.clear();
        for(auto *window:windows)m_suspendedWindows.append(window);
        for(auto *window:transient)m_suspendedTransient.append(window);
        m_suspended=true;
        QTimer::singleShot(30,this,[this]{resumeAfterChildPopup();});
    }
}
void FocusGrab::stop(){
    m_suspended=false;m_resumeAttempts=0;
    m_suspendedWindows.clear();m_suspendedTransient.clear();m_transientRequested.clear();
    disconnect(m_childConnection);m_childPopup.clear();
    for(const auto &connection:m_connections)disconnect(connection);
    m_connections.clear();
    for(const auto &window:m_windows)if(window)window->removeEventFilter(this);
    m_windows.clear();
    for(auto it=m_transient.cbegin();it!=m_transient.cend();++it)it.key()->removeEventFilter(this);
    m_transient.clear();
    delete m_client;m_client=nullptr;
}
bool FocusGrab::eventFilter(QObject *object,QEvent *event){
    if(event->type()==QEvent::Hide || (event->type()==QEvent::PlatformSurface &&
       static_cast<QPlatformSurfaceEvent*>(event)->surfaceEventType()==QPlatformSurfaceEvent::SurfaceAboutToBeDestroyed)) {
        auto *window=qobject_cast<QWindow*>(object);
        if(window && m_transient.contains(window))dropTransient(window);
        else stop();
    }
    return false;
}
