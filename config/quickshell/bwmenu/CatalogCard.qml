import QtQuick
import QtQuick.Layouts

Rectangle {
    id: card
    required property var entry
    required property var style
    signal openRequested()
    signal moveDelta(int delta)
    signal focusSidebar()
    implicitHeight: 282
    radius: 0
    color: activeFocus ? style.selection : style.surface
    border.color: activeFocus ? style.accent : style.border
    border.width: activeFocus ? 2 : 1
    activeFocusOnTab: true
    Keys.onReturnPressed: event => { openRequested(); event.accepted = true; }
    Keys.onEnterPressed: event => { openRequested(); event.accepted = true; }
    Keys.onSpacePressed: event => { openRequested(); event.accepted = true; }
    Keys.onLeftPressed: event => { moveDelta(-1); event.accepted = true; }
    Keys.onRightPressed: event => { moveDelta(1); event.accepted = true; }
    Keys.onUpPressed: event => { moveDelta(-2); event.accepted = true; }
    Keys.onDownPressed: event => { moveDelta(2); event.accepted = true; }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 9
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 135
            radius: 0
            color: card.style.background
            clip: true
            Image { id: image; anchors.fill: parent; source: card.entry.preview; fillMode: Image.PreserveAspectCrop; asynchronous: true; mipmap: true }
            Text { anchors.centerIn: parent; visible: image.status === Image.Error; text: "✦"; color: card.style.accent; font.pixelSize: 32 }
        }
        Text { Layout.fillWidth: true; text: card.entry.name; textFormat: Text.PlainText; color: card.style.foreground; font.family: card.style.font; font.pixelSize: 17; font.bold: true; elide: Text.ElideRight }
        Text { Layout.fillWidth: true; text: card.entry.description; textFormat: Text.PlainText; color: card.style.muted; font.family: card.style.font; font.pixelSize: 11; maximumLineCount: 2; wrapMode: Text.Wrap; elide: Text.ElideRight }
        RowLayout {
            Layout.fillWidth: true
            Text { Layout.fillWidth: true; text: card.entry.version + " · " + (card.entry.installed ? MenuLanguage.tr("Instalada") : MenuLanguage.tr("Disponible")); color: card.style.accent; font.family: card.style.font; font.pixelSize: 11; elide: Text.ElideRight }
            MenuButton { style: card.style; text: card.entry.installed ? MenuLanguage.tr("Ver skin") : MenuLanguage.tr("Ver instalación"); onClicked: card.openRequested() }
        }
    }
    Rectangle {
        visible: card.activeFocus
        anchors.fill: parent
        anchors.margins: -3
        color: "transparent"
        border.color: card.style.accent
        border.width: 2
    }
}
