import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland

import qs.services
import qs.modules.common
import qs.modules.common.functions

// Breeze-style thumbnail grid themed dynamically for non-Plasma skins
// (default/Material You, Retro/Omarchy themes, and any future Appearance-based skin).
PanelWindow {
    id: tabBox
    required property var controller
    property rect screenGeometry: Qt.rect(0, 0, screen?.width ?? 1920, screen?.height ?? 1080)

    visible: controller.isOpen
    screen: controller.focusedScreen
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    exclusiveZone: 0

    anchors {
        top: true
        bottom: true
        left: true
        right: true
    }

    WlrLayershell.namespace: "quickshell:altTab"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: controller.isOpen ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    BackgroundEffect.blurRegion: Region {
        item: tabBox.visible ? frame : null
    }

    // Scrim behind the dialog; outside clicks cancel the switcher
    Rectangle {
        anchors.fill: parent
        color: ColorUtils.applyAlpha(Appearance.m3colors.m3scrim, Appearance.isRetro ? 0.25 : 0.30)
        opacity: tabBox.visible ? 1.0 : 0.0

        Behavior on opacity {
            NumberAnimation { duration: 120; easing.type: Easing.OutQuad }
        }

        MouseArea {
            anchors.fill: parent
            onClicked: tabBox.controller.cancel()
        }
    }

    // Main dialog frame adapted to the active skin & theme
    Rectangle {
        id: frame
        anchors.centerIn: parent
        readonly property int framePadding: 14
        width: dialogMainItem.width + framePadding * 2
        height: dialogMainItem.height + framePadding * 2
        radius: Appearance.rounding.large
        color: ColorUtils.applyAlpha(Appearance.colors.colLayer0Base, Appearance.isRetro ? 0.96 : 0.94)
        border.color: Appearance.colors.colLayer0Border
        border.width: Appearance.isRetro ? 2 : 1

        MouseArea {
            anchors.fill: parent
            // Absorb clicks inside the dialog frame so they do not cancel the switcher
        }
    }

    FocusScope {
        id: dialogMainItem
        anchors.centerIn: parent
        focus: true

        property int maxWidth: Math.round(tabBox.screenGeometry.width * 0.9)
        property int maxHeight: Math.round(tabBox.screenGeometry.height * 0.7)
        property real screenFactor: Math.max(0.5, tabBox.screenGeometry.width / Math.max(1, tabBox.screenGeometry.height))
        property int maxGridColumnsByWidth: Math.max(1, Math.floor(maxWidth / Math.max(1, thumbnailGridView.cellWidth)))

        property int gridColumns: {
            const count = thumbnailGridView.count;
            if (count <= 1) return 1;
            const c = Math.max(1, Math.min(count, maxGridColumnsByWidth));
            const residue = count % c;
            if (residue === 0) return c;
            return columnCountRecursion(c, c, c - residue);
        }

        property int gridRows: Math.max(1, Math.ceil(thumbnailGridView.count / Math.max(1, gridColumns)))
        property int optimalWidth: thumbnailGridView.cellWidth * gridColumns
        property int optimalHeight: thumbnailGridView.cellHeight * gridRows
        width: Math.min(Math.max(thumbnailGridView.cellWidth, optimalWidth), maxWidth)
        height: Math.min(Math.max(thumbnailGridView.cellHeight, optimalHeight), maxHeight)
        clip: true

        function columnCountRecursion(prevC, prevBestC, prevDiff) {
            const c = prevC - 1;
            if (c < 1) return prevBestC;
            if (prevC * prevC <= thumbnailGridView.count + prevDiff ||
                    maxHeight < Math.ceil(thumbnailGridView.count / c) * thumbnailGridView.cellHeight) {
                return prevBestC;
            }
            const residue = thumbnailGridView.count % c;
            if (residue === 0) return c;
            const diff = c - residue;
            if (diff < prevDiff) {
                return columnCountRecursion(c, c, diff);
            }
            return columnCountRecursion(c, prevBestC, diff);
        }

        GridView {
            id: thumbnailGridView
            anchors.fill: parent
            focus: true
            model: tabBox.controller.windowList
            currentIndex: tabBox.controller.selectedIndex

            readonly property int gridUnit: 18
            readonly property int iconSize: 64
            readonly property int captionRowHeight: gridUnit * 2
            readonly property int columnSpacing: Math.round(gridUnit * 0.75)
            readonly property int cellMargin: 8
            readonly property int thumbnailWidth: gridUnit * 16
            readonly property int thumbnailHeight: Math.round(thumbnailWidth * (1.0 / dialogMainItem.screenFactor))

            cellWidth: cellMargin * 2 + thumbnailWidth
            cellHeight: cellMargin * 2 + captionRowHeight + thumbnailHeight

            keyNavigationWraps: true
            highlightMoveDuration: 0

            Connections {
                target: tabBox.controller
                function onSelectedIndexChanged() {
                    if (thumbnailGridView.currentIndex !== tabBox.controller.selectedIndex) {
                        thumbnailGridView.currentIndex = tabBox.controller.selectedIndex;
                    }
                }
            }

            onCurrentIndexChanged: {
                if (currentIndex >= 0 && tabBox.controller.selectedIndex !== currentIndex) {
                    tabBox.controller.selectedIndex = currentIndex;
                }
            }

            highlight: Rectangle {
                radius: Appearance.rounding.normal
                color: ColorUtils.applyAlpha(Appearance.colors.colPrimaryContainer, Appearance.isRetro ? 0.55 : 0.72)
                border.color: Appearance.m3colors.m3primary
                border.width: 2
            }

            delegate: MouseArea {
                id: thumbnailGridItem
                required property var modelData
                required property int index

                readonly property bool isSelected: index === tabBox.controller.selectedIndex
                readonly property bool isMinimized: (modelData.workspace?.name === "special:minimized")
                    || ((modelData.workspace?.id ?? 0) === 99)
                readonly property string workspaceLabel: {
                    if (isMinimized) return "Min";
                    const name = String(modelData.workspace?.name ?? "");
                    if (name.startsWith("special:")) return name.slice(8) || "S";
                    if (name.length > 0) return name;
                    return String(modelData.workspace?.id ?? "1");
                }

                width: thumbnailGridView.cellWidth
                height: thumbnailGridView.cellHeight
                focus: GridView.isCurrentItem
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor

                Accessible.name: modelData.title
                Accessible.role: Accessible.ListItem

                onClicked: tabBox.controller.selectWindow(index)

                // Subtle hover feedback on non-selected cells
                Rectangle {
                    anchors.fill: parent
                    z: -1
                    radius: Appearance.rounding.normal
                    color: ColorUtils.applyAlpha(Appearance.colors.colLayer1Hover, 0.45)
                    border.color: ColorUtils.applyAlpha(Appearance.colors.colLayer0Border, 0.5)
                    border.width: 1
                    visible: thumbnailGridItem.containsMouse && !thumbnailGridItem.isSelected
                }

                ColumnLayout {
                    id: columnLayout
                    z: 0
                    spacing: thumbnailGridView.columnSpacing
                    anchors.fill: parent
                    anchors.margins: thumbnailGridView.cellMargin * 2

                    Item {
                        id: thumbBox
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        readonly property bool canCapture: tabBox.visible && !thumbnailGridItem.isMinimized && (modelData.toplevel != null)

                        Rectangle {
                            anchors.fill: parent
                            radius: Appearance.rounding.small
                            color: ColorUtils.applyAlpha(Appearance.colors.colLayer1Base, 0.45)
                            border.color: ColorUtils.applyAlpha(Appearance.colors.colLayer0Border, Appearance.isRetro ? 0.45 : 0.25)
                            border.width: 1
                        }

                        ScreencopyView {
                            anchors.fill: parent
                            captureSource: thumbBox.canCapture ? modelData.toplevel : null
                            live: thumbBox.canCapture
                            paintCursor: false
                            visible: thumbBox.canCapture
                        }

                        // Large app icon anchored at bottom-center of thumbnail (Breeze style)
                        Image {
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.verticalCenter: parent.bottom
                            anchors.verticalCenterOffset: Math.round(-thumbnailGridView.iconSize / 4)
                            width: thumbnailGridView.iconSize
                            height: thumbnailGridView.iconSize
                            sourceSize: Qt.size(thumbnailGridView.iconSize, thumbnailGridView.iconSize)
                            fillMode: Image.PreserveAspectFit
                            source: Quickshell.iconPath(AppSearch.guessIcon(modelData.class), "image-missing")
                        }

                        // Workspace badge (tiling WMs show windows across all workspaces)
                        Rectangle {
                            id: wsBadge
                            anchors {
                                left: parent.left
                                top: parent.top
                                leftMargin: -Math.round(thumbnailGridView.cellMargin * 0.5)
                                topMargin: -Math.round(thumbnailGridView.cellMargin * 0.5)
                            }
                            height: 22
                            width: Math.max(22, wsLabel.implicitWidth + 12)
                            radius: Appearance.rounding.verysmall
                            color: thumbnailGridItem.isSelected
                                ? Appearance.m3colors.m3primary
                                : ColorUtils.applyAlpha(Appearance.colors.colLayer2Base, 0.92)
                            border.color: Appearance.isRetro ? Appearance.m3colors.m3primary : ColorUtils.applyAlpha(Appearance.colors.colLayer0Border, 0.6)
                            border.width: 1

                            Text {
                                id: wsLabel
                                anchors.centerIn: parent
                                text: thumbnailGridItem.workspaceLabel
                                font.family: Appearance.font.family.numbers
                                font.pixelSize: Appearance.font.pixelSize.smallest
                                font.weight: Font.Bold
                                color: thumbnailGridItem.isSelected
                                    ? Appearance.m3colors.m3onPrimary
                                    : Appearance.m3colors.m3onSurface
                            }
                        }

                        // Close window button (top-right, shown on hover or selection like Breeze)
                        Rectangle {
                            id: closeButton
                            anchors {
                                right: parent.right
                                top: parent.top
                                rightMargin: -Math.round(thumbnailGridView.cellMargin * 0.5)
                                topMargin: -Math.round(thumbnailGridView.cellMargin * 0.5)
                            }
                            width: 24
                            height: 24
                            radius: Appearance.rounding.full
                            visible: thumbnailGridItem.containsMouse
                                || closeMouse.containsMouse
                                || thumbnailGridItem.isSelected
                            color: closeMouse.containsMouse
                                ? Appearance.m3colors.m3error
                                : ColorUtils.applyAlpha(Appearance.colors.colLayer2Base, 0.92)
                            border.color: closeMouse.containsMouse
                                ? Appearance.m3colors.m3error
                                : ColorUtils.applyAlpha(Appearance.colors.colLayer0Border, 0.6)
                            border.width: 1

                            Text {
                                anchors.centerIn: parent
                                text: "×"
                                font.family: Appearance.font.family.main
                                font.pixelSize: 15
                                font.weight: Font.Bold
                                color: closeMouse.containsMouse
                                    ? Appearance.m3colors.m3onError
                                    : Appearance.m3colors.m3onSurface
                            }

                            MouseArea {
                                id: closeMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: mouse => {
                                    mouse.accepted = true;
                                    tabBox.controller.closeWindow(modelData.address);
                                }
                            }
                        }
                    }

                    Text {
                        Layout.fillWidth: true
                        text: modelData.title || modelData.class || ""
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        font.family: Appearance.font.family.main
                        font.pixelSize: Appearance.font.pixelSize.small
                        font.weight: thumbnailGridItem.isSelected ? Font.DemiBold : Font.Normal
                        color: thumbnailGridItem.isSelected
                            ? Appearance.m3colors.m3onPrimaryContainer
                            : Appearance.m3colors.m3onSurface
                    }
                }
            }
        }

        Keys.onPressed: event => {
            if (event.key === Qt.Key_Escape) {
                tabBox.controller.cancel();
                event.accepted = true;
                return;
            }
            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                tabBox.controller.selectAndClose();
                event.accepted = true;
                return;
            }
            if (event.key === Qt.Key_Left) {
                thumbnailGridView.moveCurrentIndexLeft();
            } else if (event.key === Qt.Key_Right) {
                thumbnailGridView.moveCurrentIndexRight();
            } else if (event.key === Qt.Key_Up) {
                thumbnailGridView.moveCurrentIndexUp();
            } else if (event.key === Qt.Key_Down) {
                thumbnailGridView.moveCurrentIndexDown();
            } else {
                return;
            }
            event.accepted = true;
        }
    }
}
