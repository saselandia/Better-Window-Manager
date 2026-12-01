// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import org.kde.kirigami as Kirigami
import org.kde.ksvg as KSvg
import org.kde.plasma.components as PC3
import org.kde.plasma.extras as PlasmaExtras

/**
 * Selector rápido de estilos (skins) de BWM para la skin Breeze (Alt+T).
 * Usa los elementos nativos del estilo de Plasma activo (dialogs/background,
 * widgets/viewitem, PlasmoidHeading, PC3 y Kirigami.Theme) y las vistas previas
 * declaradas por cada skin en bwm_skins.
 *
 * IPC: quickshell -c ii ipc call plasmaThemePicker toggle|open|close
 */
Scope {
    id: root

    property bool opened: false
    property string screenName: ""
    property var items: []
    property string activeId: "plasma"
    property string applyingId: ""
    property bool loading: false
    property int selectedIndex: 0
    property int columns: 3

    readonly property string listScript: Quickshell.env("HOME") + "/.config/hypr/skins/plasma/scripts/skin-list.py"
    readonly property string managerScript: Quickshell.env("HOME") + "/.config/hypr/scripts/bwm-theme-manager.py"
    readonly property string bwmenuScript: Quickshell.env("HOME") + "/.config/hypr/scripts/bwm-menu.py"

    function open() {
        root.screenName = Hyprland.focusedMonitor?.name ?? "";
        root.applyingId = "";
        root.opened = true;
        refreshList();
        Qt.callLater(() => keyScope.forceActiveFocus());
    }

    function close() {
        root.opened = false;
    }

    function toggle() {
        root.opened ? close() : open();
    }

    function refreshList() {
        root.loading = true;
        listProc.running = false;
        listProc.running = true;
    }

    function applySkin(skinId) {
        if (!skinId || root.applyingId !== "") return;
        if (skinId === root.activeId) {
            root.close();
            return;
        }
        root.applyingId = skinId;
        root.close();
        Quickshell.execDetached([root.managerScript, "set", skinId]);
    }

    function moveSelection(delta) {
        const n = root.items.length;
        if (n === 0) return;
        let next = root.selectedIndex + delta;
        if (next < 0) next = 0;
        if (next >= n) next = n - 1;
        root.selectedIndex = next;
        grid.positionViewAtIndex(next, GridView.Contain);
    }

    Process {
        id: listProc
        command: ["python3", root.listScript, "list"]
        stdout: StdioCollector {
            onStreamFinished: {
                root.loading = false;
                try {
                    const data = JSON.parse(this.text || "{}");
                    if (data.active) root.activeId = data.active;
                    root.items = data.items || [];
                    const activeIdx = root.items.findIndex(item => item.id === root.activeId || item.active);
                    root.selectedIndex = activeIdx >= 0 ? activeIdx : (root.items.length > 0 ? 0 : -1);
                } catch (e) {
                    root.items = [];
                    root.selectedIndex = -1;
                }
            }
        }
    }

    IpcHandler {
        target: "plasmaThemePicker"
        function toggle(): void { root.toggle(); }
        function open(): void { root.open(); }
        function close(): void { root.close(); }
    }

    PanelWindow {
        id: win
        visible: root.opened || dialogFrame.opacity > 0
        screen: Quickshell.screens.find(s => s.name === root.screenName) ?? Quickshell.screens[0]
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.namespace: "quickshell:plasmaThemePicker"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: root.opened ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        anchors { top: true; bottom: true; left: true; right: true }

        Rectangle {
            anchors.fill: parent
            color: Qt.rgba(0, 0, 0, root.opened ? 0.28 : 0.0)
            Behavior on color { ColorAnimation { duration: Kirigami.Units.shortDuration } }
            MouseArea {
                anchors.fill: parent
                onClicked: root.close()
            }
        }

        KSvg.FrameSvgItem {
            id: dialogFrame
            imagePath: "dialogs/background"
            readonly property int colsCount: Math.max(1, Math.min(3, root.items.length || 3))
            readonly property int rowsCount: Math.max(1, Math.ceil((root.items.length || 3) / colsCount))
            readonly property int maxW: Math.max(520, Math.min(920, Math.round(win.width * 0.68)))
            readonly property int idealCellW: Math.floor((maxW - dialogFrame.margins.left - dialogFrame.margins.right - Kirigami.Units.smallSpacing * 2) / colsCount)
            readonly property int idealCellH: Math.round(idealCellW * 9 / 16) + Kirigami.Units.gridUnit * 2.6
            readonly property int idealH: header.implicitHeight + dialogFrame.margins.top + dialogFrame.margins.bottom + Kirigami.Units.smallSpacing * 2 + rowsCount * idealCellH + 8
            width: maxW
            height: Math.min(Math.round(win.height * 0.72), Math.max(290, idealH))
            anchors.centerIn: parent

            opacity: root.opened ? 1 : 0
            scale: root.opened ? 1.0 : 0.97
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
            Behavior on scale { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }

            MouseArea { anchors.fill: parent }

            FocusScope {
                id: keyScope
                anchors.fill: parent
                focus: true

                Keys.onEscapePressed: root.close()
                Keys.onLeftPressed: event => { root.moveSelection(-1); event.accepted = true; }
                Keys.onRightPressed: event => { root.moveSelection(1); event.accepted = true; }
                Keys.onUpPressed: event => { root.moveSelection(-root.columns); event.accepted = true; }
                Keys.onDownPressed: event => { root.moveSelection(root.columns); event.accepted = true; }
                Keys.onReturnPressed: {
                    if (root.selectedIndex >= 0 && root.selectedIndex < root.items.length) {
                        root.applySkin(root.items[root.selectedIndex].id);
                    }
                }
                Keys.onEnterPressed: {
                    if (root.selectedIndex >= 0 && root.selectedIndex < root.items.length) {
                        root.applySkin(root.items[root.selectedIndex].id);
                    }
                }

                ColumnLayout {
                    anchors.fill: parent
                    anchors.leftMargin: dialogFrame.margins.left
                    anchors.rightMargin: dialogFrame.margins.right
                    anchors.topMargin: dialogFrame.margins.top
                    anchors.bottomMargin: dialogFrame.margins.bottom
                    spacing: 0

                    PlasmaExtras.PlasmoidHeading {
                        id: header
                        Layout.fillWidth: true
                        position: PlasmaExtras.PlasmoidHeading.Header
                        contentItem: RowLayout {
                            spacing: Kirigami.Units.smallSpacing

                            Kirigami.Icon {
                                source: "preferences-desktop-theme"
                                Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
                                Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
                            }

                            PC3.Label {
                                text: "Estilos de BWM"
                                font.bold: true
                                font.pointSize: Kirigami.Theme.defaultFont.pointSize + 1
                                color: Kirigami.Theme.textColor
                            }

                            Item { Layout.fillWidth: true }

                            PC3.ToolButton {
                                icon.name: "get-hot-new-stuff"
                                display: PC3.AbstractButton.IconOnly
                                focusPolicy: Qt.NoFocus
                                PC3.ToolTip.text: "Añadir skins en BWMenu"
                                PC3.ToolTip.visible: hovered
                                PC3.ToolTip.delay: Kirigami.Units.toolTipDelay
                                onClicked: {
                                    root.close();
                                    Quickshell.execDetached(["python3", root.bwmenuScript]);
                                }
                            }

                            PC3.ToolButton {
                                icon.name: "view-refresh"
                                display: PC3.AbstractButton.IconOnly
                                focusPolicy: Qt.NoFocus
                                PC3.ToolTip.text: "Recargar estilos"
                                PC3.ToolTip.visible: hovered
                                PC3.ToolTip.delay: Kirigami.Units.toolTipDelay
                                onClicked: root.refreshList()
                            }

                            PC3.ToolButton {
                                icon.name: "window-close"
                                display: PC3.AbstractButton.IconOnly
                                focusPolicy: Qt.NoFocus
                                PC3.ToolTip.text: "Cerrar (Esc)"
                                PC3.ToolTip.visible: hovered
                                PC3.ToolTip.delay: Kirigami.Units.toolTipDelay
                                onClicked: root.close()
                            }
                        }
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.margins: Kirigami.Units.smallSpacing

                        GridView {
                            id: grid
                            anchors.fill: parent
                            clip: true
                            readonly property int cols: dialogFrame.colsCount
                            onColsChanged: root.columns = cols
                            Component.onCompleted: root.columns = cols
                            cellWidth: Math.floor(width / cols)
                            cellHeight: Math.round(cellWidth * 9 / 16) + Kirigami.Units.gridUnit * 2.6
                            model: root.items
                            currentIndex: root.selectedIndex
                            boundsBehavior: Flickable.StopAtBounds

                            PC3.ScrollBar.vertical: PC3.ScrollBar {
                                policy: PC3.ScrollBar.AsNeeded
                            }

                            delegate: Item {
                                id: cell
                                required property var modelData
                                required property int index
                                width: grid.cellWidth
                                height: grid.cellHeight

                                readonly property bool isSelected: index === root.selectedIndex
                                readonly property bool isActive: modelData.id === root.activeId
                                readonly property bool isHovered: mouseArea.containsMouse

                                KSvg.FrameSvgItem {
                                    anchors.fill: parent
                                    anchors.margins: 3
                                    imagePath: "widgets/viewitem"
                                    prefix: cell.isSelected ? "selected" : (cell.isHovered ? "hover" : "normal")
                                    visible: cell.isSelected || cell.isHovered
                                }

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 8
                                    spacing: 5

                                    Item {
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true

                                        Rectangle {
                                            anchors.fill: parent
                                            radius: 4
                                            color: Kirigami.Theme.alternateBackgroundColor
                                            border.width: cell.isActive ? 2 : 1
                                            border.color: cell.isActive
                                                ? Kirigami.Theme.highlightColor
                                                : Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.16)
                                            clip: true

                                            Kirigami.Icon {
                                                anchors.centerIn: parent
                                                width: Kirigami.Units.iconSizes.large
                                                height: width
                                                source: "preferences-desktop-theme"
                                                visible: previewImg.status !== Image.Ready
                                                opacity: 0.6
                                            }

                                            Image {
                                                id: previewImg
                                                anchors.fill: parent
                                                anchors.margins: cell.isActive ? 2 : 1
                                                source: cell.modelData.preview ? ("file://" + cell.modelData.preview) : ""
                                                sourceSize.width: 480
                                                sourceSize.height: 270
                                                fillMode: Image.PreserveAspectCrop
                                                asynchronous: true
                                                cache: true
                                            }

                                            Rectangle {
                                                visible: cell.isActive
                                                anchors.right: parent.right
                                                anchors.top: parent.top
                                                anchors.margins: 6
                                                width: 22
                                                height: 22
                                                radius: 11
                                                color: Kirigami.Theme.highlightColor
                                                Kirigami.Icon {
                                                    anchors.centerIn: parent
                                                    width: 14
                                                    height: 14
                                                    source: "checkmark"
                                                    color: Kirigami.Theme.highlightedTextColor
                                                }
                                            }
                                        }
                                    }

                                    PC3.Label {
                                        Layout.fillWidth: true
                                        text: cell.modelData.name
                                        elide: Text.ElideMiddle
                                        horizontalAlignment: Text.AlignHCenter
                                        color: cell.isSelected ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                                        font.bold: cell.isActive || cell.isSelected
                                        maximumLineCount: 1
                                    }

                                    PC3.Label {
                                        Layout.fillWidth: true
                                        text: cell.modelData.imitates || ""
                                        visible: text.length > 0
                                        elide: Text.ElideRight
                                        horizontalAlignment: Text.AlignHCenter
                                        color: cell.isSelected ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.disabledTextColor
                                        font.pointSize: Kirigami.Theme.smallFont.pointSize
                                        maximumLineCount: 1
                                    }
                                }

                                MouseArea {
                                    id: mouseArea
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        root.selectedIndex = cell.index;
                                        root.applySkin(cell.modelData.id);
                                    }
                                }

                                PC3.ToolTip.visible: cell.isHovered && Boolean(cell.modelData.description)
                                PC3.ToolTip.text: cell.modelData.description || ""
                                PC3.ToolTip.delay: Kirigami.Units.toolTipDelay
                            }
                        }

                        PC3.BusyIndicator {
                            anchors.centerIn: parent
                            running: root.loading && root.items.length === 0
                            visible: running
                        }
                    }
                }
            }
        }
    }
}
