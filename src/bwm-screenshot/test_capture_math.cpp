// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#include "capture_math.h"
#include <QtTest>

using namespace BwmScreenshot;

class TestCaptureMath : public QObject {
    Q_OBJECT

private Q_SLOTS:
    void workspaceMultiMonitorMixedScale()
    {
        // Mirrors real BWM dual-monitor setup: 1440p@1.0 left (y=288) + 4K@1.25 right (y=0)
        MonitorInfo msi;
        msi.id = 1; msi.name = "DP-2"; msi.x = 0; msi.y = 288;
        msi.physicalWidth = 2560; msi.physicalHeight = 1440; msi.scale = 1.0;

        MonitorInfo lg;
        lg.id = 0; lg.name = "DP-1"; lg.x = 2560; lg.y = 0;
        lg.physicalWidth = 3840; lg.physicalHeight = 2160; lg.scale = 1.25;

        const QList<MonitorInfo> mons{msi, lg};
        QCOMPARE(workspaceLogicalBounds(mons), QRect(0, 0, 5632, 1728));
        QCOMPARE(maxMonitorScale(mons), 1.25);

        QImage imgMsi(2560, 1440, QImage::Format_ARGB32_Premultiplied);
        imgMsi.fill(QColor(200, 20, 20, 255));
        QImage imgLg(3840, 2160, QImage::Format_ARGB32_Premultiplied);
        imgLg.fill(QColor(20, 20, 200, 255));

        QHash<QString, QImage> map;
        map.insert("DP-2", imgMsi);
        map.insert("DP-1", imgLg);

        // Native resolution: canvas scaled by max scale 1.25 -> 7040x2160, dpr=1.25
        const QImage nativeWs = composeWorkspace(mons, map, true);
        QCOMPARE(nativeWs.size(), QSize(7040, 2160));
        QCOMPARE(nativeWs.devicePixelRatio(), 1.25);
        // Top-left dead area above MSI (0..360 in physical px) is transparent
        QCOMPARE(qAlpha(nativeWs.pixel(100, 100)), 0);
        // Inside MSI (x=100, y=500) is red
        QCOMPARE(QColor::fromRgba(nativeWs.pixel(100, 500)), QColor(200, 20, 20, 255));
        // Inside LG (x=4000, y=100) is blue
        QCOMPARE(QColor::fromRgba(nativeWs.pixel(4000, 100)), QColor(20, 20, 200, 255));

        // Logical resolution: canvas 5632x1728, dpr=1.0
        const QImage logicalWs = composeWorkspace(mons, map, false);
        QCOMPARE(logicalWs.size(), QSize(5632, 1728));
        QCOMPARE(logicalWs.devicePixelRatio(), 1.0);
        QCOMPARE(qAlpha(logicalWs.pixel(100, 100)), 0);
        QCOMPARE(QColor::fromRgba(logicalWs.pixel(100, 400)), QColor(200, 20, 20, 255));
        QCOMPARE(QColor::fromRgba(logicalWs.pixel(3000, 100)), QColor(20, 20, 200, 255));
    }

    void areaCrossingTwoMonitors()
    {
        MonitorInfo left;
        left.id = 0; left.name = "DP-2"; left.x = 0; left.y = 0;
        left.physicalWidth = 1000; left.physicalHeight = 800; left.scale = 1.0;

        MonitorInfo right;
        right.id = 1; right.name = "DP-1"; right.x = 1000; right.y = 0;
        right.physicalWidth = 1500; right.physicalHeight = 1200; right.scale = 1.5;

        QImage imgL(1000, 800, QImage::Format_ARGB32_Premultiplied);
        imgL.fill(QColor(0, 200, 0, 255));
        QImage imgR(1500, 1200, QImage::Format_ARGB32_Premultiplied);
        imgR.fill(QColor(200, 200, 0, 255));

        QHash<QString, QImage> map{{"DP-2", imgL}, {"DP-1", imgR}};
        const QImage crop = composeArea(QRect(900, 100, 200, 100), {left, right}, map, true);
        QCOMPARE(crop.devicePixelRatio(), 1.5);
        QCOMPARE(crop.size(), QSize(300, 150));
        // Left half of crop (0..149) is green, right half (150..299) is yellow
        QCOMPARE(QColor::fromRgba(crop.pixel(50, 75)), QColor(0, 200, 0, 255));
        QCOMPARE(QColor::fromRgba(crop.pixel(250, 75)), QColor(200, 200, 0, 255));
    }

    void windowDecorationsAndClientShadow()
    {
        WindowInfo ssd;
        ssd.x = 100; ssd.y = 200; ssd.width = 800; ssd.height = 600;
        ssd.hasServerBar = true; ssd.borderTop = 28;
        QCOMPARE(computeWindowCaptureRect(ssd, false, false), QRect(100, 200, 800, 600));
        QCOMPARE(computeWindowCaptureRect(ssd, true, false), QRect(100, 172, 800, 628));
        const QRect withShadow = computeWindowCaptureRect(ssd, true, true);
        QVERIFY(withShadow.width() > 800);
        QVERIFY(withShadow.height() > 628);

        WindowInfo csd;
        csd.x = 100; csd.y = 60; csd.width = 760; csd.height = 500;
        csd.hasClientShadow = true;
        csd.clientSurfaceW = 850; csd.clientSurfaceH = 590;
        csd.clientGeomX = 45; csd.clientGeomY = 45;
        csd.clientGeomW = 760; csd.clientGeomH = 500;

        QImage fullBuf(850, 590, QImage::Format_ARGB32_Premultiplied);
        fullBuf.fill(Qt::transparent);
        const QImage kept = cropClientShadowIfNeeded(csd, fullBuf, true);
        QCOMPARE(kept.size(), QSize(850, 590));
        const QImage cropped = cropClientShadowIfNeeded(csd, fullBuf, false);
        QCOMPARE(cropped.size(), QSize(760, 500));
    }

    void topWindowHitTesting()
    {
        MonitorInfo m;
        m.id = 0; m.name = "DP-1"; m.x = 0; m.y = 0;
        m.physicalWidth = 1920; m.physicalHeight = 1080; m.scale = 1.0; m.activeWorkspaceId = 1;

        WindowInfo back;
        back.address = "0x1"; back.mapped = true; back.workspaceId = 1;
        back.x = 100; back.y = 100; back.width = 500; back.height = 400;
        back.floating = true; back.focusHistoryId = 2;

        WindowInfo front;
        front.address = "0x2"; front.mapped = true; front.workspaceId = 1;
        front.x = 200; front.y = 150; front.width = 300; front.height = 300;
        front.floating = true; front.focusHistoryId = 0;

        const QList<WindowInfo> wins{back, front};
        const WindowInfo *hit = findTopWindowAtPoint(wins, {m}, QPointF(250, 200));
        QVERIFY(hit != nullptr);
        QCOMPARE(hit->address, QStringLiteral("0x2"));
        const WindowInfo *hitBack = findTopWindowAtPoint(wins, {m}, QPointF(120, 120));
        QVERIFY(hitBack != nullptr);
        QCOMPARE(hitBack->address, QStringLiteral("0x1"));
    }
};

QTEST_MAIN(TestCaptureMath)
#include "test_capture_math.moc"
