// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <QHash>
#include <QImage>
#include <QList>
#include <QPointF>
#include <QRect>
#include <QRectF>
#include <QString>
#include <QtGlobal>

namespace BwmScreenshot {

struct MonitorInfo {
    int id = -1;
    QString name;
    QString description;
    int x = 0;
    int y = 0;
    int physicalWidth = 0;
    int physicalHeight = 0;
    double scale = 1.0;
    int transform = 0;
    int activeWorkspaceId = -1;
    bool focused = false;
    bool disabled = false;

    bool rotated90() const {
        return transform == 1 || transform == 3 || transform == 5 || transform == 7;
    }
    double logicalWidth() const {
        const double w = rotated90() ? physicalHeight : physicalWidth;
        return scale > 0.0 ? w / scale : w;
    }
    double logicalHeight() const {
        const double h = rotated90() ? physicalWidth : physicalHeight;
        return scale > 0.0 ? h / scale : h;
    }
    QRectF logicalRectF() const {
        return QRectF(x, y, logicalWidth(), logicalHeight());
    }
    QRect logicalRect() const {
        return QRect(x, y, qRound(logicalWidth()), qRound(logicalHeight()));
    }
};

struct WindowInfo {
    QString address;
    quint64 addressNum = 0;
    QString stableId;
    qint64 pid = 0;
    int x = 0;
    int y = 0;
    int width = 0;
    int height = 0;
    int monitorId = -1;
    int workspaceId = -1;
    int focusHistoryId = 999999;
    bool floating = false;
    bool mapped = false;
    bool hidden = false;
    bool fullscreen = false;
    QString wmClass;
    QString title;
    QStringList tags;

    // Decoration metadata from breezebars-csd / breezebars-client-frame
    bool hasServerBar = false;
    int borderLeft = 0;
    int borderTop = 0;
    int borderRight = 0;
    int borderBottom = 0;

    bool hasClientShadow = false;
    int clientSurfaceW = 0;
    int clientSurfaceH = 0;
    int clientGeomX = 0;
    int clientGeomY = 0;
    int clientGeomW = 0;
    int clientGeomH = 0;

    QRect contentRect() const { return QRect(x, y, width, height); }
    QRect decoratedRect() const {
        return QRect(x - borderLeft, y - borderTop,
                     width + borderLeft + borderRight,
                     height + borderTop + borderBottom);
    }
};

QImage::Format pixelFormatFromShmOrDrm(quint32 format);
QImage applyWaylandTransform(const QImage &image, quint32 wlTransform);

QRect workspaceLogicalBounds(const QList<MonitorInfo> &monitors);
double maxMonitorScale(const QList<MonitorInfo> &monitors);

QImage scaleSingleMonitor(const MonitorInfo &monitor, const QImage &rawImage, bool nativeResolution);
QImage composeWorkspace(const QList<MonitorInfo> &monitors,
                        const QHash<QString, QImage> &rawByName,
                        bool nativeResolution);
QImage composeArea(const QRect &logicalArea,
                   const QList<MonitorInfo> &monitors,
                   const QHash<QString, QImage> &rawByName,
                   bool nativeResolution);

QRect computeWindowCaptureRect(const WindowInfo &window,
                               bool includeDecoration,
                               bool includeShadow);
QImage cropClientShadowIfNeeded(const WindowInfo &window,
                                const QImage &toplevelImage,
                                bool includeShadow);

const MonitorInfo *findMonitorAtPoint(const QList<MonitorInfo> &monitors, const QPointF &pos);
const WindowInfo *findTopWindowAtPoint(const QList<WindowInfo> &windows,
                                       const QList<MonitorInfo> &monitors,
                                       const QPointF &pos);

} // namespace BwmScreenshot
