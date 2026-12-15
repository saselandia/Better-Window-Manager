import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: card
    required property var skin
    required property var style
    property bool selected: false
    property bool active: false
    property var health: ({state:"unknown", description:MenuLanguage.tr("Comprobando")})
    signal chosen()
    signal activateRequested()
    signal moveDelta(int delta)
    signal focusSidebar()
    signal focusActions()
    implicitHeight: 214
    radius: 0
    color: selected ? style.selection : style.surface
    border.color: selected || active || activeFocus ? style.accent : style.border
    border.width: selected || activeFocus ? 2 : 1
    activeFocusOnTab: true
    onActiveFocusChanged: if (activeFocus && !selected) chosen()
    Keys.onReturnPressed: event => { chosen(); activateRequested(); event.accepted = true; }
    Keys.onEnterPressed: event => { chosen(); activateRequested(); event.accepted = true; }
    Keys.onSpacePressed: event => { chosen(); activateRequested(); event.accepted = true; }
    Keys.onLeftPressed: event => { moveDelta(-1); event.accepted = true; }
    Keys.onRightPressed: event => { moveDelta(1); event.accepted = true; }
    Keys.onUpPressed: event => { moveDelta(-3); event.accepted = true; }
    Keys.onDownPressed: event => { focusActions(); event.accepted = true; }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 10
        spacing: 10
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 144
            radius: 0
            color: card.style.background
            clip: true
            Image {
                anchors.fill: parent
                source: (card.active && card.skin.wallpaper) ? ("file://" + card.skin.wallpaper)
                      : card.skin.preview ? ("file://" + card.skin.preview) : ""
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                mipmap: true
            }
            Rectangle {
                visible: card.active && !!card.skin.wallpaper
                width: parent.width * 0.75
                height: parent.height * 0.55
                anchors.centerIn: parent
                radius: Math.min(card.skin.rounding, 8)
                color: card.style.background
                border.color: card.style.accent
                border.width: 1
                Column {
                    anchors.centerIn: parent
                    spacing: 7
                    Text { text: card.style.themeName; color: card.style.accent; font.family: card.style.font; font.pixelSize: 11; font.bold: true }
                    Row { spacing: 4; Repeater { model: [card.style.accent, card.style.foreground, card.style.surface]; Rectangle { required property string modelData; width: 22; height: 5; color: modelData; radius: Math.min(card.skin.rounding, 3) } } }
                }
            }
            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    GradientStop { position: 0.3; color: "transparent" }
                    GradientStop { position: 1; color: "#bb000000" }
                }
            }
            Rectangle {
                visible: card.active
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 8
                width: activeText.implicitWidth + 16
                height: 24
                radius: 0
                color: card.style.accent
                Text { id: activeText; anchors.centerIn: parent; text: MenuLanguage.tr("Activa"); color: card.style.onAccent; font.pixelSize: 10; font.bold: true }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 4
            StatusLight { state: card.health.state; description: MenuLanguage.tr(card.health.description) }
            Text {
                Layout.fillWidth: true
                text: card.skin.name
                color: card.style.foreground
                font.family: card.skin.font
                font.pixelSize: 15
                font.bold: true
                elide: Text.ElideRight
            }
        }
    }
    MouseArea {
        id: cardHover
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: { card.forceActiveFocus(); card.chosen(); }
        onDoubleClicked: { card.forceActiveFocus(); card.chosen(); card.activateRequested(); }
    }
    ToolTip.visible: cardHover.containsMouse
    ToolTip.text: MenuLanguage.tr("Núcleo y skin: ") + MenuLanguage.tr(health.description)
    ToolTip.delay: 400
    Rectangle {
        visible: card.activeFocus
        anchors.fill: parent
        anchors.margins: -3
        color: "transparent"
        radius: card.radius
        border.color: card.style.accent
        border.width: 2
    }
}
