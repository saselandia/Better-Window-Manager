// SPDX-License-Identifier: GPL-2.0-or-later
// Synchronizes Qt's QUnifiedTimer animation tick interval to the highest active
// monitor refresh rate, and recalibrates automatically when monitors are added,
// removed, or change refresh rate. On Wayland with mixed-refresh monitors
// (e.g. 60 Hz primary, 240 Hz secondary) and Qt's basic render loop,
// QUnifiedTimer otherwise stays fixed at 16 ms (~60 Hz) on every screen.
// The unified timer only runs while animations are active (zero idle wakeups),
// and lower-Hz outputs remain throttled by Wayland wl_surface.frame callbacks.
#include <QCoreApplication>
#include <QGenericPlugin>
#include <QGuiApplication>
#include <QScreen>
#include <QTimer>
#include <QtCore/private/qabstractanimation_p.h>
#include <algorithm>
#include <cmath>

namespace {
int computeTimingIntervalMs(double maxHz) {
    if (!std::isfinite(maxHz) || maxHz <= 0.0) {
        return 16;
    }
    const double clampedHz = std::clamp(maxHz, 30.0, 1000.0);
    return std::clamp(int(std::floor(1000.0 / clampedHz)), 1, 33);
}
} // namespace

class RefreshSync final : public QObject {
    Q_OBJECT
public:
    RefreshSync() {
        if (qEnvironmentVariableIntValue("BWM_DISABLE_REFRESH_SYNC") == 1) {
            return;
        }
        // Generic plugins are instantiated while QGuiApplication constructs;
        // defer until screens are registered on the platform integration.
        QTimer::singleShot(0, this, &RefreshSync::initialize);
    }

private:
    void initialize() {
        auto *app = qobject_cast<QGuiApplication *>(qApp);
        if (!app) {
            return;
        }
        connect(app, &QGuiApplication::screenAdded, this, [this](QScreen *screen) {
            watchScreen(screen);
            apply();
        });
        connect(app, &QGuiApplication::screenRemoved, this, [this](QScreen *removed) {
            // screenRemoved may fire while `removed` is still listed in screens();
            // exclude it so unplugging a high-Hz output recalibrates immediately.
            apply(removed);
        });
        for (QScreen *screen : app->screens()) {
            watchScreen(screen);
        }
        apply();
    }

    void watchScreen(QScreen *screen) {
        if (!screen) {
            return;
        }
        connect(screen, &QScreen::refreshRateChanged, this, &RefreshSync::onRefreshRateChanged, Qt::UniqueConnection);
    }

    void onRefreshRateChanged(qreal) {
        apply();
    }

    void apply(const QScreen *excluding = nullptr) {
        double maxHz = 0.0;
        for (const QScreen *screen : QGuiApplication::screens()) {
            if (!screen || screen == excluding) {
                continue;
            }
            const double hz = screen->refreshRate();
            if (std::isfinite(hz) && hz > maxHz) {
                maxHz = hz;
            }
        }
        if (maxHz <= 0.0) {
            maxHz = 60.0;
        }
        const int interval = computeTimingIntervalMs(maxHz);
        if (interval == m_lastInterval) {
            return;
        }
        m_lastInterval = interval;
        if (auto *timer = QUnifiedTimer::instance(true)) {
            timer->setTimingInterval(interval);
        }
        if (qApp) {
            qApp->setProperty("bwmRefreshSyncInterval", interval);
            qApp->setProperty("bwmRefreshSyncMaxHz", maxHz);
        }
    }

    int m_lastInterval = -1;
};

class BwmRefreshSyncPlugin final : public QGenericPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID "org.qt-project.Qt.QGenericPluginFactoryInterface" FILE "refreshsync.json")
public:
    QObject *create(const QString &key, const QString &) override {
        return key.compare(QStringLiteral("bwmrefreshsync"), Qt::CaseInsensitive) == 0
            ? new RefreshSync
            : nullptr;
    }
};

#include "refreshsync.moc"
