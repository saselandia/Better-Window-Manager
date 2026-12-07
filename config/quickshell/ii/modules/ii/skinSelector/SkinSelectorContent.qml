import qs
import qs.services
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.common.functions
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Qt5Compat.GraphicalEffects
import Quickshell
import Quickshell.Io

MouseArea {
    id: root

    signal closeRequested()

    property var items: []
    property string activeId: Config.options?.appearance?.bwmTheme ?? "default"
    property string applyingId: ""
    property bool loading: true
    property int currentIndex: 0

    readonly property int columns: Math.max(1, Math.min(3, items.length > 0 ? items.length : 3))
    readonly property int visibleRows: Math.max(1, Math.min(2, Math.ceil((items.length > 0 ? items.length : 3) / columns)))
    readonly property int cardWidth: 268
    readonly property int cardHeight: Math.round(cardWidth * 9 / 16) + 56
    readonly property var selectedItem: (currentIndex >= 0 && currentIndex < items.length) ? items[currentIndex] : null
    readonly property bool selectedIsActive: Boolean(selectedItem && selectedItem.id === activeId)

    readonly property string listScript: Quickshell.env("HOME") + "/.config/hypr/scripts/bwm-skin-list.py"
    readonly property string managerScript: Quickshell.env("HOME") + "/.config/hypr/scripts/bwm-theme-manager.py"
    readonly property string bwmenuScript: Quickshell.env("HOME") + "/.config/hypr/scripts/bwm-menu.py"

    implicitWidth: Math.max(460, Math.min(900, columns * cardWidth + 32 + Appearance.sizes.elevationMargin * 2))
    implicitHeight: mainColumn.implicitHeight + 28 + Appearance.sizes.elevationMargin * 2

    function refreshList() {
        root.loading = true;
        listProc.running = false;
        listProc.running = true;
    }

    function moveSelection(delta) {
        const n = root.items.length;
        if (n === 0) return;
        let next = root.currentIndex + delta;
        if (next < 0) next = 0;
        if (next >= n) next = n - 1;
        root.currentIndex = next;
        grid.positionViewAtIndex(next, GridView.Contain);
    }

    function applySkin(skinId) {
        if (!skinId || root.applyingId !== "") return;
        if (skinId === root.activeId) {
            root.closeRequested();
            return;
        }
        root.applyingId = skinId;
        root.closeRequested();
        Quickshell.execDetached([root.managerScript, "set", skinId]);
    }

    function activateCurrent() {
        if (root.selectedItem) {
            root.applySkin(root.selectedItem.id);
        }
    }

    Component.onCompleted: {
        refreshList();
        Qt.callLater(() => container.forceActiveFocus());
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
                    root.currentIndex = activeIdx >= 0 ? activeIdx : (root.items.length > 0 ? 0 : -1);
                } catch (e) {
                    root.items = [];
                    root.currentIndex = -1;
                }
            }
        }
    }

    StyledRectangularShadow {
        target: container
    }

    Rectangle {
        id: container
        anchors {
            fill: parent
            margins: Appearance.sizes.elevationMargin
        }
        focus: true
        border.width: 1
        border.color: Appearance.colors.colLayer0Border
        color: Appearance.colors.colLayer0
        radius: Math.max(Appearance.rounding.large, Appearance.rounding.screenRounding - Appearance.sizes.hyprlandGapsOut + 1)

        Keys.onPressed: event => {
            if (event.key === Qt.Key_Escape) {
                root.closeRequested();
                event.accepted = true;
            } else if (event.key === Qt.Key_Left || event.key === Qt.Key_H) {
                root.moveSelection(-1);
                event.accepted = true;
            } else if (event.key === Qt.Key_Right || event.key === Qt.Key_L) {
                root.moveSelection(1);
                event.accepted = true;
            } else if (event.key === Qt.Key_Up || event.key === Qt.Key_K) {
                root.moveSelection(-root.columns);
                event.accepted = true;
            } else if (event.key === Qt.Key_Down || event.key === Qt.Key_J) {
                root.moveSelection(root.columns);
                event.accepted = true;
            } else if (event.key === Qt.Key_Home) {
                if (root.items.length > 0) root.currentIndex = 0;
                event.accepted = true;
            } else if (event.key === Qt.Key_End) {
                if (root.items.length > 0) root.currentIndex = root.items.length - 1;
                event.accepted = true;
            } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
                root.activateCurrent();
                event.accepted = true;
            } else if (event.key >= Qt.Key_1 && event.key <= Qt.Key_9) {
                const idx = event.key - Qt.Key_1;
                if (idx < root.items.length) {
                    root.currentIndex = idx;
                    root.applySkin(root.items[idx].id);
                }
                event.accepted = true;
            }
        }

        ColumnLayout {
            id: mainColumn
            anchors {
                fill: parent
                margins: 14
            }
            spacing: 12

            // Cabecera minimalista estilo end-4
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 4
                Layout.rightMargin: 4
                spacing: 10

                Rectangle {
                    implicitWidth: 32
                    implicitHeight: 32
                    radius: Appearance.rounding.small
                    color: Appearance.colors.colPrimaryContainer

                    MaterialSymbol {
                        anchors.centerIn: parent
                        text: "palette"
                        fill: 1
                        iconSize: 18
                        color: Appearance.colors.colOnPrimaryContainer
                    }
                }

                ColumnLayout {
                    spacing: 0
                    Layout.fillWidth: true

                    StyledText {
                        text: Translation.tr("Estilos")
                        font {
                            pixelSize: Appearance.font.pixelSize.normal
                            weight: Font.Medium
                        }
                        color: Appearance.colors.colOnLayer0
                    }

                    StyledText {
                        visible: root.selectedItem !== null
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        text: root.selectedItem
                            ? (root.selectedItem.imitates || root.selectedItem.description || root.selectedItem.name)
                            : ""
                        font.pixelSize: Appearance.font.pixelSize.smallest
                        color: Appearance.colors.colSubtext
                    }
                }
            }

            // Cuadrícula de tarjetas de skin
            Item {
                id: gridRegion
                Layout.fillWidth: true
                Layout.preferredHeight: root.visibleRows * root.cardHeight
                Layout.fillHeight: true

                StyledIndeterminateProgressBar {
                    visible: root.loading && root.items.length === 0
                    anchors {
                        top: parent.top
                        left: parent.left
                        right: parent.right
                        leftMargin: 6
                        rightMargin: 6
                    }
                }

                GridView {
                    id: grid
                    anchors.fill: parent
                    clip: true
                    interactive: count > root.columns * 2
                    keyNavigationWraps: false
                    boundsBehavior: Flickable.StopAtBounds
                    cellWidth: Math.floor(width / root.columns)
                    cellHeight: root.cardHeight
                    model: root.items
                    currentIndex: root.currentIndex
                    ScrollBar.vertical: StyledScrollBar {}

                    delegate: SkinSelectorItem {
                        required property var modelData
                        required property int index

                        width: grid.cellWidth
                        height: grid.cellHeight
                        skinData: modelData
                        skinIndex: index
                        isSelected: index === root.currentIndex
                        isActive: modelData.id === root.activeId

                        onHovered: root.currentIndex = index
                        onActivated: root.applySkin(modelData.id)
                    }

                    layer.enabled: true
                    layer.effect: OpacityMask {
                        maskSource: Rectangle {
                            width: gridRegion.width
                            height: gridRegion.height
                            radius: Appearance.rounding.normal
                        }
                    }
                }
            }

            // Barra flotante inferior Material 3 Expressive (Toolbar + FAB de cierre, como Alt+W)
            Row {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 2
                spacing: 8

                Toolbar {
                    IconAndTextToolbarButton {
                        iconText: root.selectedIsActive ? "check_circle" : "check"
                        text: root.selectedIsActive ? Translation.tr("Activa") : Translation.tr("Aplicar")
                        toggled: !root.selectedIsActive && root.selectedItem !== null
                        colText: toggled ? Appearance.colors.colOnSecondaryContainer : Appearance.colors.colOnSurfaceVariant
                        onClicked: root.activateCurrent()
                        StyledToolTip {
                            text: root.selectedIsActive
                                ? Translation.tr("Skin actual (pulsa para cerrar)")
                                : Translation.tr("Aplicar la skin seleccionada (Intro)")
                        }
                    }

                    IconToolbarButton {
                        implicitWidth: height
                        text: "refresh"
                        onClicked: root.refreshList()
                        StyledToolTip {
                            text: Translation.tr("Recargar lista de estilos")
                        }
                    }

                    IconToolbarButton {
                        implicitWidth: height
                        text: "add"
                        onClicked: {
                            root.closeRequested();
                            Quickshell.execDetached(["python3", root.bwmenuScript]);
                        }
                        StyledToolTip {
                            text: Translation.tr("Añadir o gestionar skins en BWMenu")
                        }
                    }
                }

                ToolbarPairedFab {
                    iconText: "close"
                    onClicked: root.closeRequested()
                    StyledToolTip {
                        text: Translation.tr("Cerrar (Esc)")
                    }
                }
            }
        }
    }
}
