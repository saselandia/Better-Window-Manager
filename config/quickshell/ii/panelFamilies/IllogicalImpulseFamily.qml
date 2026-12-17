import QtQuick
import Quickshell
import Quickshell.Io

import qs.modules.common
import qs.modules.common.functions
import qs.services
import qs.modules.ii.background
import qs.modules.ii.bar
import qs.modules.ii.cheatsheet
import qs.modules.ii.dock
import qs.modules.ii.lock
import qs.modules.ii.mediaControls
import qs.modules.ii.notificationPopup
import qs.modules.ii.onScreenDisplay
import qs.modules.ii.onScreenKeyboard
import qs.modules.ii.overview
import qs.modules.ii.polkit
import qs.modules.ii.omarchyPolkit
import qs.modules.ii.omarchyBackground
// Named import: omarchyDock also has a Dock.qml, which would otherwise shadow end-4's Dock below
import qs.modules.ii.omarchyDock as OmarchyDockModule
import qs.modules.ii.regionSelector
import qs.modules.ii.screenCorners
import qs.modules.ii.screenTranslator
import qs.modules.ii.sessionScreen
import qs.modules.ii.sidebarLeft
import qs.modules.ii.sidebarRight
import qs.modules.ii.overlay
import qs.modules.ii.verticalBar
import qs.modules.ii.wallpaperSelector
import qs.modules.ii.skinSelector
import qs.modules.ii.altTab
import qs.modules.ii.omarchyMenu
import qs.modules.ii.idle
import qs.modules.ii.screenshotPreview
import qs.omarchyShell

