// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#include "hyprland_state.h"

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QRegularExpression>

namespace BwmScreenshot {

namespace {

quint64 parseAddress(const QString &addr)
{
    bool ok = false;
    QString clean = addr.trimmed();
    if (clean.startsWith(QStringLiteral("0x"), Qt::CaseInsensitive))
        clean = clean.mid(2);
    const quint64 v = clean.toULongLong(&ok, 16);
    return ok ? v : 0;
}

WindowInfo parseWindowObject(const QJsonObject &obj)
{
    WindowInfo w;
    w.address = obj.value(QStringLiteral("address")).toString();
    w.addressNum = parseAddress(w.address);
    w.stableId = obj.value(QStringLiteral("stableId")).toString();
    w.pid = obj.value(QStringLiteral("pid")).toInteger();
    const auto at = obj.value(QStringLiteral("at")).toArray();
    if (at.size() >= 2) {
        w.x = at.at(0).toInt();
        w.y = at.at(1).toInt();
    }
    const auto sz = obj.value(QStringLiteral("size")).toArray();
    if (sz.size() >= 2) {
        w.width = sz.at(0).toInt();
        w.height = sz.at(1).toInt();
    }
    w.monitorId = obj.value(QStringLiteral("monitor")).toInt(-1);
    w.workspaceId = obj.value(QStringLiteral("workspace")).toObject().value(QStringLiteral("id")).toInt(-1);
    w.focusHistoryId = obj.value(QStringLiteral("focusHistoryID")).toInt(999999);
    w.floating = obj.value(QStringLiteral("floating")).toBool();
    w.mapped = obj.value(QStringLiteral("mapped")).toBool();
    w.hidden = obj.value(QStringLiteral("hidden")).toBool();
    w.fullscreen = obj.value(QStringLiteral("fullscreen")).toInt(0) != 0;
    w.wmClass = obj.value(QStringLiteral("class")).toString();
    w.title = obj.value(QStringLiteral("title")).toString();
    const auto tags = obj.value(QStringLiteral("tags")).toArray();
    for (const auto &t : tags) {
        QString s = t.toString();
        while (s.endsWith(u'*'))
            s.chop(1);
        if (!s.isEmpty())
            w.tags.append(s);
    }
    return w;
}

} // namespace

QString HyprlandState::hyprctlBinary()
{
    const QString custom = qEnvironmentVariable("BWM_SCREENSHOT_HYPRCTL");
    return custom.isEmpty() ? QStringLiteral("hyprctl") : custom;
}

bool HyprlandState::runHyprctl(const QStringList &args, QByteArray *out, int timeoutMs) const
{
    QProcess proc;
    proc.start(hyprctlBinary(), args);
    if (!proc.waitForStarted(timeoutMs))
        return false;
    if (!proc.waitForFinished(timeoutMs)) {
        proc.kill();
        proc.waitForFinished(500);
        return false;
    }
    if (out)
        *out = proc.readAllStandardOutput();
    return proc.exitStatus() == QProcess::NormalExit && proc.exitCode() == 0;
}

QList<MonitorInfo> HyprlandState::queryMonitors() const
{
    QByteArray raw;
    if (!runHyprctl({QStringLiteral("-j"), QStringLiteral("monitors")}, &raw))
        return {};
    const auto doc = QJsonDocument::fromJson(raw);
    if (!doc.isArray())
        return {};
    QList<MonitorInfo> out;
    for (const auto &item : doc.array()) {
        const auto obj = item.toObject();
        MonitorInfo m;
        m.id = obj.value(QStringLiteral("id")).toInt(-1);
        m.name = obj.value(QStringLiteral("name")).toString();
        m.description = obj.value(QStringLiteral("description")).toString();
        m.x = obj.value(QStringLiteral("x")).toInt();
        m.y = obj.value(QStringLiteral("y")).toInt();
        m.physicalWidth = obj.value(QStringLiteral("width")).toInt();
        m.physicalHeight = obj.value(QStringLiteral("height")).toInt();
        m.scale = obj.value(QStringLiteral("scale")).toDouble(1.0);
        if (m.scale <= 0.0)
            m.scale = 1.0;
        m.transform = obj.value(QStringLiteral("transform")).toInt(0);
        m.activeWorkspaceId = obj.value(QStringLiteral("activeWorkspace")).toObject().value(QStringLiteral("id")).toInt(-1);
        m.focused = obj.value(QStringLiteral("focused")).toBool();
        m.disabled = obj.value(QStringLiteral("disabled")).toBool();
        if (!m.name.isEmpty())
            out.append(m);
    }
    return out;
}

void HyprlandState::enrichWithBreezebars(QList<WindowInfo> &windows) const
{
    if (windows.isEmpty())
        return;

    QHash<QString, int> byAddr;
    for (int i = 0; i < windows.size(); ++i)
        byAddr.insert(windows[i].address.toLower(), i);

    QByteArray csdRaw;
    if (runHyprctl({QStringLiteral("-j"), QStringLiteral("breezebars-csd")}, &csdRaw, 1000)) {
        const auto doc = QJsonDocument::fromJson(csdRaw);
        const auto arr = doc.object().value(QStringLiteral("windows")).toArray();
        for (const auto &v : arr) {
            const auto obj = v.toObject();
            const QString addr = obj.value(QStringLiteral("address")).toString().toLower();
            const auto it = byAddr.constFind(addr);
            if (it == byAddr.constEnd())
                continue;
            auto &w = windows[*it];
            w.hasServerBar = obj.value(QStringLiteral("visible")).toBool();
            const auto b = obj.value(QStringLiteral("borders")).toObject();
            w.borderLeft = b.value(QStringLiteral("left")).toInt();
            w.borderTop = b.value(QStringLiteral("top")).toInt();
            w.borderRight = b.value(QStringLiteral("right")).toInt();
            w.borderBottom = b.value(QStringLiteral("bottom")).toInt();
        }
    }

    QByteArray cfRaw;
    if (runHyprctl({QStringLiteral("breezebars-client-frame")}, &cfRaw, 1000)) {
        const auto doc = QJsonDocument::fromJson(cfRaw);
        const auto arr = doc.object().value(QStringLiteral("windows")).toArray();
        for (const auto &v : arr) {
            const auto obj = v.toObject();
            const QString addr = obj.value(QStringLiteral("address")).toString().toLower();
            const auto it = byAddr.constFind(addr);
            if (it == byAddr.constEnd())
                continue;
            const QString mode = obj.value(QStringLiteral("mode")).toString();
            if (mode != QStringLiteral("visual-shadow"))
                continue;
            const auto surf = obj.value(QStringLiteral("surface")).toArray();
            const auto geom = obj.value(QStringLiteral("geometry")).toArray();
            if (surf.size() >= 2 && geom.size() >= 4) {
                auto &w = windows[*it];
                w.hasClientShadow = true;
                w.clientSurfaceW = surf.at(0).toInt();
                w.clientSurfaceH = surf.at(1).toInt();
                w.clientGeomX = geom.at(0).toInt();
                w.clientGeomY = geom.at(1).toInt();
                w.clientGeomW = geom.at(2).toInt();
                w.clientGeomH = geom.at(3).toInt();
            }
        }
    }
}

QList<WindowInfo> HyprlandState::queryWindows() const
{
    QByteArray raw;
    if (!runHyprctl({QStringLiteral("-j"), QStringLiteral("clients")}, &raw))
        return {};
    const auto doc = QJsonDocument::fromJson(raw);
    if (!doc.isArray())
        return {};
    QList<WindowInfo> out;
    for (const auto &item : doc.array()) {
        const auto obj = item.toObject();
        if (!obj.contains(QStringLiteral("address")))
            continue;
        out.append(parseWindowObject(obj));
    }
    enrichWithBreezebars(out);
    return out;
}

std::optional<WindowInfo> HyprlandState::queryActiveWindow() const
{
    QByteArray raw;
    if (!runHyprctl({QStringLiteral("-j"), QStringLiteral("activewindow")}, &raw))
        return std::nullopt;
    const auto doc = QJsonDocument::fromJson(raw);
    if (!doc.isObject())
        return std::nullopt;
    const auto obj = doc.object();
    const QString addr = obj.value(QStringLiteral("address")).toString();
    if (addr.isEmpty() || addr == QStringLiteral("0x0"))
        return std::nullopt;
    QList<WindowInfo> list{parseWindowObject(obj)};
    enrichWithBreezebars(list);
    return list.first();
}

std::optional<QPointF> HyprlandState::queryCursorPos() const
{
    QByteArray raw;
    if (!runHyprctl({QStringLiteral("-j"), QStringLiteral("cursorpos")}, &raw))
        return std::nullopt;
    const auto doc = QJsonDocument::fromJson(raw);
    if (!doc.isObject())
        return std::nullopt;
    const auto obj = doc.object();
    if (!obj.contains(QStringLiteral("x")) || !obj.contains(QStringLiteral("y")))
        return std::nullopt;
    return QPointF(obj.value(QStringLiteral("x")).toDouble(),
                   obj.value(QStringLiteral("y")).toDouble());
}

QStringList HyprlandState::hideCallerWindows(qint64 pid) const
{
    if (pid <= 0)
        return {};
    const auto windows = queryWindows();
    QStringList hidden;
    static const QRegularExpression validAddr(QStringLiteral("^0x[0-9a-fA-F]+$"));
    for (const auto &w : windows) {
        if (w.pid != pid || !w.mapped || w.hidden)
            continue;
        if (w.tags.contains(QStringLiteral("bwm-no-capture")))
            continue;
        if (!validAddr.match(w.address).hasMatch())
            continue;
        const QString lua = QStringLiteral("hl.dispatch(hl.dsp.window.tag({ tag = \"+bwm-no-capture\", window = \"address:%1\" }))")
            .arg(w.address);
        if (runHyprctl({QStringLiteral("eval"), lua}, nullptr, 1000))
            hidden.append(w.address);
    }
    return hidden;
}

void HyprlandState::restoreCallerWindows(const QStringList &addresses) const
{
    static const QRegularExpression validAddr(QStringLiteral("^0x[0-9a-fA-F]+$"));
    for (const QString &addr : addresses) {
        if (!validAddr.match(addr).hasMatch())
            continue;
        const QString lua = QStringLiteral("hl.dispatch(hl.dsp.window.tag({ tag = \"-bwm-no-capture\", window = \"address:%1\" }))")
            .arg(addr);
        runHyprctl({QStringLiteral("eval"), lua}, nullptr, 1000);
    }
}

} // namespace BwmScreenshot
