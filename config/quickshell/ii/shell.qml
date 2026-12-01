//@ pragma UseQApplication
//@ pragma Env QS_NO_RELOAD_POPUP=1
//@ pragma Env QT_QUICK_CONTROLS_STYLE=Basic
//@ pragma Env QT_QUICK_FLICKABLE_WHEEL_DECELERATION=10000

// Remove two slashes below and adjust the value to change the UI scale
////@ pragma Env QT_SCALE_FACTOR=1

import "modules/common"
import "services"
import "panelFamilies"
import qs.modules.ii.bar.omarchy

import QtQuick
import QtQuick.Window
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland

ShellRoot {
    id: root
    property bool panelsEnabled: true

    // Shared adapters outlive panel/skin loaders. Settings windows do not
    // instantiate this coordinator; the existing main shell owns it once.
    SharedSettingsRuntime {
        ready: Config.ready && !Config.blockWrites
        workspaceCount: Config.options.bar.workspaces.shown
        skin: Config.options.appearance.bwmTheme
        dispatcherCommand: ["python3", (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config")
            + "/hypr/scripts/bwm_settings_hooks.py", "shared"]
    }

    // Cambiar de skin conserva el proceso, los servicios y sus cachés. Sólo se recrean paneles.
    Timer {
        id: skinReloadTimer
        interval: 40
        onTriggered: {
            skinPrepareSafetyTimer.stop()
            MaterialThemeLoader.reapplyTheme()
            OmarchyPlugins.reload()
            root.panelsEnabled = true
        }
    }

    // Seguridad: si una transición se interrumpe tras prepare(), nunca dejar paneles ocultos.
    Timer {
        id: skinPrepareSafetyTimer
        interval: 10000
        onTriggered: {
            if (!root.panelsEnabled) {
                Config.reload()
                MaterialThemeLoader.reapplyTheme()
                OmarchyPlugins.reload()
                root.panelsEnabled = true
            }
        }
    }

    IpcHandler {
        target: "bwmSkin"
        function prepare(): void {
            skinReloadTimer.stop()
            root.panelsEnabled = false
            skinPrepareSafetyTimer.restart()
        }
        function reload(): void {
            Config.reload()
            if (root.panelsEnabled) {
                MaterialThemeLoader.reapplyTheme()
                OmarchyPlugins.reload()
            } else {
                skinReloadTimer.restart()
            }
        }
    }

    // Stuff for every panel family
    ReloadPopup {}

    Component.onCompleted: {
        MaterialThemeLoader.reapplyTheme()
        Hyprsunset.load()
        FirstRunExperience.load()
        ConflictKiller.load()
        Cliphist.refresh()
        Wallpapers.load()
        Updates.load()
        OmarchyPlugins.reload()
    }


    // Panel families
    property list<string> families: ["ii", "waffle"]
    function cyclePanelFamily() {
        const currentIndex = families.indexOf(Config.options.panelFamily)
        const nextIndex = (currentIndex + 1) % families.length
        Config.options.panelFamily = families[nextIndex]
    }

    component PanelFamilyLoader: LazyLoader {
        required property string identifier
        property bool extraCondition: true
        active: root.panelsEnabled && Config.ready && Config.options.panelFamily === identifier && extraCondition
    }
    
    PanelFamilyLoader {
        identifier: "ii"
        component: IllogicalImpulseFamily {}
    }

    PanelFamilyLoader {
        identifier: "waffle"
        component: WaffleFamily {}
    }


    // Shortcuts
    IpcHandler {
        target: "panelFamily"

        function cycle(): void {
            root.cyclePanelFamily()
        }
    }

    GlobalShortcut {
        name: "panelFamilyCycle"
        description: "Cycles panel family"

        onPressed: root.cyclePanelFamily()
    }
}

