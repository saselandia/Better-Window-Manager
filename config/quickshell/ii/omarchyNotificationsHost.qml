//@ pragma UseQApplication
// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
import QtQuick
import Quickshell
import Quickshell.Io
import qs.modules.ii.omarchyNotifications as OmarchyNotif

/**
 * Proceso auxiliar ligero de notificaciones para la skin Retro (Omarchy).
 * Al alojar NotificationServer fuera del proceso principal `quickshell -c ii`,
 * salir de Retro hacia default (swaync) o Breeze (bwm-plasma-host) libera
 * org.freedesktop.Notifications en ~20 ms sin reiniciar nunca Quickshell.
 */
ShellRoot {
    id: root

    readonly property string dndFile: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/bwm-omarchy-dnd"
    readonly property string omarchyShellJson: (Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")) + "/omarchy/shell.json"
    readonly property string iiConfigJson: (Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")) + "/illogical-impulse/config.json"

    property string barPosition: "top"
    property int barSize: 28
    property bool barHidden: false
    property bool _syncingDnd: false

    function parseShellConfig(text) {
        try {
            const data = JSON.parse(text || "{}");
            const b = data?.bar;
            if (b && typeof b === "object") {
                if (typeof b.position === "string" && b.position.length > 0) root.barPosition = b.position;
                if (typeof b.height === "number" && b.height > 0) root.barSize = b.height;
                else if (typeof b.size === "number" && b.size > 0) root.barSize = b.size;
                if (typeof b.hidden === "boolean") root.barHidden = b.hidden;
                return;
            }
        } catch (e) {}
    }

    FileView {
        id: omarchyShellFile
        path: Qt.resolvedUrl(root.omarchyShellJson)
        watchChanges: true
        onFileChanged: reload()
        onLoaded: root.parseShellConfig(text())
    }

    FileView {
        id: iiConfigFile
        path: Qt.resolvedUrl(root.iiConfigJson)
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            try {
                const data = JSON.parse(text() || "{}");
                if (typeof data?.bar?.bottom === "boolean") {
                    root.barPosition = data.bar.bottom ? "bottom" : "top";
                }
            } catch (e) {}
        }
    }

    FileView {
        id: dndFileView
        path: Qt.resolvedUrl(root.dndFile)
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            const state = text().trim() === "true";
            if (service.doNotDisturb !== state) {
                root._syncingDnd = true;
                service.setDoNotDisturb(state);
                root._syncingDnd = false;
            }
        }
    }

    QtObject {
        id: shellApi
        readonly property QtObject bar: QtObject {
            readonly property string position: root.barPosition
            readonly property int barSize: root.barSize
            readonly property bool barHidden: root.barHidden
            function barSizeFor(screenName) {
                return root.barSize;
            }
        }
    }

    OmarchyNotif.Service {
        id: service
        shell: shellApi
        onDoNotDisturbChanged: {
            if (!root._syncingDnd) {
                dndWriter.apply(service.doNotDisturb);
            }
        }
    }

    Process {
        id: dndWriter
        property string pending: ""
        function apply(enabled) {
            pending = enabled ? "true" : "false";
            if (running) return;
            command = ["sh", "-c", "printf '%s\\n' \"$1\" > \"$2.tmp\" && mv -f \"$2.tmp\" \"$2\"", "_", pending, root.dndFile];
            running = true;
        }
        onExited: {
            const sent = command[3];
            if (pending && pending !== sent) {
                const next = pending;
                command = ["sh", "-c", "printf '%s\\n' \"$1\" > \"$2.tmp\" && mv -f \"$2.tmp\" \"$2\"", "_", next, root.dndFile];
                running = true;
            }
        }
    }
}
