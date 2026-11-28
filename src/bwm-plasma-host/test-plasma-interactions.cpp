// SPDX-License-Identifier: GPL-2.0-or-later
// Only through check-focus-safety.py: real Wayland input on its private compositor.
#include "tests/nested-input.h"
#include "viewcorona.h"
#include "panelviewhost.h"
#include "surfaces.h"
#include <KPackage/PackageLoader>
#include <Plasma/Containment>
#include <Plasma/Applet>
#include <PlasmaQuick/AppletQuickItem>
#include <PlasmaQuick/AppletPopup>
#include <QFile>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>
#include <QProcess>
#include <QQmlEngine>
#include <QQuickItem>
#include <QScreen>
#include <QScopeGuard>
#include <QElapsedTimer>
#include <QtTest>
#include <QtPlugin>
Q_IMPORT_PLUGIN(BwmWindowSystemPlugin)

namespace {
QByteArray hypr(const QStringList &args) {
    QProcess p;p.start("hyprctl",args);
    if(!p.waitForFinished(3000) || p.exitCode()!=0)return {};
    return p.readAllStandardOutput();
}
QString quoted(const QString &text) {
    auto a=QJsonDocument(QJsonArray{text}).toJson(QJsonDocument::Compact);
    return QString::fromUtf8(a.mid(1,a.size()-2));
}
QJsonObject client(qint64 pid) {
    for(const auto &v:QJsonDocument::fromJson(hypr({"-j","clients"})).array())
        if(v.toObject().value("pid").toInteger()==pid)return v.toObject();
    return {};
}
QString active(){return QJsonDocument::fromJson(hypr({"-j","activewindow"})).object().value("address").toString();}
bool popupReady(PlasmaQuick::AppletQuickItem *item) {
    for(auto *window:QGuiApplication::allWindows())
        if(auto *popup=qobject_cast<PlasmaQuick::AppletPopup*>(window);popup && popup->appletInterface()==item)
            return popup->isVisible() && popup->isExposed() && popup->isActive();
    return false;
}
QRect popupRect(PlasmaQuick::AppletQuickItem *item) {
    for(auto *window:QGuiApplication::allWindows())
        if(auto *popup=qobject_cast<PlasmaQuick::AppletPopup*>(window);popup && popup->appletInterface()==item)
            return popup->property("bwmPopupRect").toRect();
    return {};
}
void place(const QString &address,int x,int y) {
    hypr({"eval","local w=hl.get_window("+quoted("address:"+address)+"); hl.dispatch(hl.dsp.window.float({window=w,action='enable'})); hl.dispatch(hl.dsp.window.resize({window=w,x=350,y=250})); hl.dispatch(hl.dsp.window.move({window=w,x="+QString::number(x)+",y="+QString::number(y)+"}))"});
}

QWindow *visibleMenu() {
    for(auto *window:QGuiApplication::allWindows())
        if((window->flags() & Qt::WindowType_Mask)==Qt::Popup && window->isVisible())return window;
    return nullptr;
}
QQuickItem *findText(QQuickItem *root,const QStringList &texts) {
    if(!root)return nullptr;
    if(root->isVisible() && root->width()>4 && root->property("down").isValid() && texts.contains(root->property("text").toString()))return root;
    for(auto *child:root->childItems())if(auto *found=findText(child,texts))return found;
    return nullptr;
}
}

