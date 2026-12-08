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
 * Selector rápido de fondos de pantalla para la skin Breeze (Alt+W).
 * Usa los elementos nativos del estilo de Plasma activo (dialogs/background,
 * widgets/viewitem, PlasmoidHeading, PC3 y Kirigami.Theme), adaptándose
 * automáticamente a Sweet, Breeze, Nordic, Se7enAero y cualquier tema KDE.
 *
 * IPC: quickshell -c ii ipc call plasmaWallpaperPicker toggle|open|close
 */
Scope {
    id: root

    property bool opened: false
    property string screenName: ""
    property var allItems: []
    property var filteredItems: []
    property string wallpaperDir: ""
    property string activePath: ""
    property string searchQuery: ""
    property bool loading: false
    property bool thumbsRequestedThisOpen: false
    property bool preserveNextSelection: false
    property int selectedIndex: 0
    property int columns: 4

    readonly property string listScript: Quickshell.env("HOME") + "/.config/hypr/skins/plasma/scripts/wallpaper-list.py"
    readonly property string applyScript: Quickshell.env("HOME") + "/.config/hypr/scripts/set-wallpaper.sh"

    function open() {
        root.screenName = Hyprland.focusedMonitor?.name ?? "";
        root.searchQuery = "";
        root.thumbsRequestedThisOpen = false;
        root.preserveNextSelection = false;
        root.opened = true;
        refreshList(false);
        Qt.callLater(() => searchField.forceActiveFocus());
    }

    function close() {
        root.opened = false;
    }

    function toggle() {
        root.opened ? close() : open();
    }

    function refreshList(preserveSelection) {
        root.preserveNextSelection = Boolean(preserveSelection);
        root.loading = true;
        listProc.running = false;
        listProc.command = root.screenName
            ? ["python3", root.listScript, "list", root.screenName]
            : ["python3", root.listScript, "list"];
        listProc.running = true;
    }

    function updateFilter(preserveSelection) {
        const prevPath = (preserveSelection && root.selectedIndex >= 0 && root.selectedIndex < root.filteredItems.length)
            ? root.filteredItems[root.selectedIndex].path
            : "";
        const q = root.searchQuery.trim().toLowerCase();
        if (!q) {
            root.filteredItems = root.allItems.slice();
        } else {
            root.filteredItems = root.allItems.filter(item =>
                item.name.toLowerCase().includes(q) || item.fileName.toLowerCase().includes(q)
            );
        }
        if (prevPath) {
            const prevIdx = root.filteredItems.findIndex(item => item.path === prevPath);
            if (prevIdx >= 0) {
                root.selectedIndex = prevIdx;
                return;
            }
        }
        const activeIdx = root.filteredItems.findIndex(item => item.path === root.activePath || item.active);
        root.selectedIndex = activeIdx >= 0 ? activeIdx : (root.filteredItems.length > 0 ? 0 : -1);
    }

    function applyWallpaper(path, keepOpen) {
        if (!path) return;
        root.activePath = path;
        if (root.screenName) {
            Quickshell.execDetached(["env", "BWM_WALLPAPER_SCREEN=" + root.screenName, root.applyScript, path]);
        } else {
            Quickshell.execDetached([root.applyScript, path]);
        }
        if (!keepOpen) {
            root.close();
        }
    }

    function applyRandom() {
        if (root.filteredItems.length === 0) return;
        const pool = root.filteredItems.length > 1
            ? root.filteredItems.filter(i => i.path !== root.activePath)
            : root.filteredItems;
        const pick = pool[Math.floor(Math.random() * pool.length)];
        if (pick) {
            const idx = root.filteredItems.findIndex(i => i.path === pick.path);
            if (idx >= 0) root.selectedIndex = idx;
            applyWallpaper(pick.path, true);
        }
    }

    function moveSelection(delta) {
        const n = root.filteredItems.length;
        if (n === 0) return;
        let next = root.selectedIndex + delta;
        if (next < 0) next = 0;
        if (next >= n) next = n - 1;
        root.selectedIndex = next;
        grid.positionViewAtIndex(next, GridView.Contain);
    }

    onSearchQueryChanged: updateFilter(false)

    Process {
        id: listProc
        command: ["python3", root.listScript, "list"]
        stdout: StdioCollector {
            onStreamFinished: {
                root.loading = false;
                const preserve = root.preserveNextSelection;
                root.preserveNextSelection = false;
                try {
                    const data = JSON.parse(this.text || "{}");
                    root.wallpaperDir = data.dir || "";
                    if (data.active) root.activePath = data.active;
                    root.allItems = data.items || [];
                    root.updateFilter(preserve);
                    if ((data.missingThumbs || 0) > 0 && !root.thumbsRequestedThisOpen && !thumbsProc.running) {
                        root.thumbsRequestedThisOpen = true;
                        thumbsProc.running = true;
                    }
                } catch (e) {
                    root.allItems = [];
                    root.updateFilter(false);
                }
            }
        }
    }

    Process {
        id: thumbsProc
        command: ["python3", root.listScript, "thumbs"]
        stdout: StdioCollector {
            onStreamFinished: {
                let generated = 0;
                try {
                    const res = JSON.parse(this.text || "{}");
                    generated = res.generated || 0;
                } catch (e) {
                    generated = 0;
                }
                if (root.opened && generated > 0) {
                    refreshList(true);
                }
            }
        }
    }

    IpcHandler {
        target: "plasmaWallpaperPicker"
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
        WlrLayershell.namespace: "quickshell:plasmaWallpaperPicker"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: root.opened ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        anchors { top: true; bottom: true; left: true; right: true }

        // Dim backdrop sutil al abrir; clic fuera cierra
        Rectangle {
            anchors.fill: parent
            color: Qt.rgba(0, 0, 0, root.opened ? 0.28 : 0.0)
            Behavior on color { ColorAnimation { duration: Kirigami.Units.shortDuration } }
            MouseArea {
                anchors.fill: parent
                onClicked: root.close()
            }
        }

        // Diálogo centrado con marco SVG original del tema de Plasma activo
        KSvg.FrameSvgItem {
            id: dialogFrame
            imagePath: "dialogs/background"
            readonly property int maxW: Math.max(520, Math.min(980, Math.round(win.width * 0.72)))
            readonly property int maxH: Math.max(400, Math.min(680, Math.round(win.height * 0.74)))
            width: maxW
            height: maxH
            anchors.centerIn: parent

            opacity: root.opened ? 1 : 0
            scale: root.opened ? 1.0 : 0.97
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
            Behavior on scale { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }

            // Evita cerrar al hacer clic dentro del diálogo
            MouseArea { anchors.fill: parent }

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: dialogFrame.margins.left
                anchors.rightMargin: dialogFrame.margins.right
                anchors.topMargin: dialogFrame.margins.top
                anchors.bottomMargin: dialogFrame.margins.bottom
                spacing: 0

                // Cabecera nativa estilo Plasma (PlasmoidHeading)
                PlasmaExtras.PlasmoidHeading {
                    Layout.fillWidth: true
                    position: PlasmaExtras.PlasmoidHeading.Header
                    contentItem: RowLayout {
                        spacing: Kirigami.Units.smallSpacing

                        Kirigami.Icon {
                            source: "preferences-desktop-wallpaper"
                            Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
                            Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
                        }

                        PC3.Label {
                            text: "Fondos de pantalla"
                            font.bold: true
                            font.pointSize: Kirigami.Theme.defaultFont.pointSize + 1
                            color: Kirigami.Theme.textColor
                        }

                        Item { Layout.preferredWidth: Kirigami.Units.smallSpacing }

                        PC3.TextField {
                            id: searchField
                            Layout.fillWidth: true
                            placeholderText: "Buscar fondo…"
                            text: root.searchQuery
                            onTextChanged: root.searchQuery = text
                            leftPadding: Kirigami.Units.iconSizes.small + Kirigami.Units.smallSpacing * 2

                            Kirigami.Icon {
                                anchors.left: parent.left
                                anchors.leftMargin: Kirigami.Units.smallSpacing
                                anchors.verticalCenter: parent.verticalCenter
                                width: Kirigami.Units.iconSizes.small
                                height: width
                                source: "search"
                                opacity: 0.7
                            }

                            Keys.onEscapePressed: {
                                if (text.length > 0) {
                                    text = "";
                                } else {
                                    root.close();
                                }
                            }
                            Keys.onLeftPressed: event => {
                                if (cursorPosition === 0 || text.length === 0) {
                                    root.moveSelection(-1);
                                    event.accepted = true;
                                }
                            }
                            Keys.onRightPressed: event => {
                                if (cursorPosition === text.length || text.length === 0) {
                                    root.moveSelection(1);
                                    event.accepted = true;
                                }
                            }
                            Keys.onUpPressed: event => {
                                root.moveSelection(-root.columns);
                                event.accepted = true;
                            }
                            Keys.onDownPressed: event => {
                                root.moveSelection(root.columns);
                                event.accepted = true;
                            }
                            Keys.onReturnPressed: event => {
                                if (root.selectedIndex >= 0 && root.selectedIndex < root.filteredItems.length) {
                                    const keepOpen = (event.modifiers & Qt.ShiftModifier) !== 0;
                                    root.applyWallpaper(root.filteredItems[root.selectedIndex].path, keepOpen);
                                }
                            }
                            Keys.onEnterPressed: event => {
                                if (root.selectedIndex >= 0 && root.selectedIndex < root.filteredItems.length) {
                                    const keepOpen = (event.modifiers & Qt.ShiftModifier) !== 0;
                                    root.applyWallpaper(root.filteredItems[root.selectedIndex].path, keepOpen);
                                }
                            }
                        }

                        PC3.ToolButton {
                            icon.name: "media-playlist-shuffle"
                            display: PC3.AbstractButton.IconOnly
                            focusPolicy: Qt.NoFocus
                            PC3.ToolTip.text: "Fondo aleatorio"
                            PC3.ToolTip.visible: hovered
                            PC3.ToolTip.delay: Kirigami.Units.toolTipDelay
                            onClicked: root.applyRandom()
                        }

                        PC3.ToolButton {
                            icon.name: "view-refresh"
                            display: PC3.AbstractButton.IconOnly
                            focusPolicy: Qt.NoFocus
                            PC3.ToolTip.text: "Recargar fondos"
                            PC3.ToolTip.visible: hovered
                            PC3.ToolTip.delay: Kirigami.Units.toolTipDelay
                            onClicked: {
                                root.thumbsRequestedThisOpen = false;
                                root.refreshList(true);
                            }
                        }

                        PC3.ToolButton {
                            icon.name: "folder-open"
                            display: PC3.AbstractButton.IconOnly
                            focusPolicy: Qt.NoFocus
                            PC3.ToolTip.text: "Abrir carpeta de fondos"
                            PC3.ToolTip.visible: hovered
                            PC3.ToolTip.delay: Kirigami.Units.toolTipDelay
                            onClicked: {
                                root.close();
                                const targetDir = root.wallpaperDir || (Quickshell.env("HOME") + "/Pictures/Wallpapers");
                                Quickshell.execDetached(["python3", Quickshell.env("HOME") + "/.config/hypr/scripts/bwm-launch-app.py",
                                    JSON.stringify({command: ["xdg-open", targetDir]})]);
                            }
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

                // Cuadrícula de miniaturas 16:9 al estilo KCM Wallpaper de KDE Plasma 6
                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.margins: Kirigami.Units.smallSpacing

                    GridView {
                        id: grid
                        anchors.fill: parent
                        clip: true
                        readonly property int cols: Math.max(2, Math.floor(width / 210))
                        onColsChanged: root.columns = cols
                        Component.onCompleted: root.columns = cols
                        cellWidth: Math.floor(width / cols)
                        cellHeight: Math.round(cellWidth * 9 / 16) + Kirigami.Units.gridUnit * 1.8
                        model: root.filteredItems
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
                            readonly property bool isActive: modelData.path === root.activePath
                            readonly property bool isHovered: mouseArea.containsMouse

                            // Fondo nativo de selección/hover del estilo de Plasma activo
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
                                spacing: 4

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
                                            source: cell.modelData.isVideo ? "video-x-generic" : "view-preview"
                                            visible: thumbImg.status !== Image.Ready
                                            opacity: 0.6
                                        }

                                        Image {
                                            id: thumbImg
                                            anchors.fill: parent
                                            anchors.margins: cell.isActive ? 2 : 1
                                            source: cell.modelData.thumb ? ("file://" + cell.modelData.thumb) : ""
                                            sourceSize.width: 320
                                            sourceSize.height: 180
                                            fillMode: Image.PreserveAspectCrop
                                            asynchronous: true
                                            cache: true
                                        }

                                        // Insignia discreta para fondos de vídeo
                                        Rectangle {
                                            visible: cell.modelData.isVideo
                                            anchors.left: parent.left
                                            anchors.top: parent.top
                                            anchors.margins: 6
                                            width: 24
                                            height: 24
                                            radius: 4
                                            color: Qt.rgba(0, 0, 0, 0.65)
                                            Kirigami.Icon {
                                                anchors.centerIn: parent
                                                width: 16
                                                height: 16
                                                source: "media-playback-start"
                                                color: "#ffffff"
                                            }
                                        }

                                        // Insignia de fondo activo (como Plasma KCM)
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
                                    font.bold: cell.isActive
                                    maximumLineCount: 1
                                }
                            }

                            MouseArea {
                                id: mouseArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: mouse => {
                                    root.selectedIndex = cell.index;
                                    const keepOpen = (mouse.modifiers & Qt.ShiftModifier) !== 0;
                                    root.applyWallpaper(cell.modelData.path, keepOpen);
                                }
                            }
                        }
                    }

                    PlasmaExtras.PlaceholderMessage {
                        anchors.centerIn: parent
                        width: parent.width - Kirigami.Units.largeSpacing * 4
                        visible: !root.loading && root.filteredItems.length === 0
                        iconName: "preferences-desktop-wallpaper"
                        text: root.searchQuery.length > 0
                            ? "Sin coincidencias para «" + root.searchQuery + "»"
                            : "No hay fondos en ~/Pictures/Wallpapers"
                    }

                    PC3.BusyIndicator {
                        anchors.centerIn: parent
                        running: root.loading && root.filteredItems.length === 0
                        visible: running
                    }
                }
            }
        }
    }
}
