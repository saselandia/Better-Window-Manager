// SPDX-License-Identifier: GPL-2.0-or-later
#include "bwmbackend.h"

#include <kscreen/mode.h>
#include <kscreen/output.h>
#include <kscreen/screen.h>

#include <KLocalizedString>

#include <QDir>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalSocket>
#include <QProcess>
#include <QProcessEnvironment>
#include <QRect>
#include <QRegularExpression>
#include <QTimer>

#include <cmath>

using namespace KScreen;

namespace BwmScreens
{
QString managerPath()
{
    const QString env = qEnvironmentVariable("BWM_MONITOR_MANAGER");
    if (!env.isEmpty()) {
        return env;
    }
    return QDir::homePath() + QStringLiteral("/.config/hypr/scripts/monitor-manager.py");
}

bool runManager(const QStringList &args, QByteArray *output, QString *error)
{
    QProcess process;
    process.setProgram(QStringLiteral("python3"));
    process.setArguments(QStringList{managerPath()} + args);
    process.start();
    if (!process.waitForStarted(3000) || !process.waitForFinished(15000)) {
        process.kill();
        process.waitForFinished(1000);
        if (error) {
            *error = i18n("The display manager did not respond");
        }
        return false;
    }
    const QByteArray out = process.readAllStandardOutput();
    if (process.exitStatus() != QProcess::NormalExit || process.exitCode() != 0) {
        if (error) {
            QString message = QString::fromUtf8(process.readAllStandardError()).trimmed();
            const auto reply = QJsonDocument::fromJson(message.toUtf8()).object();
            if (!reply.value(QStringLiteral("message")).toString().isEmpty()) {
                message = reply.value(QStringLiteral("message")).toString();
            }
            *error = message.isEmpty() ? i18n("The display manager failed") : message;
        }
        return false;
    }
    if (output) {
        *output = out;
    }
    return true;
}

static Output::Rotation rotationFor(int transform)
{
    // Hyprland usa wl_output_transform; libkscreen traduce 90 → Left (backend kwayland).
    switch (transform & 3) {
    case 1:
        return Output::Left;
    case 2:
        return Output::Inverted;
    case 3:
        return Output::Right;
    default:
        return Output::None;
    }
}

static int transformFor(Output::Rotation rotation, int previous)
{
    const int flipped = previous & 4;
    switch (rotation) {
    case Output::Left:
        return 1 | flipped;
    case Output::Inverted:
        return 2 | flipped;
    case Output::Right:
        return 3 | flipped;
    default:
        return 0 | flipped;
    }
}

static Output::Type typeFor(const QString &name)
{
    if (name.startsWith(QLatin1String("eDP")) || name.startsWith(QLatin1String("LVDS")) || name.startsWith(QLatin1String("DSI"))) {
        return Output::Panel;
    }
    if (name.startsWith(QLatin1String("HDMI"))) {
        return Output::HDMI;
    }
    if (name.startsWith(QLatin1String("DP"))) {
        return Output::DisplayPort;
    }
    return Output::Unknown;
}

static QString modeId(const QSize &size, double rate)
{
    return QStringLiteral("%1x%2@%3").arg(size.width()).arg(size.height()).arg(rate, 0, 'f', 2);
}

ConfigPtr fromManager(const QJsonArray &monitors)
{
    auto config = ConfigPtr::create();
    config->setSupportedFeatures(Config::Feature::Writable | Config::Feature::PerOutputScaling | Config::Feature::OutputReplication
                                 | Config::Feature::PrimaryDisplay);
    auto screen = ScreenPtr::create();
    screen->setId(1);
    screen->setMinSize(QSize(1, 1));
    screen->setMaxSize(QSize(32768, 32768));
    config->setScreen(screen);

    static const QRegularExpression modePattern(QStringLiteral("^(\\d+)x(\\d+)@([0-9.]+)Hz$"));
    OutputList outputs;
    QHash<QString, int> idForDescription;
    QRect bounds;
    for (int i = 0; i < monitors.size(); ++i) {
        const QJsonObject m = monitors.at(i).toObject();
        const QString description = m.value(QStringLiteral("description")).toString();
        if (description.isEmpty()) {
            continue; // Sin descripción no hay identidad persistente (nunca por conector).
        }
        auto output = OutputPtr::create();
        output->setId(i + 1);
        idForDescription.insert(description, i + 1);
        output->setName(m.value(QStringLiteral("name")).toString());
        output->setVendor(m.value(QStringLiteral("make")).toString());
        output->setModel(m.value(QStringLiteral("model")).toString());
        output->setType(typeFor(output->name()));
        output->setConnected(true);
        output->setEnabled(!m.value(QStringLiteral("disabled")).toBool());

        ModeList modes;
        QStringList preferred;
        for (const auto &value : m.value(QStringLiteral("availableModes")).toArray()) {
            const auto match = modePattern.match(value.toString());
            if (!match.hasMatch()) {
                continue;
            }
            const QSize size(match.captured(1).toInt(), match.captured(2).toInt());
            const double rate = match.captured(3).toDouble();
            const QString id = modeId(size, rate);
            if (modes.contains(id)) {
                continue;
            }
            auto mode = ModePtr::create();
            mode->setId(id);
            mode->setName(QStringLiteral("%1x%2").arg(size.width()).arg(size.height()));
            mode->setSize(size);
            mode->setRefreshRate(float(rate));
            modes.insert(id, mode);
            if (preferred.isEmpty()) {
                preferred << id; // Hyprland enumera primero el modo preferido.
            }
        }
        const QSize current(m.value(QStringLiteral("width")).toInt(), m.value(QStringLiteral("height")).toInt());
        const double currentRate = m.value(QStringLiteral("refreshRate")).toDouble();
        QString currentId;
        double best = 1e9;
        for (const auto &mode : std::as_const(modes)) {
            if (mode->size() != current) {
                continue;
            }
            const double distance = std::abs(mode->refreshRate() - currentRate);
            if (distance < best) {
                best = distance;
                currentId = mode->id();
            }
        }
        if (currentId.isEmpty() && current.isValid()) {
            // Modo actual que Hyprland no anuncia (p. ej. uno personalizado): se conserva.
            auto mode = ModePtr::create();
            currentId = modeId(current, currentRate);
            mode->setId(currentId);
            mode->setName(QStringLiteral("%1x%2").arg(current.width()).arg(current.height()));
            mode->setSize(current);
            mode->setRefreshRate(float(currentRate));
            modes.insert(currentId, mode);
        }
        output->setModes(modes);
        output->setPreferredModes(preferred);
        output->setCurrentModeId(currentId);
        output->setPos(QPoint(m.value(QStringLiteral("x")).toInt(), m.value(QStringLiteral("y")).toInt()));
        output->setScale(m.value(QStringLiteral("scale")).toDouble(1.0));
        output->setRotation(rotationFor(m.value(QStringLiteral("transform")).toInt()));
        output->setPriority(m.value(QStringLiteral("is_primary")).toBool() ? 1 : 2 + i);
        output->setCapabilities({});
        outputs.insert(output->id(), output);
    }
    for (int i = 0; i < monitors.size(); ++i) {
        const QString source = monitors.at(i).toObject().value(QStringLiteral("mirrorOf")).toString();
        for (const auto &output : std::as_const(outputs)) {
            if (output->id() == i + 1 && !source.isEmpty()) {
                output->setReplicationSource(idForDescription.value(source, 0));
            }
        }
    }
    config->setOutputs(outputs);
    for (const auto &output : config->outputs()) {
        if (output->isEnabled() && output->currentMode()) {
            bounds |= QRect(output->pos(), config->logicalSizeForOutputInt(*output));
        }
    }
    screen->setCurrentSize(bounds.size().isValid() ? bounds.size() : QSize(1, 1));
    return config;
}

bool canBeApplied(const ConfigPtr &config, QString *error)
{
    int enabled = 0;
    for (const auto &output : config->outputs()) {
        if (!output->isEnabled()) {
            continue;
        }
        ++enabled;
        if (!output->currentMode()) {
            if (error) {
                *error = i18n("%1 has no valid mode", output->name());
            }
            return false;
        }
    }
    if (!enabled) {
        if (error) {
            *error = i18n("All displays are disabled. Enable at least one.");
        }
        return false;
    }
    return true;
}

QJsonArray toManager(const ConfigPtr &config, const QJsonArray &monitors, QString *error)
{
    QJsonArray result;
    int oldPrimary = -1;
    int newPrimary = -1;
    for (int i = 0; i < monitors.size(); ++i) {
        QJsonObject m = monitors.at(i).toObject();
        if (m.value(QStringLiteral("is_primary")).toBool()) {
            oldPrimary = i;
        }
        const auto output = config->output(i + 1);
        if (!output) {
            result << m; // Pantalla sin identidad: se conserva tal cual.
            continue;
        }
        const auto mode = output->currentMode();
        if (output->isEnabled() && !mode) {
            if (error) {
                *error = i18n("%1 has no valid mode", output->name());
            }
            return {};
        }
        m[QStringLiteral("disabled")] = !output->isEnabled();
        if (mode) {
            m[QStringLiteral("width")] = mode->size().width();
            m[QStringLiteral("height")] = mode->size().height();
            m[QStringLiteral("refreshRate")] = std::round(mode->refreshRate() * 100.0) / 100.0;
        }
        m[QStringLiteral("x")] = output->pos().x();
        m[QStringLiteral("y")] = output->pos().y();
        m[QStringLiteral("scale")] = std::round(output->scale() * 1000.0) / 1000.0;
        m[QStringLiteral("transform")] = transformFor(output->rotation(), m.value(QStringLiteral("transform")).toInt());
        QString mirror;
        if (const int source = output->replicationSource()) {
            if (source >= 1 && source <= monitors.size()) {
                mirror = monitors.at(source - 1).toObject().value(QStringLiteral("description")).toString();
            }
        }
        m[QStringLiteral("mirrorOf")] = mirror;
        const bool primary = output->isEnabled() && mirror.isEmpty() && output->priority() == 1;
        m[QStringLiteral("is_primary")] = primary;
        if (primary) {
            newPrimary = i;
        }
        result << m;
    }
    // En BWM la pantalla principal es la que tiene los escritorios 1-9 (como `set-primary`):
    // al cambiarla se intercambian sus escritorios con los de la anterior.
    if (newPrimary >= 0 && oldPrimary >= 0 && newPrimary != oldPrimary) {
        QJsonObject a = result.at(newPrimary).toObject();
        QJsonObject b = result.at(oldPrimary).toObject();
        const QJsonValue workspaces = a.value(QStringLiteral("workspaces"));
        a[QStringLiteral("workspaces")] = b.value(QStringLiteral("workspaces"));
        b[QStringLiteral("workspaces")] = workspaces.toString().isEmpty() ? QJsonValue(QStringLiteral("10")) : workspaces;
        result[newPrimary] = a;
        result[oldPrimary] = b;
    }
    return result;
}

Watcher::Watcher(QObject *parent)
    : QObject(parent)
    , m_socket(new QLocalSocket(this))
    , m_retry(new QTimer(this))
{
    m_retry->setSingleShot(true);
    m_retry->setInterval(2000);
    connect(m_retry, &QTimer::timeout, this, &Watcher::connectSocket);
    connect(m_socket, &QLocalSocket::disconnected, m_retry, qOverload<>(&QTimer::start));
    connect(m_socket, &QLocalSocket::errorOccurred, m_retry, qOverload<>(&QTimer::start));
    connect(m_socket, &QLocalSocket::readyRead, this, [this]() {
        m_buffer += m_socket->readAll();
        bool relevant = false;
        qsizetype end;
        while ((end = m_buffer.indexOf('\n')) >= 0) {
            const QByteArray line = m_buffer.left(end);
            m_buffer.remove(0, end + 1);
            relevant |= line.startsWith("monitoradded") || line.startsWith("monitorremoved") || line.startsWith("configreloaded");
        }
        if (m_buffer.size() > 65536) {
            m_buffer.clear();
        }
        if (relevant) {
            Q_EMIT changed();
        }
    });
    connectSocket();
}

void Watcher::connectSocket()
{
    const QString runtime = qEnvironmentVariable("XDG_RUNTIME_DIR");
    const QString signature = qEnvironmentVariable("HYPRLAND_INSTANCE_SIGNATURE");
    if (runtime.isEmpty() || signature.isEmpty()) {
        return;
    }
    m_socket->abort();
    m_socket->connectToServer(runtime + QStringLiteral("/hypr/") + signature + QStringLiteral("/.socket2.sock"), QIODevice::ReadOnly);
}
}
