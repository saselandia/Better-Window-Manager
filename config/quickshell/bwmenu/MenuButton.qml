import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "ThemeUtils.js" as Theme

Button {
    id: control
    required property var style
    property bool primary: false
    property bool chosen: false
    property var statusHealth: null
    font.family: style.font
    font.pixelSize: 13
    leftPadding: 16
    rightPadding: 16
    topPadding: 10
    bottomPadding: 10
    hoverEnabled: true
    opacity: enabled ? 1 : 0.45
    Keys.onReturnPressed: event => {
        if (control.enabled) { control.clicked(); event.accepted = true; }
    }
    Keys.onEnterPressed: event => {
        if (control.enabled) { control.clicked(); event.accepted = true; }
    }
    contentItem: RowLayout {
        spacing: 5
        StatusLight {
            visible: control.statusHealth !== null
            state: control.statusHealth?.state || "unknown"
            description: MenuLanguage.tr(control.statusHealth?.description || "Comprobando")
        }
        Text {
            Layout.fillWidth: true
            text: control.text
            font: control.font
            color: Theme.ink(btnBg.color)
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }
    background: Rectangle {
        id: btnBg
        radius: control.style.buttonRadius
        color: control.primary ? control.style.accent :
               control.chosen || control.hovered || control.activeFocus ? control.style.selection : control.style.surface
        border.width: control.activeFocus || control.chosen ? 2 : 1
        border.color: control.activeFocus || control.chosen ? control.style.accent : control.style.border
    }
}
