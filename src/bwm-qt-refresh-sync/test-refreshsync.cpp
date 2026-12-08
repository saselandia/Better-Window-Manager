// SPDX-License-Identifier: GPL-2.0-or-later
#include <QGuiApplication>
#include <QScreen>
#include <QTest>
#include <QTimer>
#include <QtCore/private/qabstractanimation_p.h>
#include <qpa/qwindowsysteminterface.h>

class RefreshSyncTest final : public QObject {
    Q_OBJECT
private Q_SLOTS:
    void recalibratesOnRefreshRateChanges() {
        QScreen *screen = QGuiApplication::primaryScreen();
        QVERIFY(screen != nullptr);
        QTRY_VERIFY(qApp->property("bwmRefreshSyncInterval").isValid());

        // 60 Hz -> 16 ms
        QWindowSystemInterface::handleScreenRefreshRateChange(screen, 60.0);
        QCoreApplication::processEvents();
        QCOMPARE(qApp->property("bwmRefreshSyncInterval").toInt(), 16);
        QCOMPARE(qRound(qApp->property("bwmRefreshSyncMaxHz").toDouble()), 60);

        // 144 Hz -> 6 ms
        QWindowSystemInterface::handleScreenRefreshRateChange(screen, 144.0);
        QCoreApplication::processEvents();
        QCOMPARE(qApp->property("bwmRefreshSyncInterval").toInt(), 6);
        QCOMPARE(qRound(qApp->property("bwmRefreshSyncMaxHz").toDouble()), 144);

        // 240 Hz -> 4 ms
        QWindowSystemInterface::handleScreenRefreshRateChange(screen, 239.97);
        QCoreApplication::processEvents();
        QCOMPARE(qApp->property("bwmRefreshSyncInterval").toInt(), 4);
        QCOMPARE(qRound(qApp->property("bwmRefreshSyncMaxHz").toDouble()), 240);

        // 360 Hz -> 2 ms
        QWindowSystemInterface::handleScreenRefreshRateChange(screen, 360.0);
        QCoreApplication::processEvents();
        QCOMPARE(qApp->property("bwmRefreshSyncInterval").toInt(), 2);
        QCOMPARE(qRound(qApp->property("bwmRefreshSyncMaxHz").toDouble()), 360);

        // 48 Hz -> 20 ms
        QWindowSystemInterface::handleScreenRefreshRateChange(screen, 48.0);
        QCoreApplication::processEvents();
        QCOMPARE(qApp->property("bwmRefreshSyncInterval").toInt(), 20);
        QCOMPARE(qRound(qApp->property("bwmRefreshSyncMaxHz").toDouble()), 48);

        // Back to 60 Hz -> 16 ms
        QWindowSystemInterface::handleScreenRefreshRateChange(screen, 60.0);
        QCoreApplication::processEvents();
        QCOMPARE(qApp->property("bwmRefreshSyncInterval").toInt(), 16);
        QCOMPARE(qRound(qApp->property("bwmRefreshSyncMaxHz").toDouble()), 60);
    }
};

QTEST_MAIN(RefreshSyncTest)
#include "test-refreshsync.moc"
