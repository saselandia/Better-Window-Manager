// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include "capture_math.h"
#include <QList>
#include <QObject>
#include <QPointer>
#include <QWidget>
#include <functional>
#include <optional>

namespace BwmScreenshot {

class InteractivePicker : public QObject {
    Q_OBJECT
public:
    enum class Kind {
        Window = 0,
        Screen = 1,
    };

    struct Result {
        bool cancelled = true;
        QString screenName;
        std::optional<WindowInfo> window;
    };

    using Callback = std::function<void(const Result &)>;

    InteractivePicker(Kind kind,
                      QList<MonitorInfo> monitors,
                      QList<WindowInfo> windows,
                      Callback cb,
                      QObject *parent = nullptr);
    ~InteractivePicker() override;

    void start();
    void cancel();

private:
    class OverlayWidget;
    friend class OverlayWidget;

    void onPointerMoved(const QPointF &globalPos);
    void onConfirmed(const QPointF &globalPos);
    void finish(const Result &result);

    Kind m_kind;
    QList<MonitorInfo> m_monitors;
    QList<WindowInfo> m_windows;
    Callback m_callback;
    QList<QPointer<OverlayWidget>> m_overlays;
    QRect m_highlightRect;
    QString m_highlightLabel;
    bool m_done = false;
};

} // namespace BwmScreenshot
