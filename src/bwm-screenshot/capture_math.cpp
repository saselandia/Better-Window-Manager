// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#include "capture_math.h"

#include <QPainter>
#include <QTransform>
#include <algorithm>
#include <cmath>

namespace BwmScreenshot {

namespace {
constexpr quint32 kWlShmArgb8888 = 0;
constexpr quint32 kWlShmXrgb8888 = 1;
constexpr quint32 kDrmArgb8888 = 0x34325241; // AR24
constexpr quint32 kDrmXrgb8888 = 0x34325258; // XR24
constexpr quint32 kDrmAbgr8888 = 0x34324241; // AB24
constexpr quint32 kDrmXbgr8888 = 0x34324258; // XB24
constexpr quint32 kDrmArgb2101010 = 0x30335241; // AR30
constexpr quint32 kDrmXrgb2101010 = 0x30335258; // XR30
constexpr quint32 kDrmAbgr2101010 = 0x30334241; // AB30
constexpr quint32 kDrmXbgr2101010 = 0x30334258; // XB30
}

QImage::Format pixelFormatFromShmOrDrm(quint32 format)
{
    switch (format) {
    case kWlShmArgb8888:
    case kDrmArgb8888:
        return QImage::Format_ARGB32_Premultiplied;
    case kWlShmXrgb8888:
    case kDrmXrgb8888:
        return QImage::Format_RGB32;
    case kDrmAbgr8888:
        return QImage::Format_RGBA8888_Premultiplied;
    case kDrmXbgr8888:
        return QImage::Format_RGBX8888;
    case kDrmArgb2101010:
        return QImage::Format_A2RGB30_Premultiplied;
    case kDrmXrgb2101010:
        return QImage::Format_RGB30;
    case kDrmAbgr2101010:
        return QImage::Format_A2BGR30_Premultiplied;
    case kDrmXbgr2101010:
        return QImage::Format_BGR30;
    default:
        return QImage::Format_Invalid;
    }
}

QImage applyWaylandTransform(const QImage &image, quint32 wlTransform)
{
    if (image.isNull())
        return {};
    QImage out = image;
    switch (wlTransform) {
    case 0: // WL_OUTPUT_TRANSFORM_NORMAL
        break;
    case 1: // WL_OUTPUT_TRANSFORM_90 (counter-clockwise 90 -> undo with +90 clockwise)
        out = image.transformed(QTransform().rotate(90));
        break;
    case 2: // WL_OUTPUT_TRANSFORM_180
        out = image.transformed(QTransform().rotate(180));
        break;
    case 3: // WL_OUTPUT_TRANSFORM_270
        out = image.transformed(QTransform().rotate(270));
        break;
    case 4: // FLIPPED
        out = image.flipped(Qt::Horizontal);
        break;
    case 5: // FLIPPED_90
        out = image.flipped(Qt::Horizontal).transformed(QTransform().rotate(90));
        break;
    case 6: // FLIPPED_180
        out = image.flipped(Qt::Horizontal).transformed(QTransform().rotate(180));
        break;
    case 7: // FLIPPED_270
        out = image.flipped(Qt::Horizontal).transformed(QTransform().rotate(270));
        break;
    default:
        return {};
    }
    if (out.format() != QImage::Format_ARGB32_Premultiplied)
        out = out.convertToFormat(QImage::Format_ARGB32_Premultiplied);
    return out;
}

QRect workspaceLogicalBounds(const QList<MonitorInfo> &monitors)
{
    QRect bounds;
    for (const auto &m : monitors) {
        if (m.disabled || m.physicalWidth <= 0 || m.physicalHeight <= 0)
            continue;
        bounds = bounds.isEmpty() ? m.logicalRect() : bounds.united(m.logicalRect());
    }
    return bounds;
}

double maxMonitorScale(const QList<MonitorInfo> &monitors)
{
    double scale = 1.0;
    for (const auto &m : monitors) {
        if (!m.disabled && m.scale > scale)
            scale = m.scale;
    }
    return scale;
}

QImage scaleSingleMonitor(const MonitorInfo &monitor, const QImage &rawImage, bool nativeResolution)
{
    if (rawImage.isNull())
        return {};
    QImage src = rawImage.format() == QImage::Format_ARGB32_Premultiplied
        ? rawImage
        : rawImage.convertToFormat(QImage::Format_ARGB32_Premultiplied);
    const double dpr = (nativeResolution && monitor.scale > 0.0) ? monitor.scale : 1.0;
    if (nativeResolution) {
        src.setDevicePixelRatio(dpr);
        return src;
    }
    const QSize logicalSize(qMax(1, qRound(monitor.logicalWidth())),
                            qMax(1, qRound(monitor.logicalHeight())));
    if (src.size() != logicalSize) {
        src = src.scaled(logicalSize, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
        if (src.format() != QImage::Format_ARGB32_Premultiplied)
            src = src.convertToFormat(QImage::Format_ARGB32_Premultiplied);
    }
    src.setDevicePixelRatio(1.0);
    return src;
}

QImage composeWorkspace(const QList<MonitorInfo> &monitors,
                        const QHash<QString, QImage> &rawByName,
                        bool nativeResolution)
{
    const QRect bounds = workspaceLogicalBounds(monitors);
    if (bounds.isEmpty())
        return {};
    return composeArea(bounds, monitors, rawByName, nativeResolution);
}

QImage composeArea(const QRect &logicalArea,
                   const QList<MonitorInfo> &monitors,
                   const QHash<QString, QImage> &rawByName,
                   bool nativeResolution)
{
    if (logicalArea.width() <= 0 || logicalArea.height() <= 0)
        return {};

    double targetScale = 1.0;
    if (nativeResolution) {
        for (const auto &m : monitors) {
            if (m.disabled)
                continue;
            if (m.logicalRect().intersects(logicalArea) && m.scale > targetScale)
                targetScale = m.scale;
        }
    }

    const int canvasW = qMax(1, qRound(logicalArea.width() * targetScale));
    const int canvasH = qMax(1, qRound(logicalArea.height() * targetScale));
    QImage canvas(canvasW, canvasH, QImage::Format_ARGB32_Premultiplied);
    canvas.fill(Qt::transparent);

    QPainter painter(&canvas);
    painter.setRenderHint(QPainter::SmoothPixmapTransform, true);

    for (const auto &m : monitors) {
        if (m.disabled)
            continue;
        const QRectF mRect = m.logicalRectF();
        if (!mRect.intersects(QRectF(logicalArea)))
            continue;
        const auto it = rawByName.constFind(m.name);
        if (it == rawByName.constEnd() || it->isNull())
            continue;

        QImage src = it->format() == QImage::Format_ARGB32_Premultiplied
            ? *it
            : it->convertToFormat(QImage::Format_ARGB32_Premultiplied);
        src.setDevicePixelRatio(1.0);

        const QRectF destRect(
            (mRect.x() - logicalArea.x()) * targetScale,
            (mRect.y() - logicalArea.y()) * targetScale,
            mRect.width() * targetScale,
            mRect.height() * targetScale);
        painter.drawImage(destRect, src, QRectF(0, 0, src.width(), src.height()));
    }
    painter.end();

    canvas.setDevicePixelRatio(targetScale);
    return canvas;
}

QRect computeWindowCaptureRect(const WindowInfo &window,
                               bool includeDecoration,
                               bool includeShadow)
{
    QRect r = includeDecoration ? window.decoratedRect() : window.contentRect();
    if (includeShadow) {
        if (window.hasClientShadow && window.clientSurfaceW > 0 && window.clientSurfaceH > 0) {
            r = QRect(window.x - window.clientGeomX,
                      window.y - window.clientGeomY,
                      window.clientSurfaceW,
                      window.clientSurfaceH);
        } else if (includeDecoration && window.hasServerBar && !window.fullscreen) {
            // Breeze KDecoration shadow visual padding around SSD frames.
            constexpr int kShadowPadX = 18;
            constexpr int kShadowPadTop = 12;
            constexpr int kShadowPadBottom = 26;
            r.adjust(-kShadowPadX, -kShadowPadTop, kShadowPadX, kShadowPadBottom);
        }
    }
    return r;
}

QImage cropClientShadowIfNeeded(const WindowInfo &window,
                                const QImage &toplevelImage,
                                bool includeShadow)
{
    if (toplevelImage.isNull() || includeShadow || !window.hasClientShadow)
        return toplevelImage;
    if (window.clientSurfaceW <= 0 || window.clientSurfaceH <= 0 ||
        window.clientGeomW <= 0 || window.clientGeomH <= 0)
        return toplevelImage;

    const double sx = double(toplevelImage.width()) / double(window.clientSurfaceW);
    const double sy = double(toplevelImage.height()) / double(window.clientSurfaceH);
    const QRect crop(
        qBound(0, qRound(window.clientGeomX * sx), toplevelImage.width() - 1),
        qBound(0, qRound(window.clientGeomY * sy), toplevelImage.height() - 1),
        qMax(1, qRound(window.clientGeomW * sx)),
        qMax(1, qRound(window.clientGeomH * sy)));
    const QRect bounded = crop.intersected(toplevelImage.rect());
    if (bounded.isEmpty())
        return toplevelImage;
    QImage out = toplevelImage.copy(bounded);
    out.setDevicePixelRatio(toplevelImage.devicePixelRatio());
    return out;
}

const MonitorInfo *findMonitorAtPoint(const QList<MonitorInfo> &monitors, const QPointF &pos)
{
    for (const auto &m : monitors) {
        if (m.disabled)
            continue;
        if (m.logicalRectF().contains(pos))
            return &m;
    }
    for (const auto &m : monitors) {
        if (!m.disabled && m.focused)
            return &m;
    }
    for (const auto &m : monitors) {
        if (!m.disabled)
            return &m;
    }
    return nullptr;
}

const WindowInfo *findTopWindowAtPoint(const QList<WindowInfo> &windows,
                                       const QList<MonitorInfo> &monitors,
                                       const QPointF &pos)
{
    const MonitorInfo *mon = findMonitorAtPoint(monitors, pos);
    const int activeWs = mon ? mon->activeWorkspaceId : -1;
    const WindowInfo *best = nullptr;
    for (const auto &w : windows) {
        if (!w.mapped || w.hidden || w.width <= 0 || w.height <= 0)
            continue;
        if (activeWs >= 0 && w.workspaceId != activeWs)
            continue;
        if (w.tags.contains(QStringLiteral("bwm-no-capture")))
            continue;
        const QRect hitRect = w.decoratedRect();
        if (!hitRect.contains(pos.toPoint()))
            continue;
        if (!best) {
            best = &w;
            continue;
        }
        // Fullscreen > floating > tiled, then most recently focused (lower focusHistoryId).
        auto rank = [](const WindowInfo &x) -> int {
            if (x.fullscreen) return 3;
            if (x.floating) return 2;
            return 1;
        };
        const int rW = rank(w), rB = rank(*best);
        if (rW > rB || (rW == rB && w.focusHistoryId < best->focusHistoryId))
            best = &w;
    }
    return best;
}

} // namespace BwmScreenshot
