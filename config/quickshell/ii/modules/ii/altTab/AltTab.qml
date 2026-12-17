import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland

import qs.services
import qs.modules.common

Scope {
    id: root

    property bool isOpen: false
    property bool submapActive: false
    property var windowList: []
    property int selectedIndex: 0
    property var focusedScreen: Quickshell.screens.find(s => s.name === Hyprland.focusedMonitor?.name) ?? Quickshell.screens[0]

    function enterSubmap() {
        if (root.submapActive) return;
        root.submapActive = true;
        Hyprland.dispatch('hl.dsp.submap("bwm-alttab")');
    }

    function exitSubmap() {
        if (!root.submapActive) return;
        root.submapActive = false;
        Hyprland.dispatch('hl.dsp.submap("reset")');
    }

    Component.onDestruction: root.exitSubmap()

    Connections {
        target: Hyprland
        function onFocusedMonitorChanged() {
            root.focusedScreen = Quickshell.screens.find(s => s.name === Hyprland.focusedMonitor?.name) ?? Quickshell.screens[0];
        }
    }

    // Monitor a nivel de hardware que detecta en milisegundos cuando se suelta Alt
    Process {
        id: altMonitor
        command: ["/home/sasel/.config/hypr/scripts/alt-release-monitor.py"]
        onExited: (exitCode, exitStatus) => {
            console.log("[AltTab] altMonitor detected Alt release, isOpen:", root.isOpen);
            root.selectAndClose();
        }
    }

    function findToplevel(address, title, appClass) {
        var toplevels = ToplevelManager.toplevels.values || [];
        var cleanAddr = address ? address.toLowerCase().replace(/^0x/, "") : "";

        // 1. Coincidencia por dirección de Hyprland
        if (cleanAddr.length > 0) {
            for (var i = 0; i < toplevels.length; i++) {
                var top = toplevels[i];
                if (!top) continue;
                var topAddr = (top.HyprlandToplevel?.address || "").toLowerCase().replace(/^0x/, "");
                if (topAddr === cleanAddr) return top;
            }
        }

        // 2. Coincidencia por título exacto
        if (title && title.length > 0) {
            for (var j = 0; j < toplevels.length; j++) {
                var top2 = toplevels[j];
                if (top2 && top2.title === title) return top2;
            }
        }

        // 3. Coincidencia por appId / clase
        if (appClass && appClass.length > 0) {
            var lowerClass = appClass.toLowerCase();
            for (var k = 0; k < toplevels.length; k++) {
                var top3 = toplevels[k];
                if (top3 && top3.appId && top3.appId.toLowerCase() === lowerClass) return top3;
            }
        }

        return null;
    }

    property string appFilter: ""   // non-empty: only windows of this class (Alt+` mode)
    property bool appFilterFromActive: false // Alt+`: take the class of the focused window

    // The switcher opens from a fresh `hyprctl clients/monitors` snapshot. HyprlandData drops
    // refreshes that arrive while one is running, so its focus history (the MRU order) was
    // often stale: a single Alt+Tab then selected the wrong window or the current one.
    property bool opening: false
    property int pendingSteps: 0      // Tab / Shift+Tab presses received while opening
    property bool releasedEarly: false // Alt released before the snapshot arrived (quick tap)

    function getVisibleWindows(clients, monitors) {
        const activeWorkspaceIds = (monitors || []).map(m => m.activeWorkspace?.id)
            .concat((monitors || []).map(m => m.specialWorkspace?.id));
        if (root.appFilterFromActive) {
            root.appFilter = (clients || []).find(w => w.focusHistoryID === 0)?.class ?? "";
            root.appFilterFromActive = false;
        }
        var visible = [];
        for (var i = 0; i < clients.length; i++) {
            var c = clients[i];
            const hasClass = !!(c && c.class && c.class.length > 0);
            const hasTitle = !!(c && ((c.title && c.title.length > 0) || (c.initialTitle && c.initialTitle.length > 0)));
            if (!c || (!hasClass && !hasTitle)) continue;
            if (c.mapped === false || c.hidden === true) continue;
            // Minimized windows wait on special:minimized (toggle-minimize.py; 99 in older versions)
            const minimizedClient = c.workspace?.name === "special:minimized" || c.workspace?.id === 99;
            if (!c.workspace || (c.workspace.id <= 0 && !minimizedClient && !activeWorkspaceIds.includes(c.workspace.id))) continue;
            // KDE Plasma: like KWin's default, only windows of the visible workspaces
            // (plus minimized ones) and, for Alt+`, one app
            if (Appearance.isPlasma && !minimizedClient && !activeWorkspaceIds.includes(c.workspace.id)) continue;
            if (appFilter !== "" && c.class !== appFilter) continue;
            visible.push({
                address: c.address,
                pid: c.pid,
                title: c.title || c.initialTitle || "",
                class: c.class || "",
                workspace: c.workspace,
                focusHistoryID: (c.focusHistoryID !== undefined) ? c.focusHistoryID : 999,
                toplevel: findToplevel(c.address, c.title, c.class)
            });
        }

        // Ordenar por focusHistoryID (orden MRU: 0 es actual, 1 es la anterior, etc.)
        visible.sort(function(a, b) {
            return a.focusHistoryID - b.focusHistoryID;
        });

        return visible;
    }

    // Focus is only changed on release (like KWin): the highlighted window is shown by the
    // switcher itself, so no focus changes (and frame flicker) while navigating
    property string origAddress: ""

    // Alt+` : cycle through the windows of the focused application only
    function nextApp(backwards) {
        if (!root.isOpen && !root.opening) {
            root.appFilterFromActive = true;
            root.next();
            if (backwards) { root.prev(); root.prev(); }
        } else if (backwards) root.prev(); else root.next();
    }

    function next() {
        console.log("[AltTab] next() called, current isOpen:", root.isOpen);
        if (root.opening) {
            root.pendingSteps++;
        } else if (!root.isOpen) {
            root.opening = true;
            root.pendingSteps = 0;
            root.releasedEarly = false;
            snapshot.running = true;
            altMonitor.running = false;
            altMonitor.running = true;
        } else {
            if (root.windowList.length > 0) {
                root.selectedIndex = (root.selectedIndex + 1) % root.windowList.length;
            }
            if (!altMonitor.running) {
                altMonitor.running = true;
            }
        }
    }

    function prev() {
        console.log("[AltTab] prev() called, current isOpen:", root.isOpen);
        if (root.opening) {
            root.pendingSteps--;
        } else if (root.isOpen && root.windowList.length > 0) {
            root.selectedIndex = (root.selectedIndex - 1 + root.windowList.length) % root.windowList.length;
            if (!altMonitor.running) {
                altMonitor.running = true;
            }
        }
    }

    // Focus + bring to the front of the stacking order (floating windows are not raised by focus alone)
    function focusAndRaise(target) {
        if (!target?.address || !target.pid) return;
        Quickshell.execDetached(["python3", "/home/sasel/.config/hypr/scripts/bwm-focus.py",
            target.address, "--pid", String(target.pid)]);
    }

    function focusTarget(target) {
        if (!target || !target.address) return;
        const minimized = target.workspace?.name === "special:minimized" || (target.workspace?.id ?? 0) === 99;
        root.focusAndRaise(target);
        // The switcher layer still holds the keyboard until it unmaps; focus again once it is gone
        pendingFocus = target;
        focusTimer.interval = minimized ? 160 : 70;
        focusTimer.restart();
    }
    property var pendingFocus: null
    Timer {
        id: focusTimer
        interval: 160
        onTriggered: root.focusAndRaise(root.pendingFocus)
    }

    // Fresh window list + monitors, then the switcher opens
    Process {
        id: snapshot
        command: ["sh", "-c", "printf '['; hyprctl -j clients; printf ','; hyprctl -j monitors; printf ']'"]
        stdout: StdioCollector {
            onStreamFinished: {
                let clients = [], monitors = [];
                try {
                    [clients, monitors] = JSON.parse(text);
                } catch (e) {
                    clients = HyprlandData.windowList || [];
                    monitors = HyprlandData.monitors || [];
                }
                root.opening = false;
                const list = root.getVisibleWindows(clients, monitors);
                if (list.length === 0) {
                    altMonitor.running = false;
                    return;
                }
                root.windowList = list;
                // KDE order: current window first, selection starts on the previous one
                root.origAddress = list[0].address;
                const start = list.length > 1 ? 1 : 0;
                root.selectedIndex = ((start + root.pendingSteps) % list.length + list.length) % list.length;
                root.focusedScreen = Quickshell.screens.find(s => s.name === Hyprland.focusedMonitor?.name) ?? Quickshell.screens[0];
                root.isOpen = true;
                // Quick tap: Alt was already released, switch straight away
                if (root.releasedEarly) {
                    root.selectAndClose();
                } else {
                    root.enterSubmap();
                }
            }
        }
    }

    function selectAndClose() {
        console.log("[AltTab] selectAndClose() called, isOpen:", root.isOpen, "selectedIndex:", root.selectedIndex);
        if (root.opening) {
            root.releasedEarly = true;
            root.exitSubmap();
            return;
        }
        if (root.isOpen) {
            root.isOpen = false;
            root.exitSubmap();
            altMonitor.running = false;
            if (root.windowList.length > 0 && root.selectedIndex >= 0 && root.selectedIndex < root.windowList.length) {
                var target = root.windowList[root.selectedIndex];
                if (target && target.address) {
                    root.focusTarget(target);
                }
            }
        } else {
            root.exitSubmap();
        }
    }

    function selectWindow(index) {
        console.log("[AltTab] selectWindow() clicked, index:", index);
        if (root.isOpen) {
            root.isOpen = false;
            root.exitSubmap();
            altMonitor.running = false;
            if (index >= 0 && index < root.windowList.length) {
                var target = root.windowList[index];
                if (target && target.address) {
                    root.focusTarget(target);
                }
            }
        }
    }

    function closeWindow(address) {
        const idx = root.windowList.findIndex(w => w.address === address);
        if (idx < 0) return;
        const w = root.windowList[idx];
        if (w?.toplevel) w.toplevel.close();
        const updated = root.windowList.filter(item => item.address !== address);
        root.windowList = updated;
        if (updated.length === 0) {
            root.cancel();
        } else if (root.selectedIndex >= updated.length) {
            root.selectedIndex = updated.length - 1;
        }
    }

    function cancel() {
        console.log("[AltTab] cancel() called");
        root.opening = false;
        root.exitSubmap();
        if (root.isOpen) {
            root.isOpen = false;
            altMonitor.running = false;
        }
    }

    IpcHandler {
        target: "altTab"

        function next(): void {
            if (!root.isOpen && !root.opening) {
                root.appFilter = "";
                root.appFilterFromActive = false;
            }
            root.next();
        }

        function prev(): void {
            root.prev();
        }

        function nextApp(): void {
            root.nextApp(false);
        }

        function prevApp(): void {
            root.nextApp(true);
        }

        function release(): void {
            root.selectAndClose();
        }

        function cancel(): void {
            root.cancel();
        }

        function close(): void {
            root.cancel();
        }
    }

    Loader {
        active: !Appearance.isPlasma
        onActiveChanged: if (active) setSource(Qt.resolvedUrl("ThemedThumbnailGrid.qml"), { controller: root }); else source = ""
        Component.onCompleted: if (active) setSource(Qt.resolvedUrl("ThemedThumbnailGrid.qml"), { controller: root })
    }

    Loader {
        active: Appearance.isPlasma
        onActiveChanged: if(active) setSource(Qt.resolvedUrl("../../plasma/switcher/Switcher.qml"), {controller:root}); else source=""
        Component.onCompleted: if(active) setSource(Qt.resolvedUrl("../../plasma/switcher/Switcher.qml"), {controller:root})
    }
}
