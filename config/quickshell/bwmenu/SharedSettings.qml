import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import "ThemeUtils.js" as Theme

ColumnLayout {
    id: settings
    required property string scripts
    required property var style
    required property bool previewMode
    signal focusSidebar()
    signal revealItem(var item)
    property string startup: ""
    property var languages: []
    property var defaultApps: ({})
    readonly property var fileManagers: defaultApps.files || ({})
    property var cursors: []
    property string cursorTheme: ""
    property int cursorSize: 24
    property bool nightLightEnabled: false
    property int nightLightTemp: 4000
    property bool nightLightLoaded: false
    property string statusMessage: ""
    property string errorMessage: ""
    readonly property bool saving: writer.running
    readonly property color surfaceInk: Theme.ink(style.surface)
    readonly property color fieldInk: Theme.ink(style.background)
    readonly property color backgroundInk: Theme.ink(style.background)
    spacing: 18

    readonly property var controls: [
        langChoice, startupChoice, welcomeBtn,
        filesChoice, syncBookmarksBtn, browserChoice, terminalChoice, editorChoice, taskMgrChoice,
        cursorThemeChoice, cursorSizeChoice, nightLightChoice, nightTempChoice
    ]

    function focusFirst() {
        for (let i = 0; i < controls.length; i++) {
            const c = controls[i];
            if (c && c.visible && c.enabled) {
                c.forceActiveFocus();
                revealItem(c);
                return true;
            }
        }
        return false;
    }

    function moveFocusFrom(item, delta) {
        const idx = controls.indexOf(item);
        if (idx < 0) return false;
        let next = idx + delta;
        while (next >= 0 && next < controls.length) {
            const target = controls[next];
            if (target && target.visible && target.enabled) {
                target.forceActiveFocus();
                revealItem(target);
                return true;
            }
            next += delta;
        }
        return false;
    }

    function closeOpenPopup() {
        for (let i = 0; i < controls.length; i++) {
            const c = controls[i];
            if (c && c.popup && c.popup.visible) {
                c.popup.close();
                c.forceActiveFocus();
                return true;
            }
        }
        return false;
    }

    function refresh() {
        if (!languageList.running) languageList.running = true;
        if (!startupReader.running) startupReader.running = true;
        if (!appsReader.running) appsReader.running = true;
        if (!cursorListReader.running) cursorListReader.running = true;
        if (!cursorGetReader.running) cursorGetReader.running = true;
        if (!nightLightReader.running) nightLightReader.running = true;
    }

    function save(command, okMessage) {
        if (previewMode || saving) return;
        errorMessage = "";
        statusMessage = "";
        writer.pendingStatus = okMessage || "";
        writer.command = command;
        writer.running = true;
    }

    onVisibleChanged: if (visible) refresh()
    Component.onCompleted: if (visible) refresh()

    component SectionBox: Rectangle {
        default property alias content: inner.data
        Layout.fillWidth: true
        implicitHeight: inner.implicitHeight + 32
        radius: Math.min(settings.style.radius, 12)
        color: settings.style.surface
        border.color: settings.style.border
        border.width: 1
        ColumnLayout {
            id: inner
            anchors.fill: parent
            anchors.margins: 16
            spacing: 12
        }
    }

    component SectionTitle: Text {
        Layout.fillWidth: true
        color: settings.surfaceInk
        font.family: settings.style.font
        font.pixelSize: 15
        font.bold: true
        wrapMode: Text.Wrap
    }

    component Caption: Text {
        Layout.fillWidth: true
        color: settings.surfaceInk
        font.family: settings.style.font
        font.pixelSize: 13
        wrapMode: Text.Wrap
    }

    component MutedNote: Text {
        Layout.fillWidth: true
        color: Theme.mix(settings.backgroundInk, settings.style.background, 0.25)
        font.family: settings.style.font
        font.pixelSize: 12
        wrapMode: Text.Wrap
    }

    component Choice: ComboBox {
        id: choice
        property var items: []
        property string currentId: ""
        signal picked(string id, string name)
        model: items
        Layout.fillWidth: true
        Layout.maximumWidth: 460
        implicitHeight: 40
        enabled: !settings.previewMode && !settings.saving && count > 0
        textRole: "name"
        valueRole: "id"
        font.family: settings.style.font
        font.pixelSize: 13
        Accessible.name: label
        required property string label

        function syncIndex() {
            const list = items || [];
            let found = -1;
            for (let i = 0; i < list.length; i++) {
                if (list[i] && String(list[i].id) === String(currentId)) {
                    found = i;
                    break;
                }
            }
            if (currentIndex !== found) currentIndex = found;
        }
        onCurrentIdChanged: { syncIndex(); Qt.callLater(syncIndex); }
        onItemsChanged: { syncIndex(); Qt.callLater(syncIndex); }
        onCountChanged: { syncIndex(); Qt.callLater(syncIndex); }
        Component.onCompleted: Qt.callLater(syncIndex)
        onActiveFocusChanged: if (activeFocus) settings.revealItem(choice)

        onActivated: idx => {
            const list = items || [];
            if (idx < 0 || idx >= list.length) return;
            const option = list[idx];
            if (option && option.id !== undefined) {
                picked(String(option.id), String(option.name || option.id));
            }
        }

        Keys.onUpPressed: event => {
            if (!choice.popup.visible) {
                settings.moveFocusFrom(choice, -1);
                event.accepted = true;
            }
        }
        Keys.onDownPressed: event => {
            if (!choice.popup.visible) {
                settings.moveFocusFrom(choice, 1);
                event.accepted = true;
            }
        }
        Keys.onLeftPressed: event => {
            if (!choice.popup.visible) {
                settings.focusSidebar();
                event.accepted = true;
            }
        }
        Keys.onReturnPressed: event => {
            if (!choice.popup.visible) {
                choice.popup.open();
                event.accepted = true;
            }
        }
        Keys.onEnterPressed: event => {
            if (!choice.popup.visible) {
                choice.popup.open();
                event.accepted = true;
            }
        }

        background: Rectangle {
            id: choiceBg
            implicitWidth: 180
            implicitHeight: 40
            radius: Math.min(settings.style.buttonRadius, 8)
            color: choice.activeFocus || choice.hovered ? settings.style.selection : settings.style.background
            border.color: choice.activeFocus ? settings.style.accent : settings.style.border
            border.width: choice.activeFocus ? 2 : 1
        }

        contentItem: Text {
            leftPadding: 12
            rightPadding: 34
            text: choice.displayText || (choice.currentIndex >= 0 && choice.items && choice.items[choice.currentIndex]
                  ? String(choice.items[choice.currentIndex].name || "") : "—")
            font: choice.font
            color: Theme.ink(choiceBg.color)
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            textFormat: Text.PlainText
        }

        indicator: Text {
            x: choice.width - width - 12
            y: (choice.height - height) / 2
            text: "▾"
            font.family: settings.style.font
            font.pixelSize: 14
            color: Theme.ink(choiceBg.color)
        }

        delegate: ItemDelegate {
            id: optDelegate
            required property var modelData
            required property int index
            width: ListView.view ? ListView.view.width : choice.width
            implicitHeight: 36
            highlighted: choice.highlightedIndex === index
            hoverEnabled: true
            background: Rectangle {
                id: delBg
                color: optDelegate.highlighted || optDelegate.hovered
                    ? settings.style.selection
                    : (choice.currentIndex === optDelegate.index
                        ? Theme.mix(settings.style.surface, settings.style.accent, 0.16)
                        : settings.style.surface)
            }
            contentItem: Text {
                leftPadding: 12
                rightPadding: 12
                text: String(optDelegate.modelData.name || optDelegate.modelData.id || "")
                font.family: settings.style.font
                font.pixelSize: 13
                font.bold: choice.currentIndex === optDelegate.index
                color: Theme.ink(delBg.color)
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
                textFormat: Text.PlainText
            }
        }

        popup: Popup {
            y: choice.height + 2
            width: choice.width
            implicitHeight: Math.min(contentItem.implicitHeight + 8, 320)
            padding: 4
            contentItem: ListView {
                clip: true
                implicitHeight: contentHeight
                model: choice.popup.visible ? choice.delegateModel : null
                currentIndex: choice.highlightedIndex
                ScrollIndicator.vertical: ScrollIndicator {}
            }
            background: Rectangle {
                color: settings.style.surface
                border.color: settings.style.accent
                border.width: 1
                radius: Math.min(settings.style.buttonRadius, 8)
            }
        }
    }

    MutedNote {
        text: MenuLanguage.tr("Estas opciones pertenecen a BWM y se mantienen al cambiar entre cualquier skin.")
    }

    SectionBox {
        SectionTitle { text: MenuLanguage.tr("General de BWM") }

        Caption { text: MenuLanguage.tr("Idioma de BWM") }
        Choice {
            id: langChoice
            label: MenuLanguage.tr("Idioma de BWM")
            items: settings.languages
            currentId: MenuLanguage.code
            onPicked: (id, name) => {
                MenuLanguage.code = id;
                settings.save(["python3", settings.scripts + "/bwm-language.py", "set", id]);
            }
        }

        Caption { text: MenuLanguage.tr("Mostrar la bienvenida al iniciar sesión") }
        Choice {
            id: startupChoice
            label: MenuLanguage.tr("Mostrar la bienvenida al iniciar sesión")
            items: [{id: "on", name: MenuLanguage.tr("Sí")}, {id: "off", name: MenuLanguage.tr("No")}]
            currentId: settings.startup
            enabled: settings.startup !== "" && !settings.previewMode && !settings.saving
            onPicked: id => {
                settings.startup = id;
                settings.save([settings.scripts + "/bwm", "startup", id]);
            }
        }

        RowLayout {
            spacing: 10
            MenuButton {
                id: welcomeBtn
                style: settings.style
                text: MenuLanguage.tr("Abrir ventana de bienvenida")
                enabled: !settings.previewMode
                onActiveFocusChanged: if (activeFocus) settings.revealItem(welcomeBtn)
                Keys.onUpPressed: event => { settings.moveFocusFrom(welcomeBtn, -1); event.accepted = true; }
                Keys.onDownPressed: event => { settings.moveFocusFrom(welcomeBtn, 1); event.accepted = true; }
                Keys.onLeftPressed: event => { settings.focusSidebar(); event.accepted = true; }
                onClicked: Quickshell.execDetached([settings.scripts + "/bwm"])
            }
        }
    }

    SectionBox {
        SectionTitle { text: MenuLanguage.tr("Aplicaciones compartidas") }

        Caption { text: MenuLanguage.tr("Gestor de archivos") }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Choice {
                id: filesChoice
                label: MenuLanguage.tr("Gestor de archivos")
                items: (settings.fileManagers.options || []).map(option => option.id === "per-skin"
                    ? {id: option.id, name: MenuLanguage.tr("Según la skin")} : option)
                currentId: settings.fileManagers.current || ""
                Keys.onRightPressed: event => {
                    if (!filesChoice.popup.visible) { syncBookmarksBtn.forceActiveFocus(); event.accepted = true; }
                }
                onPicked: id => settings.save(["python3", settings.scripts + "/default-apps.py", "set", "files", id])
            }
            MenuButton {
                id: syncBookmarksBtn
                style: settings.style
                text: MenuLanguage.tr("Sincronizar favoritos")
                enabled: !settings.previewMode && !settings.saving
                onActiveFocusChanged: if (activeFocus) settings.revealItem(syncBookmarksBtn)
                Keys.onUpPressed: event => { settings.moveFocusFrom(syncBookmarksBtn, -1); event.accepted = true; }
                Keys.onDownPressed: event => { settings.moveFocusFrom(syncBookmarksBtn, 1); event.accepted = true; }
                Keys.onLeftPressed: event => { filesChoice.forceActiveFocus(); event.accepted = true; }
                onClicked: settings.save(["python3", settings.scripts + "/bwm-bookmarks-sync.py", "sync"], MenuLanguage.tr("Favoritos sincronizados entre Dolphin y Nautilus."))
            }
        }

        Caption { text: MenuLanguage.tr("Navegador") }
        Choice {
            id: browserChoice
            label: MenuLanguage.tr("Navegador")
            items: (settings.defaultApps.browser && settings.defaultApps.browser.options) || []
            currentId: (settings.defaultApps.browser && settings.defaultApps.browser.current) || ""
            onPicked: id => settings.save(["python3", settings.scripts + "/default-apps.py", "set", "browser", id])
        }

        Caption { text: MenuLanguage.tr("Terminal") }
        Choice {
            id: terminalChoice
            label: MenuLanguage.tr("Terminal")
            items: (settings.defaultApps.terminal && settings.defaultApps.terminal.options) || []
            currentId: (settings.defaultApps.terminal && settings.defaultApps.terminal.current) || ""
            onPicked: id => settings.save(["python3", settings.scripts + "/default-apps.py", "set", "terminal", id])
        }

        Caption { text: MenuLanguage.tr("Editor de texto") }
        Choice {
            id: editorChoice
            label: MenuLanguage.tr("Editor de texto")
            items: (settings.defaultApps.editor && settings.defaultApps.editor.options) || []
            currentId: (settings.defaultApps.editor && settings.defaultApps.editor.current) || ""
            onPicked: id => settings.save(["python3", settings.scripts + "/default-apps.py", "set", "editor", id])
        }

        Caption { text: MenuLanguage.tr("Monitor del sistema") }
        Choice {
            id: taskMgrChoice
            label: MenuLanguage.tr("Monitor del sistema")
            items: (settings.defaultApps.taskmanager && settings.defaultApps.taskmanager.options) || []
            currentId: (settings.defaultApps.taskmanager && settings.defaultApps.taskmanager.current) || ""
            onPicked: id => settings.save(["python3", settings.scripts + "/default-apps.py", "set", "taskmanager", id])
        }
    }

    SectionBox {
        SectionTitle { text: MenuLanguage.tr("Cursor y luz nocturna") }

        Caption { text: MenuLanguage.tr("Tema de cursor") }
        Choice {
            id: cursorThemeChoice
            label: MenuLanguage.tr("Tema de cursor")
            items: settings.cursors
            currentId: settings.cursorTheme
            onPicked: id => {
                settings.cursorTheme = id;
                settings.save(["python3", settings.scripts + "/cursor-manager.py", "apply", id, String(settings.cursorSize)]);
            }
        }

        Caption { text: MenuLanguage.tr("Tamaño de cursor") }
        Choice {
            id: cursorSizeChoice
            label: MenuLanguage.tr("Tamaño de cursor")
            items: [
                {id: "20", name: "20 px"},
                {id: "24", name: "24 px"},
                {id: "28", name: "28 px"},
                {id: "32", name: "32 px"},
                {id: "36", name: "36 px"},
                {id: "48", name: "48 px"},
                {id: "64", name: "64 px"}
            ]
            currentId: String(settings.cursorSize)
            enabled: settings.cursorTheme !== "" && !settings.previewMode && !settings.saving
            onPicked: id => {
                settings.cursorSize = Number(id);
                settings.save(["python3", settings.scripts + "/cursor-manager.py", "apply", settings.cursorTheme, id]);
            }
        }

        Caption { text: MenuLanguage.tr("Luz nocturna") }
        Choice {
            id: nightLightChoice
            label: MenuLanguage.tr("Luz nocturna")
            items: [{id: "on", name: MenuLanguage.tr("Activada")}, {id: "off", name: MenuLanguage.tr("Desactivada")}]
            currentId: settings.nightLightEnabled ? "on" : "off"
            enabled: settings.nightLightLoaded && !settings.previewMode && !settings.saving
            onPicked: id => {
                settings.nightLightEnabled = (id === "on");
                settings.save(["python3", settings.scripts + "/nightlight.py", id === "on" ? "--on" : "--off"]);
            }
        }

        Caption { text: MenuLanguage.tr("Temperatura de color") }
        Choice {
            id: nightTempChoice
            label: MenuLanguage.tr("Temperatura de color")
            items: [
                {id: "2500", name: "2500 K"},
                {id: "3000", name: "3000 K"},
                {id: "3500", name: "3500 K"},
                {id: "4000", name: "4000 K"},
                {id: "4500", name: "4500 K"},
                {id: "5000", name: "5000 K"},
                {id: "5500", name: "5500 K"},
                {id: "6000", name: "6000 K"}
            ]
            currentId: String(Math.round(settings.nightLightTemp / 500) * 500)
            enabled: settings.nightLightLoaded && !settings.previewMode && !settings.saving
            onPicked: id => {
                settings.nightLightTemp = Number(id);
                settings.save(["python3", settings.scripts + "/nightlight.py", "--temperature", id]);
            }
        }
    }

    Caption {
        visible: settings.statusMessage !== ""
        text: settings.statusMessage
        color: settings.backgroundInk
    }
    Caption {
        visible: settings.errorMessage !== ""
        text: MenuLanguage.tr(settings.errorMessage)
        color: settings.style.error
    }

    Process {
        id: writer
        property string pendingStatus: ""
        onExited: code => {
            if (code !== 0) {
                settings.errorMessage = "No se pudo guardar el ajuste.";
                settings.statusMessage = "";
            } else {
                settings.statusMessage = pendingStatus;
            }
            pendingStatus = "";
            MenuLanguage.refresh();
            settings.refresh();
        }
    }
    Process {
        id: languageList
        command: ["python3", settings.scripts + "/bwm-language.py", "list"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { settings.languages = JSON.parse(text); }
                catch (e) { settings.errorMessage = "No se pudieron cargar las opciones."; }
            }
        }
    }
    Process {
        id: startupReader
        command: [settings.scripts + "/bwm", "startup", "status"]
        stdout: StdioCollector {
            onStreamFinished: {
                settings.startup = text.trim();
                if (!["on", "off"].includes(settings.startup)) settings.errorMessage = "No se pudieron cargar las opciones.";
            }
        }
    }
    Process {
        id: appsReader
        command: ["python3", settings.scripts + "/default-apps.py", "list"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { settings.defaultApps = JSON.parse(text); }
                catch (e) { settings.errorMessage = "No se pudieron cargar las opciones."; }
            }
        }
    }
    Process {
        id: cursorListReader
        command: ["python3", settings.scripts + "/cursor-manager.py", "list"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const parsed = JSON.parse(text);
                    if (Array.isArray(parsed))
                        settings.cursors = parsed.map(item => ({id: item.id, name: item.name || item.id}));
                } catch (e) {}
            }
        }
    }
    Process {
        id: cursorGetReader
        command: ["python3", settings.scripts + "/cursor-manager.py", "get"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const parsed = JSON.parse(text);
                    if (parsed.theme) settings.cursorTheme = parsed.theme;
                    if (parsed.size) settings.cursorSize = Number(parsed.size);
                } catch (e) {}
            }
        }
    }
    Process {
        id: nightLightReader
        command: ["python3", settings.scripts + "/nightlight.py", "--status"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const parsed = JSON.parse(text);
                    settings.nightLightEnabled = !!parsed.enabled;
                    if (parsed.temperature) settings.nightLightTemp = Number(parsed.temperature);
                    settings.nightLightLoaded = true;
                } catch (e) {}
            }
        }
    }
}
