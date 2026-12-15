import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "ThemeUtils.js" as Theme

Rectangle {
    id: table
    required property var rows
    required property var style
    property string fontFamily: "sans-serif"
    property string expandedId: ""
    signal focusAbove()
    signal focusSidebar()
    signal revealItem(var item)
    readonly property color baseColor: style.background
    readonly property color surfaceColor: style.surface
    readonly property color ink: Theme.ink(baseColor)
    implicitHeight: contents.implicitHeight + 2
    color: baseColor
    border.color: style.border
    radius: Math.min(style.radius, 7)
    clip: true

    function focusRow(index) {
        if (rowRepeater.count <= 0) return false;
        const clamped = Math.max(0, Math.min(rowRepeater.count - 1, index));
        const item = rowRepeater.itemAt(clamped);
        if (item && item.rowItem) {
            item.rowItem.forceActiveFocus();
            table.revealItem(item.rowItem);
            return true;
        }
        return false;
    }

    function reference(row) {
        return row.versionPolicy === "commit exacto de Hyprland" ? MenuLanguage.tr("Commit exacto") : row.referenceVersion || (row.minimumVersion ? "≥ " + row.minimumVersion : "—");
    }
    function details(row) {
        return [(row.optional ? MenuLanguage.tr("Opcional. ") : "") + row.why, row.versionReason || "", row.detail || "",
                row.minimumVersion ? MenuLanguage.tr("Mínimo compatible: ") + row.minimumVersion : "",
                row.testedVersion ? MenuLanguage.tr("Probada con ") + row.testedVersion : "", MenuLanguage.tr("Instalada: ") + (row.version || MenuLanguage.tr("sin dato"))].filter(x => x).join("\n");
    }
    component Cell: Text {
        color: table.ink
        font.family: table.fontFamily
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    ColumnLayout {
        id: contents
        x: 1
        y: 1
        width: table.width - 2
        spacing: 0
        Rectangle {
            id: tableHeader
            Layout.fillWidth: true
            implicitHeight: 32
            color: table.surfaceColor
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                spacing: 10
                Item { Layout.preferredWidth: 20 }
                Cell { text: MenuLanguage.tr("Dependencia"); color: Theme.ink(tableHeader.color); Layout.fillWidth: true; font.bold: true }
                Cell { text: MenuLanguage.tr("Instalada"); color: Theme.ink(tableHeader.color); Layout.preferredWidth: table.width > 750 ? 220 : 160; font.bold: true }
                Cell { text: MenuLanguage.tr("Referencia BWM"); color: Theme.ink(tableHeader.color); Layout.preferredWidth: 115; font.bold: true }
            }
        }
        Repeater {
            id: rowRepeater
            model: table.rows
            ColumnLayout {
                id: entry
                required property var modelData
                required property int index
                readonly property alias rowItem: row
                Layout.fillWidth: true
                spacing: 0
                Rectangle {
                    id: row
                    Layout.fillWidth: true
                    implicitHeight: 34
                    color: hover.containsMouse || row.activeFocus || table.expandedId === entry.modelData.id ? table.style.selection : entry.index % 2 ? Theme.mix(table.baseColor, table.surfaceColor, 0.35) : table.baseColor
                    activeFocusOnTab: true
                    onActiveFocusChanged: if (activeFocus) table.revealItem(row)
                    Keys.onReturnPressed: event => { table.expandedId = table.expandedId === entry.modelData.id ? "" : entry.modelData.id; event.accepted = true; }
                    Keys.onEnterPressed: event => { table.expandedId = table.expandedId === entry.modelData.id ? "" : entry.modelData.id; event.accepted = true; }
                    Keys.onSpacePressed: event => { table.expandedId = table.expandedId === entry.modelData.id ? "" : entry.modelData.id; event.accepted = true; }
                    Keys.onUpPressed: event => {
                        if (entry.index > 0) table.focusRow(entry.index - 1);
                        else table.focusAbove();
                        event.accepted = true;
                    }
                    Keys.onDownPressed: event => {
                        if (entry.index + 1 < rowRepeater.count) table.focusRow(entry.index + 1);
                        event.accepted = true;
                    }
                    Keys.onLeftPressed: event => { table.focusSidebar(); event.accepted = true; }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        spacing: 10
                        StatusLight { state: entry.modelData.versionState || (entry.modelData.status === "ok" ? "ok" : "error"); description: entry.modelData.versionReason || entry.modelData.detail || "" }
                        Cell { text: entry.modelData.label; color: Theme.ink(row.color); Layout.fillWidth: true }
                        Cell { text: ["missing", "pending"].includes(entry.modelData.status) ? MenuLanguage.tr("Falta") : entry.modelData.version || "—"; color: Theme.ink(row.color); Layout.preferredWidth: table.width > 750 ? 220 : 160 }
                        Cell { text: table.reference(entry.modelData); color: Theme.ink(row.color); Layout.preferredWidth: 115 }
                    }
                    MouseArea {
                        id: hover
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { row.forceActiveFocus(); table.expandedId = table.expandedId === entry.modelData.id ? "" : entry.modelData.id; }
                    }
                    ToolTip.visible: hover.containsMouse && table.expandedId !== entry.modelData.id
                    ToolTip.text: entry.modelData.versionReason || entry.modelData.detail || MenuLanguage.tr("Ver detalle")
                    ToolTip.delay: 500
                    Rectangle { visible: row.activeFocus; anchors.fill: parent; color: "transparent"; border.color: table.style.accent; border.width: 2 }
                }
                Rectangle {
                    id: explanationPanel
                    visible: table.expandedId === entry.modelData.id
                    Layout.fillWidth: true
                    implicitHeight: explanation.implicitHeight + 18
                    color: table.surfaceColor
                    Cell {
                        id: explanation
                        x: 42
                        y: 9
                        width: parent.width - 55
                        text: table.details(entry.modelData)
                        color: Theme.ink(explanationPanel.color)
                        font.pixelSize: 11
                        wrapMode: Text.Wrap
                        elide: Text.ElideNone
                        lineHeight: 1.3
                    }
                }
                Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: table.style.border; opacity: 0.6 }
            }
        }
    }
}
