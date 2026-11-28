// SPDX-License-Identifier: GPL-2.0-or-later
// BWM: puente entre el modelo de kscreen (KScreen::Config) y el gestor común de pantallas
// de BWM (config/hypr/scripts/monitor-manager.py), el mismo que usan default (end-4) y Retro.
// Sustituye al backend de libkscreen (KWin), que no existe sobre Hyprland.
#pragma once

#include <QJsonArray>
#include <QObject>
#include <QString>

#include <kscreen/config.h>

class QLocalSocket;
class QTimer;

namespace BwmScreens
{
// Ruta del gestor común; BWM_MONITOR_MANAGER la sustituye en las pruebas.
QString managerPath();

// Convierte la lista de `monitor-manager.py list` en un KScreen::Config sin backend.
KScreen::ConfigPtr fromManager(const QJsonArray &monitors);

// Aplica el KScreen::Config editado sobre la lista original: conserva los campos que la KCM no
// toca (workspaces, descripción, transformaciones con reflejo) y traduce prioridad, réplica,
// modo, posición, escala, giro y activación. Devuelve un mensaje en `error` si no se puede.
QJsonArray toManager(const KScreen::ConfigPtr &config, const QJsonArray &monitors, QString *error);

// Comprueba lo que libkscreen comprobaría con su backend (Config::canBeApplied).
bool canBeApplied(const KScreen::ConfigPtr &config, QString *error);

// Ejecuta el gestor; `list` lee, `apply` guarda (monitors.lua + hyprctl reload).
bool runManager(const QStringList &args, QByteArray *output, QString *error);

// Vigila monitoradded/monitorremoved/configreloaded en el socket de eventos de Hyprland.
class Watcher : public QObject
{
    Q_OBJECT
public:
    explicit Watcher(QObject *parent = nullptr);
Q_SIGNALS:
    void changed();

private:
    void connectSocket();
    QLocalSocket *m_socket;
    QTimer *m_retry;
    QByteArray m_buffer;
};
}
