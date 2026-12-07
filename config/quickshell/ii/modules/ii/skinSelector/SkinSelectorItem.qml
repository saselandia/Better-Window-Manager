import qs.services
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.common.functions
import QtQuick
import QtQuick.Layouts
import Qt5Compat.GraphicalEffects

MouseArea {
    id: root

    required property var skinData
    required property int skinIndex
    property bool isSelected: false
    property bool isActive: false

    signal hovered()
    signal activated()

    readonly property bool highlighted: isSelected || containsMouse
    readonly property string previewPath: skinData?.preview ?? ""
    readonly property bool hasPreview: previewPath.length > 0

    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onEntered: root.hovered()
    onClicked: root.activated()

    Rectangle {
        id: card
        anchors {
            fill: parent
            margins: 6
        }
        radius: Appearance.rounding.normal
        border.width: 1
        border.color: root.highlighted
            ? "transparent"
            : (root.isActive
                ? ColorUtils.transparentize(Appearance.colors.colPrimary, 0.55)
                : Appearance.colors.colLayer0Border)
        color: root.highlighted
            ? Appearance.colors.colPrimary
            : (root.isActive
                ? Appearance.colors.colSecondaryContainer
                : Appearance.colors.colLayer1)
        scale: root.pressed ? 0.985 : 1.0

        Behavior on color {
            animation: Appearance.animation.elementMoveFast.colorAnimation.createObject(this)
        }
        Behavior on border.color {
            animation: Appearance.animation.elementMoveFast.colorAnimation.createObject(this)
        }
        Behavior on scale {
            animation: Appearance.animation.elementMoveFast.numberAnimation.createObject(this)
        }

        ColumnLayout {
            anchors {
                fill: parent
                margins: 7
            }
            spacing: 7

            // Vista previa 16:9 con sombra y recorte suave
            Item {
                id: previewBox
                Layout.fillWidth: true
                Layout.fillHeight: true

                Loader {
                    active: previewImage.status === Image.Ready
                    anchors.fill: previewImage
                    sourceComponent: StyledRectangularShadow {
                        target: previewImage
                        anchors.fill: undefined
                        radius: Appearance.rounding.small
                    }
                }

                Rectangle {
                    anchors.fill: parent
                    radius: Appearance.rounding.small
                    color: Appearance.colors.colLayer2
                    visible: !root.hasPreview || previewImage.status !== Image.Ready

                    MaterialSymbol {
                        anchors.centerIn: parent
                        text: "palette"
                        iconSize: 30
                        color: Appearance.colors.colSubtext
                    }
                }

                Image {
                    id: previewImage
                    anchors.fill: parent
                    visible: root.hasPreview
                    source: root.hasPreview ? ("file://" + root.previewPath) : ""
                    asynchronous: true
                    cache: false
                    smooth: true
                    fillMode: Image.PreserveAspectCrop
                    sourceSize.width: 560
                    sourceSize.height: 315

                    layer.enabled: true
                    layer.effect: OpacityMask {
                        maskSource: Rectangle {
                            width: previewBox.width
                            height: previewBox.height
                            radius: Appearance.rounding.small
                        }
                    }
                }

                // Insignia discreta de atajo numérico al pasar o seleccionar
                Rectangle {
                    visible: root.highlighted && root.skinIndex < 9
                    anchors {
                        top: parent.top
                        left: parent.left
                        margins: 6
                    }
                    implicitWidth: 20
                    implicitHeight: 20
                    radius: height / 2
                    color: ColorUtils.transparentize(Appearance.colors.colLayer0, 0.22)

                    StyledText {
                        anchors.centerIn: parent
                        text: String(root.skinIndex + 1)
                        font {
                            pixelSize: Appearance.font.pixelSize.smallest
                            weight: Font.Medium
                        }
                        color: Appearance.colors.colOnLayer0
                    }
                }

                // Insignia de skin activa
                Rectangle {
                    visible: root.isActive
                    anchors {
                        top: parent.top
                        right: parent.right
                        margins: 6
                    }
                    implicitHeight: 22
                    implicitWidth: activeRow.implicitWidth + 14
                    radius: height / 2
                    color: ColorUtils.transparentize(Appearance.colors.colLayer0, 0.16)
                    border.width: 1
                    border.color: ColorUtils.transparentize(Appearance.colors.colPrimary, 0.45)

                    RowLayout {
                        id: activeRow
                        anchors.centerIn: parent
                        spacing: 3

                        MaterialSymbol {
                            text: "check_circle"
                            fill: 1
                            iconSize: 13
                            color: Appearance.colors.colPrimary
                        }
                        StyledText {
                            text: Translation.tr("Activa")
                            font {
                                pixelSize: Appearance.font.pixelSize.smallest
                                weight: Font.Medium
                            }
                            color: Appearance.colors.colOnLayer0
                        }
                    }
                }
            }

            // Pie minimalista: nombre de la skin
            StyledText {
                Layout.fillWidth: true
                Layout.leftMargin: 6
                Layout.rightMargin: 6
                Layout.bottomMargin: 2
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                text: root.skinData?.name ?? root.skinData?.id ?? ""
                font {
                    pixelSize: Appearance.font.pixelSize.smallie
                    weight: Font.Medium
                }
                color: root.highlighted
                    ? Appearance.colors.colOnPrimary
                    : (root.isActive
                        ? Appearance.colors.colOnSecondaryContainer
                        : Appearance.colors.colOnLayer0)

                Behavior on color {
                    animation: Appearance.animation.elementMoveFast.colorAnimation.createObject(this)
                }
            }
        }
    }
}