class PlasmaInteractionsTest:public QObject {
    Q_OBJECT
private Q_SLOTS:
    void initTestCase() {
        QVERIFY(qEnvironmentVariable("BWM_FOCUS_NESTED")=="1");
        BwmSurface::registerTypes();PanelViewHost::registerTypes();
    }
    void closeUsesPointerAtKeypress_data() {
        QTest::addColumn<QString>("skin");
        QTest::addColumn<bool>("overlap");
        QTest::addColumn<QString>("bindId");
        QTest::newRow("breeze")<<QString("plasma")<<false<<QString("window_close");
        QTest::newRow("breeze-stacking-without-focus")<<QString("plasma")<<true<<QString("window_close");
        QTest::newRow("breeze-native-alt-f4")<<QString("plasma")<<false<<QString("breeze_close");
        QTest::newRow("default")<<QString("default")<<false<<QString("window_close");
        QTest::newRow("retro")<<QString("retro")<<false<<QString("window_close");
    }
    void closeUsesPointerAtKeypress() {
        QFETCH(QString,skin);
        QFETCH(bool,overlap);
        QFETCH(QString,bindId);
        NestedInput input;QVERIFY2(input.open("es"),qPrintable(input.error));
        const auto cleanup=qScopeGuard([]{hypr({"reload"});});
        QProcess first,second;
        first.start(QCoreApplication::applicationDirPath()+"/test-typing-window",{});
        QVERIFY(first.waitForStarted());QTRY_VERIFY(!client(first.processId()).isEmpty());
        second.start(QCoreApplication::applicationDirPath()+"/test-typing-window",{});
        QVERIFY(second.waitForStarted());QTRY_VERIFY(!client(second.processId()).isEmpty());
        const auto firstPid=first.processId(),secondPid=second.processId();
        const auto stop=qScopeGuard([&]{for(auto *p:{&first,&second})if(p->state()!=QProcess::NotRunning){p->kill();p->waitForFinished();}});
        const auto a=client(firstPid).value("address").toString();
        const auto b=client(secondPid).value("address").toString();
        place(a,80,150);place(b,700,150);
        input.move(850,250,1280,800);input.click();QTRY_COMPARE(active(),b);
        // Generate the real user shortcut while B is under the pointer; then move to A.
        QProcess generator;
        generator.start("python3",{"-c",QStringLiteral(
            "import importlib.util,json; p=%1+'/config/hypr/'; s=importlib.util.spec_from_file_location('binds',p+'scripts/keybinds-manager.py'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); print(m.generate_lua([b for b in json.load(open(p+'keybinds.json')) if b['id']==%2]).split('-- BWMenu:')[0])").arg(quoted(BWM_REPO_DIR),quoted(bindId))});
        QVERIFY(generator.waitForFinished());QCOMPARE(generator.exitCode(),0);
        const auto source="package.loaded['modules.theme']=nil; package.preload['modules.theme']=function() return {name="+quoted(skin)+"} end;\n"+QString::fromUtf8(generator.readAllStandardOutput());
        QVERIFY2(hypr({"eval",source}).contains("ok"),qPrintable(source));
        if(overlap) {
            // Raise B over A without activating it: MRU must not select A behind B.
            place(b,200,150);input.move(120,250,1280,800);input.click();QTRY_COMPARE(active(),a);
            QVERIFY(hypr({"eval","hl.dispatch(hl.dsp.window.alter_zorder({window="+quoted("address:"+b)+",mode='top'}))"}).contains("ok"));
        }
        input.move(250,250,1280,800);QTest::qWait(80);QCOMPARE(active(),overlap?a:b);
        QVERIFY(input.shortcut(bindId=="breeze_close"?"F4":"x",false,"ALT"));
        const auto target=skin=="plasma" && !overlap && bindId=="window_close"?firstPid:secondPid;
        QTRY_VERIFY_WITH_TIMEOUT(client(target).isEmpty(),2000);
        QVERIFY(!client(target==firstPid?secondPid:firstPid).isEmpty());
    }
    // Kickoff's Session/Power menu (and every other QMenu of a popup: item context menus,
    // tray menus) is an xdg_popup with a grab. Hyprland ends the focus grab of the popup
    // with "cleared" when that grab starts; the launcher must stay open meanwhile.
    void childMenuKeepsLauncherOpen() {
        NestedInput input;QVERIFY2(input.open(),qPrintable(input.error));
        ViewCorona corona;
        corona.setKPackage(KPackage::PackageLoader::self()->loadPackage("Plasma/Shell",QStringLiteral(BWM_SHELL_SOURCE_DIR)));
        corona.loadLayout("bwm-child-menu-fixture");
        auto *c=corona.createContainment("org.kde.panel");QVERIFY(c);
        c->setLocation(Plasma::Types::BottomEdge);c->setFormFactor(Plasma::Types::Horizontal);
        auto *kickoff=c->createApplet("org.kde.plasma.kickoff");QVERIFY(kickoff);
        PanelViewHost panel(&corona);panel.setScreen(QGuiApplication::primaryScreen());corona.bind(c,&panel);
        QVERIFY2(panel.load(c),qPrintable(panel.error()));
        BwmSurface::configurePanel(&panel,Qt::BottomEdge);panel.show();QTRY_VERIFY(panel.isExposed());
        auto *item=PlasmaQuick::AppletQuickItem::itemForApplet(kickoff);QVERIFY(item);
        QTRY_VERIFY(item->width()>10 && item->height()>10);
        const auto open=[&]{
            const auto pos=panel.property("bwmPanelRect").toRect().topLeft()+item->mapToScene({item->width()/2,item->height()/2}).toPoint();
            input.move(pos.x(),pos.y(),1280,800);QTest::qWait(30);input.click();
            QTRY_VERIFY_WITH_TIMEOUT(popupReady(item),1500);
        };
        PlasmaQuick::AppletPopup *popup=nullptr;
        const QStringList labels{"Session","Power","More","Session and Power"};
        for(int round=0;round<4;++round) {
            open();
            for(auto *window:QGuiApplication::allWindows())
                if(auto *p=qobject_cast<PlasmaQuick::AppletPopup*>(window);p && p->appletInterface()==item)popup=p;
            QVERIFY(popup);
            QQuickItem *button=nullptr;
            QTRY_VERIFY_WITH_TIMEOUT((button=findText(popup->contentItem(),labels)),3000);
            const auto at=popup->property("bwmPopupRect").toRect().topLeft()+button->mapToScene({button->width()/2,button->height()/2}).toPoint();
            input.move(at.x(),at.y(),1280,800);QTest::qWait(60);input.click();
            QTRY_VERIFY_WITH_TIMEOUT(visibleMenu(),2000);
            QTest::qWait(400);
            QVERIFY2(popup->isVisible() && item->property("expanded").toBool(),
                     qPrintable(QString("round %1: opening the session menu closed the launcher").arg(round)));
            // Escape closes only the menu; the launcher regains its grab.
            input.key(1);
            QTRY_VERIFY_WITH_TIMEOUT(!visibleMenu(),2000);
            QTest::qWait(300);
            QVERIFY2(popup->isVisible(),qPrintable(QString("round %1: closing the menu closed the launcher").arg(round)));
            // The restored grab still treats a click outside as deactivation.
            input.move(640,300,1280,800);input.click();
            QTRY_VERIFY_WITH_TIMEOUT(!item->property("expanded").toBool(),2000);
        }
    }
    void nativeAppletsOpenOnFirstClick() {
        NestedInput input;QVERIFY2(input.open(),qPrintable(input.error));
        ViewCorona corona;
        corona.setKPackage(KPackage::PackageLoader::self()->loadPackage("Plasma/Shell",QStringLiteral(BWM_SHELL_SOURCE_DIR)));
        corona.loadLayout("bwm-first-click-fixture");
        auto *c=corona.createContainment("org.kde.panel");QVERIFY(c);
        c->setLocation(Plasma::Types::BottomEdge);c->setFormFactor(Plasma::Types::Horizontal);
        QList<Plasma::Applet*> applets;
        for(const auto &package:{"org.kde.plasma.kickoff","org.kde.plasma.digitalclock","org.kde.plasma.analogclock"}) {
            auto *applet=c->createApplet(package);QVERIFY(applet);applets.append(applet);
        }
        PanelViewHost panel(&corona);panel.setScreen(QGuiApplication::primaryScreen());corona.bind(c,&panel);
        QVERIFY2(panel.load(c),qPrintable(panel.error()));
        BwmSurface::configurePanel(&panel,Qt::BottomEdge);panel.show();QTRY_VERIFY(panel.isExposed());
        auto *other=c->corona()->createContainment("org.kde.panel");QVERIFY(other);
        other->setLocation(Plasma::Types::TopEdge);other->setFormFactor(Plasma::Types::Horizontal);
        auto *otherLauncher=other->createApplet("org.kde.plasma.kickoff");QVERIFY(otherLauncher);
        PanelViewHost otherPanel(&corona);otherPanel.setScreen(panel.screen());corona.bind(other,&otherPanel);
        QVERIFY2(otherPanel.load(other),qPrintable(otherPanel.error()));
        BwmSurface::configurePanel(&otherPanel,Qt::TopEdge);otherPanel.show();QTRY_VERIFY(otherPanel.isExposed());
        QProcess app;app.start(QCoreApplication::applicationDirPath()+"/test-typing-window",{});
        QVERIFY(app.waitForStarted());QTRY_VERIFY(!client(app.processId()).isEmpty());
        const auto stop=qScopeGuard([&]{app.kill();app.waitForFinished();});
        QList<PlasmaQuick::AppletQuickItem*> items;
        for(auto *applet:applets) {
            auto *item=PlasmaQuick::AppletQuickItem::itemForApplet(applet);QVERIFY(item);
            QTRY_VERIFY(item->width()>10 && item->height()>10);items.append(item);
        }
        for(int round=0;round<12;++round) {
            for(auto *item:items) {
                const auto pos=panel.property("bwmPanelRect").toRect().topLeft()+item->mapToScene({item->width()/2,item->height()/2}).toPoint();
                input.move(pos.x(),pos.y(),1280,800);
                QTest::qWait(round%2?900:30); // With/without the native button tooltip.
                QElapsedTimer latency;latency.start();input.click();
                QTRY_VERIFY_WITH_TIMEOUT(item->property("expanded").toBool(),1200);
                QTRY_VERIFY_WITH_TIMEOUT(popupReady(item),1200);
                const auto mappedAfter=latency.elapsed();
                QTest::qWait(200);
                QVERIFY2(item->property("expanded").toBool(),qPrintable(QString("round %1: popup closed after one click").arg(round)));
                qInfo()<<"first-click"<<round<<item->applet()->pluginMetaData().pluginId()<<mappedAfter;
                // Directly switch to the next applet; no extra click to dismiss the old one.
            }
            input.move(550,300,1280,800);input.click();
            for(auto *item:items)QTRY_VERIFY(!item->property("expanded").toBool());
        }
        auto *topItem=PlasmaQuick::AppletQuickItem::itemForApplet(otherLauncher);QVERIFY(topItem);
        QTRY_VERIFY(topItem->width()>10 && topItem->height()>10);
        for(int round=0;round<8;++round) {
            for(auto *item:{items.first(),topItem}) {
                auto *view=item->window();
                const auto pos=view->property("bwmPanelRect").toRect().topLeft()+item->mapToScene({item->width()/2,item->height()/2}).toPoint();
                input.move(pos.x(),pos.y(),1280,800);QTest::qWait(30);input.click();
                QTRY_VERIFY_WITH_TIMEOUT(item->property("expanded").toBool(),1200);
                QTRY_VERIFY_WITH_TIMEOUT(popupReady(item),1200);
                QTest::qWait(200);
                QVERIFY2(item->property("expanded").toBool(),"Switching panels closed the new launcher");
            }
        }
        // Native Escape/outside dismissal and application typing must keep working.
        input.key(1);QTRY_VERIFY(!topItem->property("expanded").toBool());
        // Edit mode has Plasma's own handles and consumes clicks to configure an
        // applet; launching through those handles would change native behaviour.
        const auto pos=otherPanel.property("bwmPanelRect").toRect().topLeft()+topItem->mapToScene({topItem->width()/2,topItem->height()/2}).toPoint();
        input.move(pos.x(),pos.y(),1280,800);QTest::qWait(30);input.click();
        QTRY_VERIFY_WITH_TIMEOUT(popupReady(topItem),1200);
        const auto rect=popupRect(topItem);QVERIFY(!rect.isEmpty());
        QPoint outside(-1,-1);
        for(const QPoint &candidate:{QPoint(1275,795),QPoint(1275,400),QPoint(5,5)})
            if(!rect.contains(candidate) && !panel.property("bwmPanelRect").toRect().contains(candidate) &&
               !otherPanel.property("bwmPanelRect").toRect().contains(candidate)){outside=candidate;break;}
        QVERIFY(outside.x()>=0);
        input.move(outside.x(),outside.y(),1280,800);input.click();
        QTRY_VERIFY(!topItem->property("expanded").toBool());
        const auto appInfo=client(app.processId());
        const auto at=appInfo.value("at").toArray(),size=appInfo.value("size").toArray();
        input.move(at[0].toInt()+size[0].toInt()/2,at[1].toInt()+size[1].toInt()/2,1280,800);input.click();
        QTRY_COMPARE(active(),client(app.processId()).value("address").toString());
        // activewindow may still describe the last toplevel while the seat is on
        // a layer. Wait for the application's real wl_keyboard activation too.
        QByteArray appOutput;
        const auto appActive=[&]{
            appOutput+=app.readAllStandardOutput();
            const int last=appOutput.lastIndexOf("ACTIVE ");
            return last>=0 && appOutput.mid(last+7).startsWith('1');
        };
        QTRY_VERIFY_WITH_TIMEOUT(appActive(),2000);
        input.key(30);
        QTRY_VERIFY_WITH_TIMEOUT(([&]{appOutput+=app.readAllStandardOutput();return appOutput.contains("TYPED 1");})(),2000);
    }
};
QTEST_MAIN(PlasmaInteractionsTest)
#include "test-plasma-interactions.moc"
