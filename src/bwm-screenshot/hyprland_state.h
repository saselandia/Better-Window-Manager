// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include "capture_math.h"
#include <QList>
#include <QPointF>
#include <QString>
#include <QStringList>
#include <optional>

namespace BwmScreenshot {

class HyprlandState {
public:
    static QString hyprctlBinary();

    QList<MonitorInfo> queryMonitors() const;
    QList<WindowInfo> queryWindows() const;
    std::optional<WindowInfo> queryActiveWindow() const;
    std::optional<QPointF> queryCursorPos() const;

    // Temporarily tag visible windows owned by pid with bwm-no-capture (no_screen_share)
    // and return the addresses that were newly tagged so they can be restored afterward.
    QStringList hideCallerWindows(qint64 pid) const;
    void restoreCallerWindows(const QStringList &addresses) const;

private:
    bool runHyprctl(const QStringList &args, QByteArray *out, int timeoutMs = 2000) const;
    void enrichWithBreezebars(QList<WindowInfo> &windows) const;
};

} // namespace BwmScreenshot
