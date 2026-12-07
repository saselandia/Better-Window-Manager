// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#include "interactive_picker.h"

#include <LayerShellQt/Window>
#include <QApplication>
#include <QKeyEvent>
#include <QMouseEvent>
#include <QPainter>
#include <QScreen>
#include <QTimer>

namespace BwmScreenshot {

class InteractivePicker::OverlayWidget : public QWidget {
public:
    InteractivePicker *picker = nullptr;
    MonitorInfo monitor;

    OverlayWidget(InteractivePicker *owner, const MonitorInfo &mon, QScreen *screen)
        : QWidget(nullptr)
        , picker(owner)
        , monitor(mon)
    {
        setAttribute(Qt::WA_TranslucentBackground, true);
        setAttribute(Qt::WA_NoSystemBackground, true);
        setWindowFlags(Qt::FramelessWindowHint | Qt::WindowStaysOnTopHint);
        setMouseTracking(true);
        setCursor(Qt::CrossCursor);

        winId();
        if (QWindow *w = windowHandle()) {
            w->setScreen(screen);
            if (auto *ls = LayerShellQt::Window::get(w)) {
                ls->setLayer(LayerShellQt::Window::LayerOverlay);
                ls->setAnchors(LayerShellQt::Window::Anchors(
                    LayerShellQt::Window::AnchorTop |
                    LayerShellQt::Window::AnchorBottom |
                    LayerShellQt::Window::AnchorLeft |
                    LayerShellQt::Window::AnchorRight));
                ls->setExclusiveZone(-1);
                ls->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityExclusive);
                ls->setScope(QStringLiteral("bwm-screenshot-picker"));
            }
        }
        setGeometry(screen->geometry());
    }

protected:
    void paintEvent(QPaintEvent *) override
    {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing, true);
        p.fillRect(rect(), QColor(0, 0, 0, 28));

        if (!picker->m_highlightRect.isEmpty()) {
            const QRect localHighlight = picker->m_highlightRect.translated(-monitor.x, -monitor.y);
            const QRect clipped = localHighlight.intersected(rect());
            if (!clipped.isEmpty()) {
                QColor accent = palette().highlight().color();
                if (!accent.isValid())
                    accent = QColor(61, 174, 233);
                QColor fill = accent;
                fill.setAlpha(45);
                p.fillRect(clipped, fill);
                QPen pen(accent, 2.5);
                p.setPen(pen);
                p.drawRect(clipped.adjusted(1, 1, -1, -1));
            }
        }

        // Floating Breeze-style instruction pill at top center
        const QString text = picker->m_kind == Kind::Window
            ? QStringLiteral("Clic izquierdo o Enter para capturar la ventana · Esc o clic derecho para cancelar")
            : QStringLiteral("Clic izquierdo o Enter para capturar esta pantalla · Esc o clic derecho para cancelar");
        QFont f = font();
        f.setPointSize(10);
        p.setFont(f);
        const QFontMetrics fm(f);
        const QSize textSize = fm.size(Qt::TextSingleLine, text);
        const int padX = 16, padY = 10;
        const QRect pill((width() - textSize.width() - padX * 2) / 2, 24,
                         textSize.width() + padX * 2, textSize.height() + padY * 2);
        QColor bg = palette().window().color();
        bg.setAlpha(232);
        QColor border = palette().mid().color();
        border.setAlpha(180);
        p.setBrush(bg);
        p.setPen(QPen(border, 1.0));
        p.drawRoundedRect(pill, 8, 8);
        p.setPen(palette().windowText().color());
        p.drawText(pill, Qt::AlignCenter, text);
    }

    void mouseMoveEvent(QMouseEvent *ev) override
    {
        const QPointF gpos = ev->position() + QPointF(monitor.x, monitor.y);
        picker->onPointerMoved(gpos);
    }

    void mousePressEvent(QMouseEvent *ev) override
    {
        if (ev->button() == Qt::LeftButton) {
            const QPointF gpos = ev->position() + QPointF(monitor.x, monitor.y);
            picker->onConfirmed(gpos);
        } else if (ev->button() == Qt::RightButton) {
            picker->cancel();
        }
    }

    void keyPressEvent(QKeyEvent *ev) override
    {
        if (ev->key() == Qt::Key_Escape) {
            picker->cancel();
        } else if (ev->key() == Qt::Key_Return || ev->key() == Qt::Key_Enter) {
            const QPointF gpos = mapFromGlobal(QCursor::pos()) + QPointF(monitor.x, monitor.y);
            picker->onConfirmed(gpos);
        }
    }
};

InteractivePicker::InteractivePicker(Kind kind,
                                     QList<MonitorInfo> monitors,
                                     QList<WindowInfo> windows,
                                     Callback cb,
                                     QObject *parent)
    : QObject(parent)
    , m_kind(kind)
    , m_monitors(std::move(monitors))
    , m_windows(std::move(windows))
    , m_callback(std::move(cb))
{
}

InteractivePicker::~InteractivePicker()
{
    for (auto &w : m_overlays) {
        if (w) {
            w->hide();
            w->deleteLater();
        }
    }
    m_overlays.clear();
}

void InteractivePicker::start()
{
    const auto screens = QGuiApplication::screens();
    for (const auto &mon : m_monitors) {
        if (mon.disabled)
            continue;
        QScreen *matched = nullptr;
        for (QScreen *s : screens) {
            if (s->name() == mon.name) {
                matched = s;
                break;
            }
        }
        if (!matched)
            continue;
        auto *ov = new OverlayWidget(this, mon, matched);
        m_overlays.append(ov);
        ov->show();
    }
    if (m_overlays.isEmpty())
        cancel();
}

void InteractivePicker::onPointerMoved(const QPointF &globalPos)
{
    QRect newRect;
    if (m_kind == Kind::Window) {
        if (const WindowInfo *w = findTopWindowAtPoint(m_windows, m_monitors, globalPos))
            newRect = w->decoratedRect();
    } else {
        if (const MonitorInfo *m = findMonitorAtPoint(m_monitors, globalPos))
            newRect = m->logicalRect();
    }
    if (newRect != m_highlightRect) {
        m_highlightRect = newRect;
        for (auto &ov : m_overlays) {
            if (ov)
                ov->update();
        }
    }
}

void InteractivePicker::onConfirmed(const QPointF &globalPos)
{
    Result res;
    if (m_kind == Kind::Window) {
        if (const WindowInfo *w = findTopWindowAtPoint(m_windows, m_monitors, globalPos)) {
            res.cancelled = false;
            res.window = *w;
        }
    } else {
        if (const MonitorInfo *m = findMonitorAtPoint(m_monitors, globalPos)) {
            res.cancelled = false;
            res.screenName = m->name;
        }
    }
    finish(res);
}

void InteractivePicker::cancel()
{
    Result res;
    res.cancelled = true;
    finish(res);
}

void InteractivePicker::finish(const Result &result)
{
    if (m_done)
        return;
    m_done = true;
    for (auto &ov : m_overlays) {
        if (ov) {
            ov->hide();
            ov->deleteLater();
        }
    }
    m_overlays.clear();

    // Wait briefly so Hyprland presents a frame without the overlay before capturing.
    auto cb = std::move(m_callback);
    const int delayMs = result.cancelled ? 0 : 60;
    QTimer::singleShot(delayMs, this, [this, result, cb = std::move(cb)]() {
        if (cb)
            cb(result);
        deleteLater();
    });
}

} // namespace BwmScreenshot