Scope {
    id: familyRoot
    // R4–T9: while native bwm-plasma-host (--session) is running, it owns the Plasma panel,
    // Kickoff, System Tray, Notifications, Overview and DesktopEditMode. If it is stopped or
    // disabled (bar.plasma.nativeHost=false), Breeze falls back to BWM's common Bar and NotificationPopup.
    property bool _nativeHostReady: false
    readonly property bool nativePlasmaHost: Appearance.isPlasma && (_nativeHostReady || Notifications.nativePlasmaHostActive) && (Config.options?.bar?.plasma?.nativeHost ?? true)
    readonly property bool _plasmaHostConfigured: Appearance.isPlasma && (Config.options?.bar?.plasma?.nativeHost ?? true)
    readonly property bool _suppressPlasmaFallback: _plasmaHostConfigured && (nativePlasmaHost || !nativeHostProbe.probed)
    readonly property string _nativeHostHelper: FileUtils.trimFileProtocol(Quickshell.shellPath("../..")) + "/hypr/skins/plasma/scripts/plasma-host.py"
    Process {
        id: nativeHostProbe
        command: ["python3", familyRoot._nativeHostHelper, "ready"]
        property bool receivedResult: false
        property bool probed: false
        function check() {
            if (running) return;
            // FailedToStart may only emit runningChanged(false), without ever
            // announcing true. Clear the previous result before requesting start.
            receivedResult = false;
            running = true;
        }
        onExited: exitCode => {
            receivedResult = true;
            probed = true;
            const ready = (exitCode === 0);
            familyRoot._nativeHostReady = ready;
            Notifications.updateNativeHostReady(ready);
        }
        onRunningChanged: {
            if (running) receivedResult = false;
            else if (!receivedResult) {
                probed = true;
                familyRoot._nativeHostReady = false;
                Notifications.updateNativeHostReady(false);
            }
        }
    }
    Timer {
        interval: 1500
        repeat: true
        running: Appearance.isPlasma
        triggeredOnStart: true
        onTriggered: nativeHostProbe.check()
    }

    // Retro: Omarchy's own bar, inside omarchy-shell's host (omarchyShell/), with its panels and plugins.
    // Breeze uses bwm-plasma-host natively and falls back to BWM's common Bar if the host is not ready.
    PanelLoader { extraCondition: Config.ready && !Config.options.bar.vertical && !Appearance.isRetro && (!Appearance.isPlasma || !familyRoot._suppressPlasmaFallback); component: Bar {} }
    PanelLoader { extraCondition: Appearance.isRetro; component: OmarchyShell {} }
    // Fondo pintado por el shell, como en el original: el de end-4 en default (end-4) y el de
    // Omarchy (con su transición) en Retro; Breeze sigue con swww salvo background.enable
    PanelLoader { extraCondition: Config.ready && ((!Appearance.isRetro && !Appearance.isPlasma) || (Appearance.isPlasma && !familyRoot._suppressPlasmaFallback && Boolean(Config.options.background?.enable))); component: Background {} }
    PanelLoader { extraCondition: Appearance.isRetro; component: OmarchyBackground {} }
    PanelLoader { extraCondition: !Appearance.isRetro; component: Cheatsheet {} }
    // BWM's dock; Retro has Omarchy's instead (dock.omarchy), never both
    PanelLoader { extraCondition: Config.options.dock.enable && !Appearance.isRetro; component: Dock {} }
    PanelLoader { component: Lock {} }
    PanelLoader { component: MediaControls {} }
    PanelLoader { extraCondition: Config.ready && !Appearance.isRetro && (!Appearance.isPlasma || !familyRoot._suppressPlasmaFallback); component: NotificationPopup {} }
    PanelLoader { component: OnScreenDisplay {} }
    PanelLoader { component: OnScreenKeyboard {} }
    PanelLoader { component: Overlay {} }
    PanelLoader { component: Overview {} }
    PanelLoader { extraCondition: !Appearance.isRetro && !Appearance.isPlasma; component: Polkit {} }
    // Retro: Omarchy's polkit dialog (BWM's agent in services/PolkitService.qml is off there)
    PanelLoader { extraCondition: Config.ready && Appearance.isRetro; component: OmarchyPolkit {} }
    // Retro: Omarchy's dock, on workspaces without tiled windows (modules/ii/omarchyDock); optional,
    // Settings → Interface → Dock
    PanelLoader { extraCondition: Config.ready && Appearance.isRetro && Config.options.dock.omarchy; component: OmarchyDockModule.OmarchyDock {} }
    PanelLoader { component: RegionSelector {} }
    PanelLoader { extraCondition: Appearance.isRetro; component: OmarchyScreenshotPreview {} }
    // Retro's notification daemon runs in its own light host (omarchyNotificationsHost.qml) so
    // leaving Retro never needs to restart the main Quickshell process.
    PanelLoader { component: ScreenCorners {} }
    PanelLoader { component: ScreenTranslator {} }
    PanelLoader { extraCondition: !Appearance.isPlasma; component: SessionScreen {} }
    PanelLoader { extraCondition: Appearance.isPlasma; source: extraCondition ? Qt.resolvedUrl("../modules/plasma/session/SessionScreen.qml") : "" }
    PanelLoader { component: SidebarLeft {} }
    PanelLoader { component: SidebarRight {} }
    PanelLoader { extraCondition: Config.ready && Config.options.bar.vertical && !Appearance.isRetro && !Appearance.isPlasma; component: VerticalBar {} }
    PanelLoader { component: WallpaperSelector {} }
    PanelLoader { extraCondition: !Appearance.isRetro && !Appearance.isPlasma; component: SkinSelector {} }
    PanelLoader { component: AltTab {} }
    PanelLoader { component: OmarchyMenu {} }
    PanelLoader { component: BwmIdle {} }
    PanelLoader { extraCondition: Appearance.isPlasma; source: extraCondition ? Qt.resolvedUrl("../modules/plasma/runtime/NativeThemeEffects.qml") : "" }
    // F9: menús contextuales de ventana de Plasma (Alt+F3 y barra de título de breezebars)
    PanelLoader { extraCondition: Appearance.isPlasma; source: extraCondition ? Qt.resolvedUrl("../modules/plasma/menus/MenuHost.qml") : "" }
    // Selectores rápidos nativos estilo KDE Plasma 6 (Alt+T, Alt+W, Alt+R)
    PanelLoader { extraCondition: Appearance.isPlasma; source: extraCondition ? Qt.resolvedUrl("../modules/plasma/skinPicker/SkinPicker.qml") : "" }
    PanelLoader { extraCondition: Appearance.isPlasma; source: extraCondition ? Qt.resolvedUrl("../modules/plasma/wallpaperPicker/WallpaperPicker.qml") : "" }
    PanelLoader { extraCondition: Appearance.isPlasma; source: extraCondition ? Qt.resolvedUrl("../modules/plasma/themePicker/GlobalThemePicker.qml") : "" }
    // F10: KSvg outline and KWin-format custom tiling editor, Breeze only.
    PanelLoader { extraCondition: Appearance.isPlasma; source: extraCondition ? Qt.resolvedUrl("../modules/plasma/tiling/Outline.qml") : "" }
    PanelLoader { extraCondition: Appearance.isPlasma; source: extraCondition ? Qt.resolvedUrl("../modules/plasma/tiling/TileEditor.qml") : "" }
}
