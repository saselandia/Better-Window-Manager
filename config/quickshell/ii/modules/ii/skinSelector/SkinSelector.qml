import qs
import qs.services
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.common.functions
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland

/**
 * Selector minimalista de estilos (skins) de BWM para la skin default (end-4),
 * en lenguaje Material 3 Expressive (anclado arriba como WallpaperSelector, Alt+W).
 *
 * IPC: quickshell -c ii ipc call skinSelector toggle|open|close
 */
Scope {
    id: root

    property string screenName: ""

    function openSkinSelector() {
        root.screenName = Hyprland.focusedMonitor?.name ?? "";
        GlobalStates.skinSelectorOpen = true;
    }

    function closeSkinSelector() {
        GlobalStates.skinSelectorOpen = false;
    }

    function toggleSkinSelector() {
        if (GlobalStates.skinSelectorOpen) {
            root.closeSkinSelector();
        } else {
            root.openSkinSelector();
        }
    }

    Loader {
        id: skinSelectorLoader
        active: GlobalStates.skinSelectorOpen

        sourceComponent: PanelWindow {
            id: panelWindow
            screen: Quickshell.screens.find(s => s.name === root.screenName) ?? Quickshell.screens[0]

            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.namespace: "quickshell:skinSelector"
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
            color: "transparent"

            anchors.top: true
            margins {
                top: Config?.options.bar.vertical
                    ? Appearance.sizes.hyprlandGapsOut
                    : Appearance.sizes.barHeight + Appearance.sizes.hyprlandGapsOut
            }

            mask: Region {
                item: content
            }

            implicitWidth: content.implicitWidth
            implicitHeight: content.implicitHeight

            Component.onCompleted: {
                GlobalFocusGrab.addDismissable(panelWindow);
            }
            Component.onDestruction: {
                GlobalFocusGrab.removeDismissable(panelWindow);
            }
            Connections {
                target: GlobalFocusGrab
                function onDismissed() {
                    GlobalStates.skinSelectorOpen = false;
                }
            }

            SkinSelectorContent {
                id: content
                anchors.fill: parent
                onCloseRequested: GlobalStates.skinSelectorOpen = false
            }
        }
    }

    IpcHandler {
        target: "skinSelector"

        function toggle(): void {
            root.toggleSkinSelector();
        }

        function open(): void {
            root.openSkinSelector();
        }

        function close(): void {
            root.closeSkinSelector();
        }
    }

    GlobalShortcut {
        name: "skinSelectorToggle"
        description: "Toggle skin selector"
        onPressed: {
            root.toggleSkinSelector();
        }
    }
}
