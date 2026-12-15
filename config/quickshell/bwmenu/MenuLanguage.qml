pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: language
    property string code: Qt.locale().name
    property int revision: 0
    readonly property bool spanish: code.split("_")[0] === "es"
    function readCatalog(file) {
        try { return JSON.parse(file.text() || "{}"); } catch (e) { return {}; }
    }
    readonly property var english: {
        void language.revision;
        return readCatalog(englishFile);
    }
    readonly property var catalog: {
        void language.revision;
        return spanish || code === "en_US" ? ({}) : readCatalog(localFile);
    }
    function tr(source) {
        if (!source) return "";
        return spanish ? source : catalog[source] || english[source] || source;
    }

    onCodeChanged: {
        localFile.reload();
        revision += 1;
    }

    function refresh() {
        if (reader.running) refreshPending = true;
        else reader.running = true;
    }
    property bool refreshPending: false
    Process {
        id: reader
        running: true
        command: ["python3", Quickshell.shellPath("../../hypr/scripts/bwm-language.py"), "get"]
        stdout: StdioCollector {
            onStreamFinished: {
                const value = text.trim();
                if (/^[A-Za-z0-9_@-]+$/.test(value)) {
                    if (language.code !== value) language.code = value;
                    else language.revision += 1;
                }
            }
        }
        onExited: {
            if (language.refreshPending) {
                language.refreshPending = false;
                Qt.callLater(language.refresh);
            }
        }
    }

    FileView {
        path: (Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")) + "/illogical-impulse/config.json"
        printErrors: false
        watchChanges: true
        onFileChanged: language.refresh()
    }
    FileView {
        id: englishFile
        path: Quickshell.shellPath("translations/en_US.json")
        printErrors: false
        preload: false
        blockAllReads: true
        onFileChanged: { reload(); language.revision += 1; }
    }
    FileView {
        id: localFile
        path: language.spanish || language.code === "en_US" ? "" : Quickshell.shellPath("translations/" + language.code + ".json")
        printErrors: false
        preload: false
        blockAllReads: true
        onFileChanged: { reload(); language.revision += 1; }
    }
}
