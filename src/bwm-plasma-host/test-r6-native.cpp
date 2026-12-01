// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
// Native KWindowShadow client used only by the disposable R6 compositor driver.
#include <QApplication>
#include <QQuickWindow>
#include <QQmlEngine>
#include <QQmlComponent>
#include <QQuickItem>
#include <QBackingStore>
#include <QPainter>
#include <QFile>
#include <QFileInfo>
#include <QDir>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QCryptographicHash>
#include <QTimer>
#include <KWindowShadow>
#include <KWindowEffects>
#include <KConfigGroup>
#include <Plasma/Theme>
#include <PlasmaQuick/Dialog>
#include <PlasmaQuick/PopupPlasmaWindow>
#include "themeeffectpolicy.h"
#include <KSvg/Svg>
#include <KSvg/ImageSet>
#include <LayerShellQt/Window>
#include <wayland-client.h>
#include <sys/socket.h>
#include <unistd.h>
#include <memory>
#include <array>
#include "surfaces.h"
#include "r6-alpha-client.h"
#include <qpa/qplatformnativeinterface.h>
#include <QGuiApplication>
#include <limits>
#include <cstring>

static void require(bool ok,const char *why){if(!ok)qFatal("%s",why);}
int main(int argc,char **argv){
    const auto root=QFileInfo(qEnvironmentVariable("BWM_R6_TEST_ROOT")).canonicalFilePath();
    require(root.startsWith(QDir::tempPath()+"/bwm-r6-surface-"),"Not a disposable R6 root");
    for(const auto *key:{"XDG_CONFIG_HOME","XDG_CACHE_HOME","XDG_DATA_HOME"})require(QFileInfo(qEnvironmentVariable(key)).canonicalFilePath().startsWith(root+"/"),key);
    require(qEnvironmentVariable("DBUS_SESSION_BUS_ADDRESS").startsWith("unix:path="+root+"/"),"Not a private bus");
    require(qEnvironmentVariable("WAYLAND_DISPLAY")==qEnvironmentVariable("BWM_R6_WAYLAND_DISPLAY"),"Wrong test display");
    auto *peer=wl_display_connect(qPrintable(qEnvironmentVariable("WAYLAND_DISPLAY")));require(peer,"Cannot connect test peer");
    ucred credentials{};socklen_t length=sizeof(credentials);
    require(getsockopt(wl_display_get_fd(peer),SOL_SOCKET,SO_PEERCRED,&credentials,&length)==0 && credentials.uid==getuid() &&
        credentials.pid==qEnvironmentVariableIntValue("BWM_R6_COMPOSITOR_PID"),"The display is not the fresh compositor");wl_display_disconnect(peer);
    QApplication app(argc,argv);app.setQuitOnLastWindowClosed(false);
    std::unique_ptr<ThemeEffectPolicy> effectPolicy;
    if(qEnvironmentVariableIsSet("BWM_R6_THEME_EFFECT_POLICY"))effectPolicy=std::make_unique<ThemeEffectPolicy>(&app);
    auto *display=qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>()->display();
    wp_alpha_modifier_v1 *alphaManager=nullptr;wp_alpha_modifier_surface_v1 *alphaSurface=nullptr;double opacity=1;
    auto *registry=wl_display_get_registry(display);
    const wl_registry_listener globals{[](void *data,wl_registry *registry,uint32_t name,const char *interface,uint32_t){
        if(!std::strcmp(interface,wp_alpha_modifier_v1_interface.name))*static_cast<wp_alpha_modifier_v1**>(data)=static_cast<wp_alpha_modifier_v1*>(wl_registry_bind(registry,name,&wp_alpha_modifier_v1_interface,1));
    },[](void*,wl_registry*,uint32_t){}};
    wl_registry_add_listener(registry,&globals,&alphaManager);require(wl_display_roundtrip(display)>=0,"Cannot read private globals");
    Plasma::Theme theme;
    QQmlEngine engine;QQmlComponent component(&engine);component.setData("import QtQuick\nRectangle { color: \"#707070\" }",QUrl());
    std::unique_ptr<QObject> qmlEffectPolicy;
    if(qEnvironmentVariableIsSet("BWM_R6_QML_THEME_EFFECT_POLICY")) {
        QFile source(qEnvironmentVariable("BWM_R6_QML_THEME_EFFECT_POLICY"));
        require(source.open(QIODevice::ReadOnly),"Cannot read the QML effect policy");
        // Keep the actual adapter body, without implicitly importing adjacent
        // Quickshell-only runtime singletons into this native Qt test client.
        QQmlComponent policy(&engine);policy.setData(source.readAll(),QUrl());
        qmlEffectPolicy.reset(policy.create());
        require(bool(qmlEffectPolicy),qPrintable(policy.errorString()));
    }
    QQuickWindow backdrop;backdrop.setColor(QColor("#808080"));backdrop.resize(1280,800);
    // A separate raster subsurface produces real small wl_surface damage;
    // changing a QQuickItem can make its full-screen EGL parent repaint fully.
    QWindow patchWindow(&backdrop);patchWindow.setFlags(Qt::SubWindow|Qt::FramelessWindowHint);
    patchWindow.setSurfaceType(QSurface::RasterSurface);patchWindow.setGeometry(410,260,12,12);
    QBackingStore patchStore(&patchWindow);
    const bool effects=qEnvironmentVariableIsSet("BWM_R6_EFFECTS");
    std::unique_ptr<QObject> pattern;
    if(effects || qEnvironmentVariableIsSet("BWM_R6_NATIVE_THEME_BLUR")) {
        // BWM_R6_EFFECTS_PATTERN=edge: four large quadrants crossing the blurred half of the
        // fixture (320,220 180x120): the blurred step profile measures the blur radius.
        const QByteArray quadrants="import QtQuick\nItem { width: 1280; height: 800; Repeater { model: 4; Rectangle { required property int index; x: index % 2 ? 365 : 0; y: index < 2 ? 0 : 280; width: index % 2 ? 915 : 365; height: index < 2 ? 280 : 520; color: (index === 0 || index === 3) ? '#202020' : '#e0e0e0' } } }";
        QByteArray colored=quadrants;colored.replace("#202020","#283c86");colored.replace("#e0e0e0","#cda52d");
        const QByteArray squares="import QtQuick\nItem { width: 1280; height: 800; Repeater { model: 640; Rectangle { required property int index; x: (index % 32)*40; y: Math.floor(index / 32)*40; width: 40; height: 40; color: (index % 32 + Math.floor(index / 32)) % 2 ? '#404040' : '#c0c0c0' } } }";
        // A bright area 210 logical px away from the requested region: KWin's
        // region + 150 px capture must not mix it into this dark surface. The
        // old tiny checker/quadrant fixture hid an excessively wide blur kernel.
        const QByteArray distant="import QtQuick\nRectangle { width: 1280; height: 800; color: '#202020'; Rectangle { y: 550; width: 1280; height: 250; color: '#ffe000' } }";
        const auto patternName=qgetenv("BWM_R6_EFFECTS_PATTERN");
        QQmlComponent checker(&engine);checker.setData(patternName=="color-edge"?colored:patternName=="edge"?quadrants:patternName=="distant"?distant:squares,QUrl());
        pattern.reset(checker.create());auto *p=qobject_cast<QQuickItem*>(pattern.get());require(p,"Checkerboard fixture did not load");p->setParentItem(backdrop.contentItem());
    }
    auto *background=LayerShellQt::Window::get(&backdrop);
    background->setLayer(LayerShellQt::Window::LayerBackground);
    background->setAnchors(LayerShellQt::Window::Anchors::fromInt(LayerShellQt::Window::AnchorTop|LayerShellQt::Window::AnchorBottom|LayerShellQt::Window::AnchorLeft|LayerShellQt::Window::AnchorRight));
    background->setExclusiveZone(-1);background->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityNone);background->setScope("bwm-r6-background");backdrop.show();
    // Controlled backdrop for real toolkit clients in the exterior-shadow comparison.
    if(qEnvironmentVariable("BWM_R6_CLIENT_KIND")=="background")return app.exec();
    const bool dialogMode=qEnvironmentVariable("BWM_R6_CLIENT_KIND")=="dialog";
    const bool popupMode=qEnvironmentVariable("BWM_R6_CLIENT_KIND")=="popup";
    const QString nativePrefix=qEnvironmentVariable("BWM_R6_SVG_PREFIX",QStringLiteral("dialogs/background"));
    // A normal xdg_toplevel asking for server-side decoration: the compositor's
    // KDecoration (KWin) or bwm-decorator + breezebars (Hyprland) draws frame and shadow.
    const bool decoratedMode=qEnvironmentVariable("BWM_R6_CLIENT_KIND")=="decorated";
    if(decoratedMode)QGuiApplication::setDesktopFileName("bwm-r6-decorated");
    std::unique_ptr<QQuickWindow> holder;
    if(dialogMode)holder=std::make_unique<PlasmaQuick::Dialog>();
    else if(popupMode)holder=std::make_unique<PlasmaQuick::PopupPlasmaWindow>(nativePrefix);
    else holder=std::make_unique<QQuickWindow>();
    const int fixtureWidth=qEnvironmentVariableIntValue("BWM_R6_WIDTH")?qEnvironmentVariableIntValue("BWM_R6_WIDTH"):180;
    const int fixtureHeight=qEnvironmentVariableIntValue("BWM_R6_HEIGHT")?qEnvironmentVariableIntValue("BWM_R6_HEIGHT"):120;
    auto &window=*holder;window.setColor(decoratedMode?QColor("#2a6f97"):QColor(Qt::transparent));
    // Decorated + effects: a translucent normal window over the pattern, to check which windows
    // get blur (KWin: only those that ask for it).
    if(decoratedMode&&effects){QSurfaceFormat format=window.format();format.setAlphaBufferSize(8);window.setFormat(format);window.setColor(QColor("#80707070"));}window.resize(decoratedMode?QSize(360,240):QSize(fixtureWidth,fixtureHeight));
    if(decoratedMode)window.setTitle("BWM R6");
    else {
    auto *layer=LayerShellQt::Window::get(&window);layer->setLayer(LayerShellQt::Window::LayerTop);
    layer->setAnchors(LayerShellQt::Window::Anchors::fromInt(LayerShellQt::Window::AnchorTop|LayerShellQt::Window::AnchorLeft));
    layer->setMargins(QMargins(320,220,0,0));layer->setExclusiveZone(-1);layer->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityNone);layer->setScope("bwm-r6-shadow-client");
    }
    std::unique_ptr<QObject> object(component.create());auto *item=qobject_cast<QQuickItem*>(object.get());require(item,"Fixture QML did not load");
    // A native frame must remain visible through its content. The old opaque
    // fixture rectangle tested shadows but hid the theme's interior alpha.
    if(dialogMode || popupMode)item->setProperty("color",QColor(Qt::transparent));
    item->setSize(window.size());item->setImplicitWidth(fixtureWidth);item->setImplicitHeight(fixtureHeight);
    if(dialogMode) {
        BwmSurface::ensureNativeEffectsCommit(&window);
        auto *dialog=static_cast<PlasmaQuick::Dialog*>(&window);
        dialog->setLocation(Plasma::Types::Floating);dialog->setHideOnWindowDeactivate(false);dialog->setMainItem(item);
    } else if(popupMode) {
        BwmSurface::ensureNativeEffectsCommit(&window);
        static_cast<PlasmaQuick::PopupPlasmaWindow*>(&window)->setMainItem(item);
    } else if(!decoratedMode) item->setParentItem(window.contentItem());
    if(effects)item->setProperty("color",QColor("#80707070"));
    if(!dialogMode && !popupMode) {
        QObject::connect(&window,&QWindow::widthChanged,&window,[&]{item->setWidth(window.width());});QObject::connect(&window,&QWindow::heightChanged,&window,[&]{item->setHeight(window.height());});
    }
    KSvg::Svg svg;svg.setImagePath(popupMode?nativePrefix:QStringLiteral("dialogs/background"));
    std::array<KWindowShadowTile::Ptr,8> tiles;
    const QStringList names{"top","topright","right","bottomright","bottom","bottomleft","left","topleft"};
    const auto reloadTiles=[&]{for(int i=0;i<8;++i){tiles[i]=KWindowShadowTile::Ptr::create();tiles[i]->setImage(svg.pixmap("shadow-"+names[i]).toImage());}};
    reloadTiles();
    KWindowShadow shadow;shadow.setWindow(&window);int borders=15;bool wantsShadow=true;
    const auto applyShadow=[&]{
        if(dialogMode || popupMode || decoratedMode)return true; // Native windows own their frame/shadows.
        shadow.destroy();
        shadow.setTopTile(borders&1?tiles[0]:nullptr);shadow.setTopRightTile((borders&3)==3?tiles[1]:nullptr);
        shadow.setRightTile(borders&2?tiles[2]:nullptr);shadow.setBottomRightTile((borders&6)==6?tiles[3]:nullptr);
        shadow.setBottomTile(borders&4?tiles[4]:nullptr);shadow.setBottomLeftTile((borders&12)==12?tiles[5]:nullptr);
        shadow.setLeftTile(borders&8?tiles[6]:nullptr);shadow.setTopLeftTile((borders&9)==9?tiles[7]:nullptr);
        const auto margin=[&](QString edge,int fallback,bool width){const auto size=svg.elementSize("shadow-hint-"+edge+"-margin").toSize();return size.isValid()?(width?size.width():size.height()):fallback;};
        const QMargins padding(borders&8?margin("left",tiles[6]->image().width(),true):0,borders&1?margin("top",tiles[0]->image().height(),false):0,
            borders&2?margin("right",tiles[2]->image().width(),true):0,borders&4?margin("bottom",tiles[4]->image().height(),false):0);
        shadow.setPadding(padding);return !wantsShadow || shadow.create();
    };
    window.show();
    std::unique_ptr<QQuickWindow> second;
    int sequence=-1;QTimer timer;timer.setInterval(50);
    QObject::connect(&timer,&QTimer::timeout,&app,[&]{
        if(!window.isExposed() && sequence<0)return;
        QFile command(root+"/command.json");if(!command.open(QIODevice::ReadOnly))return;
        const auto doc=QJsonDocument::fromJson(command.readAll()).object();const int next=doc["sequence"].toInt(-1);if(next<=sequence)return;
        if(doc["quit"].toBool()){app.quit();return;}
        sequence=next;
        if(doc.contains("patch")){
            patchWindow.setVisible(doc["patch"].toBool());
            QTimer::singleShot(50,&app,[&]{
                if(patchWindow.isVisible()){
                    patchStore.resize(patchWindow.size());
                    const QRegion dirty(QRect(QPoint(),patchWindow.size()));patchStore.beginPaint(dirty);
                    {QPainter paint(patchStore.paintDevice());paint.fillRect(QRect(QPoint(),patchWindow.size()),QColor("#bd2376"));}
                    patchStore.endPaint();patchStore.flush(dirty);
                }
                // Latch a synchronized child without repainting/damaging the
                // unchanged EGL parent, or the foreground Plasma window.
                auto *parent=static_cast<wl_surface*>(QGuiApplication::platformNativeInterface()->nativeResourceForWindow("surface",&backdrop));
                if(parent)wl_surface_commit(parent);
            });
        }
        if(doc.contains("blurSetting")) {
            auto config=KSharedConfig::openConfig(QStringLiteral("kwinrc"));
            KConfigGroup group(config,QStringLiteral("Plugins"));
            group.writeEntry("blurEnabled",doc["blurSetting"].toBool(),KConfig::Notify);
            config->sync();
        }
        if(doc.contains("size")){auto size=doc["size"].toArray();
            if(dialogMode){item->setImplicitWidth(size[0].toInt());item->setImplicitHeight(size[1].toInt());item->setSize({double(size[0].toInt()),double(size[1].toInt())});}
            else window.resize(size[0].toInt(),size[1].toInt());}
        if(doc.contains("borders"))borders=doc["borders"].toInt()&15;
        if(doc.contains("prefix")){svg.setImagePath(doc["prefix"].toString());reloadTiles();}
        if(doc.contains("shadow"))wantsShadow=doc["shadow"].toBool();
        if(doc.contains("opacity")) {
            require(alphaManager,"Native alpha-modifier protocol unavailable");
            auto *surface=static_cast<wl_surface*>(QGuiApplication::platformNativeInterface()->nativeResourceForWindow("surface",&window));require(surface,"No fixture surface for alpha modifier");
            if(!alphaSurface)alphaSurface=wp_alpha_modifier_v1_get_surface(alphaManager,surface);
            opacity=qBound(0.0,doc["opacity"].toDouble(),1.0);
            wp_alpha_modifier_surface_v1_set_multiplier(alphaSurface,uint32_t(std::numeric_limits<uint32_t>::max()*opacity));
        }
        if(doc.contains("second")) {
            // A second window of the same app takes focus: the first one turns inactive.
            if(doc["second"].toBool() && !second){second=std::make_unique<QQuickWindow>();second->setColor(QColor("#b04040"));second->setTitle("BWM R6 B");second->resize(120,80);second->show();}
            else if(!doc["second"].toBool() && second){second->close();second.reset();}
        }
        if(doc.contains("maximized"))doc["maximized"].toBool()?window.showMaximized():window.showNormal();
        if(doc["recreate"].toBool()){shadow.destroy();window.hide();window.destroy();window.show();}
        if(doc.contains("visible"))window.setVisible(doc["visible"].toBool());
        if(doc.contains("blur"))KWindowEffects::enableBlurBehind(&window,doc["blur"].toBool(),QRegion(0,0,window.width()/2,window.height()));
        const bool created=applyShadow();if(!doc.contains("patch"))window.update();
        QTimer::singleShot(doc.contains("blurSetting")?1000:250,&app,[&,created,next]{
            QJsonArray sizes;for(const auto &tile:tiles)sizes.append(QJsonArray{tile->image().width(),tile->image().height()});
            const auto p=shadow.padding();
            const auto source=svg.imageSet()->imagePath(svg.imagePath());QFile svgFile(source);
            const auto hash=svgFile.open(QIODevice::ReadOnly)?QCryptographicHash::hash(svgFile.readAll(),QCryptographicHash::Sha256).toHex():QByteArray();
            QFile output(root+"/state.json");require(output.open(QIODevice::WriteOnly|QIODevice::Truncate),"Cannot write fixture state");
            output.write(QJsonDocument(QJsonObject{{"sequence",next},{"created",created},{"shadow",shadow.isCreated()},{"borders",borders},{"theme",theme.themeName()},
                {"svgImageSet",svg.imageSet()->imageSetName()},{"svgSource",QDir(root).relativeFilePath(source)},{"svgSha256",QString::fromLatin1(hash)},
                {"imageSelectors",QJsonArray::fromStringList(svg.imageSet()->selectors())},
                {"size",QJsonArray{window.width(),window.height()}},{"dpr",window.devicePixelRatio()},{"tiles",sizes},
                {"padding",QJsonArray{p.left(),p.top(),p.right(),p.bottom()}},{"position",QJsonArray{window.x(),window.y()}},{"maximized",bool(window.windowStates() & Qt::WindowMaximized)},
                {"blurAvailable",KWindowEffects::isEffectAvailable(KWindowEffects::BlurBehind)},
                {"nativeOpacity",opacity},{"alphaModifierAvailable",bool(alphaManager)},
                {"contrastAvailable",KWindowEffects::isEffectAvailable(KWindowEffects::BackgroundContrast)}}).toJson());
        });
    });timer.start();QTimer::singleShot(90000,&app,&QCoreApplication::quit);
    const int result=app.exec();
    if(alphaSurface)wp_alpha_modifier_surface_v1_destroy(alphaSurface);
    if(alphaManager)wp_alpha_modifier_v1_destroy(alphaManager);wl_registry_destroy(registry);
    return result;
}
