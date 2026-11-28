// SPDX-License-Identifier: GPL-2.0-or-later
#include "outputidentifier.h"

#include "common/utils.h"

#include <kscreen/mode.h>
#include <kscreen/output.h>

#include <LayerShellQt/window.h>

#include <QGuiApplication>
#include <QPointer>
#include <QQmlComponent>
#include <QQmlEngine>
#include <QQuickWindow>
#include <QScreen>
#include <QTimer>

namespace BwmScreens
{
// Mismo contenido que el OutputLocator de KWin 6: nombre de la pantalla y su modo, centrados.
static const char identifierQml[] = R"QML(
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
Window {
    id: root
    property string outputName
    property string resolution
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
    width: frame.implicitWidth
    height: frame.implicitHeight
    Rectangle {
        id: frame
        anchors.fill: parent
        implicitWidth: layout.implicitWidth + Kirigami.Units.gridUnit * 2
        implicitHeight: layout.implicitHeight + Kirigami.Units.gridUnit * 2
        radius: Kirigami.Units.cornerRadius
        Kirigami.Theme.colorSet: Kirigami.Theme.Window
        Kirigami.Theme.inherit: false
        color: Kirigami.Theme.backgroundColor
        border.color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
        ColumnLayout {
            id: layout
            anchors.centerIn: parent
            Kirigami.Heading {
                Layout.alignment: Qt.AlignHCenter
                text: root.outputName
            }
            QQC2.Label {
                Layout.alignment: Qt.AlignHCenter
                text: root.resolution
            }
        }
    }
}
)QML";

void identifyOutputs(const KScreen::ConfigPtr &config)
{
    static QPointer<QQmlEngine> engine;
    if (!engine) {
        engine = new QQmlEngine(qApp);
    }
    QQmlComponent component(engine);
    component.setData(identifierQml, QUrl(QStringLiteral("bwm:/OutputIdentifier.qml")));
    const auto screens = QGuiApplication::screens();
    for (const auto &output : config->outputs()) {
        if (!output->isEnabled() || !output->currentMode()) {
            continue;
        }
        QScreen *screen = nullptr;
        for (QScreen *candidate : screens) {
            if (candidate->name() == output->name()) {
                screen = candidate;
            }
        }
        if (!screen) {
            continue;
        }
        const auto mode = output->currentMode();
        auto *window = qobject_cast<QQuickWindow *>(component.createWithInitialProperties(
            {{QStringLiteral("outputName"), Utils::outputName(output)},
             {QStringLiteral("resolution"),
              QStringLiteral("%1 × %2 · %3 Hz").arg(mode->size().width()).arg(mode->size().height()).arg(mode->refreshRate(), 0, 'f', 0)}}));
        if (!window) {
            continue;
        }
        window->setScreen(screen);
        if (auto *layer = LayerShellQt::Window::get(window)) {
            layer->setLayer(LayerShellQt::Window::LayerOverlay);
            layer->setScope(QStringLiteral("bwm-identify-output"));
            layer->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityNone);
            layer->setExclusiveZone(-1);
            layer->setAnchors({});
            layer->setScreenConfiguration(LayerShellQt::Window::ScreenFromQWindow);
        }
        window->show();
        QTimer::singleShot(2500, window, &QObject::deleteLater);
    }
}
}
