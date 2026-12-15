//@ pragma UseQApplication
//@ pragma AppId org.bwm.menu
//@ pragma Env QS_NO_RELOAD_POPUP=1
//@ pragma Env QT_QUICK_CONTROLS_STYLE=Basic

// Instancia autónoma: no importa la configuración, los servicios ni los paneles de ii.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "ThemeUtils.js" as Theme

ApplicationWindow {
    id: root
    visible: true
    title: "BWMenu"
    width: 1180
    height: 790
    minimumWidth: 940
    minimumHeight: 640
    color: look.background
    onClosing: event => { if (busy) event.accepted = false; else Qt.quit(); }
    readonly property string scripts: Quickshell.shellPath("../../hypr/scripts")
    readonly property string previewFile: Quickshell.env("BWM_MENU_PREVIEW") || ""
    readonly property bool previewMode: previewFile.length > 0
    readonly property var pages: ["Skins", "Ajustes", "Estado", "Dependencias", "Recuperación", "Ayuda"]
    property var look: ({background:"#202326", foreground:"#eff0f1", accent:"#3daee9", onAccent:"#111111",
                         surface:"#31363b", border:"#4d5257", selection:"#26404f", muted:"#a1a9b1", error:"#da4453",
                         font:"sans-serif", radius:12, buttonRadius:8, skins:[], skin:"", skinName:"BWM", themeName:""})
    property var report: ({core:{requires:[], recommends:[]}, skins:[], hyprland:{}, shellPids:[]})
    property string page: "Skins"
    onPageChanged: Qt.callLater(() => { if (pageScroll.contentItem) pageScroll.contentItem.contentY = 0; })
    property string selectedSkin: ""
    property string dependencyGroup: "core"
    property string query: ""
    property bool showPlan: false
    onDependencyGroupChanged: { showPlan = false; Qt.callLater(() => { requirementsTable.expandedId = ""; if (pageScroll.contentItem) pageScroll.contentItem.contentY = 0; }); }
    readonly property color dependencyBackground: look.background
    readonly property color dependencyField: look.surface
    readonly property color dependencyInk: Theme.ink(dependencyBackground)
    readonly property color dependencyFieldInk: Theme.ink(dependencyField)
    readonly property var dependencyStyle: Object.assign({}, look, {foreground:dependencyFieldInk})
    property string notice: ""
    property string actionOutput: ""
    property string shellLog: ""
    property var catalogData: ({skins:[], source:"", warning:"", publishingGuide:"", repository:""})
    property bool catalogReady: false
    property string catalogQuery: ""
    property string catalogError: ""
    readonly property var catalogSkins: catalogData.skins.filter(s => !catalogQuery || (s.name + " " + s.description + " " + s.imitates).toLowerCase().includes(catalogQuery.toLowerCase()))
    property bool diagnosticsReady: false
    readonly property var card: look.skins.find(s => s.id === selectedSkin) || look.skins[0] || ({})
    readonly property var selectedReport: report.skins.find(s => s.id === selectedSkin) || ({})
    readonly property var activeReport: report.skins.find(s => s.id === look.skin) || ({})
    readonly property var depGroup: dependencyGroup === "core" ? report.core : report.skins.find(s => s.id === dependencyGroup) || report.core
    readonly property var dependencies: (depGroup.requires || []).map(x => Object.assign({}, x, {optional:false}))
                                      .concat((depGroup.recommends || []).map(x => Object.assign({}, x, {optional:true})))
                                      .filter(x => !query || (x.label + " " + (x.version || "")).toLowerCase().includes(query.toLowerCase()))
    readonly property bool busy: action.running || sharedSettings.saving
    readonly property bool typingInField: depSearchField.activeFocus || catalogSearchField.activeFocus

    function revealItem(item) {
        if (!item || !pageScroll.contentItem) return;
        const flick = pageScroll.contentItem;
        const pos = item.mapToItem(pageContent, 0, 0);
        const top = pos.y - 20;
        const bottom = pos.y + item.height + 24;
        const maxY = Math.max(0, flick.contentHeight - flick.height);
        if (top < flick.contentY) flick.contentY = Math.max(0, top);
        else if (bottom > flick.contentY + flick.height) flick.contentY = Math.min(maxY, bottom - flick.height);
    }

    function focusSidebarItem(index) {
        const idx = index !== undefined ? index : Math.max(0, pages.indexOf(root.page === "Añadir skins" ? "Skins" : root.page));
        const btn = sidebarRepeater.itemAt(Math.max(0, Math.min(sidebarRepeater.count - 1, idx)));
        if (btn) btn.forceActiveFocus();
    }

    function focusSkinCard(index) {
        if (skinRepeater.count <= 0) return false;
        const clamped = Math.max(0, Math.min(skinRepeater.count - 1, index));
        const item = skinRepeater.itemAt(clamped);
        if (item) {
            root.selectedSkin = root.look.skins[clamped].id;
            item.forceActiveFocus();
            revealItem(item);
            return true;
        }
        return false;
    }

    function focusSelectedSkinCard() {
        const idx = Math.max(0, root.look.skins.findIndex(s => s.id === root.selectedSkin));
        return focusSkinCard(idx);
    }

    function focusCurrentPage() {
        if (root.page === "Skins") {
            if (!focusSelectedSkinCard()) focusSidebarItem(0);
        } else if (root.page === "Ajustes") {
            if (!sharedSettings.focusFirst()) focusSidebarItem(1);
        } else if (root.page === "Dependencias") {
            if (!requirementsTable.focusRow(0)) depSearchField.forceActiveFocus();
        } else if (root.page === "Recuperación") {
            const first = [recRestartBtn, recReloadBtn, recLogBtn, recConsoleBtn].find(b => b && b.enabled);
            if (first) first.forceActiveFocus();
            else focusSidebarItem(4);
        } else if (root.page === "Añadir skins") {
            if (catalogRepeater.count > 0) catalogRepeater.itemAt(0).forceActiveFocus();
            else catalogSearchField.forceActiveFocus();
        } else {
            focusSidebarItem();
        }
    }

    function switchPage(name, focusContent) {
        root.page = name;
        if (focusContent) Qt.callLater(root.focusCurrentPage);
    }

    function cyclePage(delta) {
        const current = root.page === "Añadir skins" ? "Skins" : root.page;
        const idx = pages.indexOf(current);
        const next = pages[(idx + delta + pages.length) % pages.length];
        switchPage(next, true);
    }

    function applySelectedSkin() {
        if (previewMode || busy || !selectedReport.ready || selectedSkin === look.skin) return;
        run([scripts + "/bwm", "skin", selectedSkin], MenuLanguage.tr("Aplicando %1…").arg(card.name));
    }

    function refresh() { if (!diagnostic.running) diagnostic.running = true; }
    function acceptAppearance(value) {
        const old = look.skin;
        const hadSkins = look.skins.length > 0;
        look = value;
        if (!selectedSkin) selectedSkin = value.skin;
        if (!hadSkins && value.skins.length > 0 && root.page === "Skins") {
            Qt.callLater(root.focusSelectedSkinCard);
        }
        if (old && old !== value.skin) refresh();
    }
    function run(command, message) {
        if (previewMode || busy) return;
        if (!report.hyprland || !report.hyprland.version) { notice = MenuLanguage.tr("Sin conexión con Hyprland. Puedes consultar el diagnóstico y la ayuda."); return; }
        notice = message;
        actionOutput = "";
        action.command = command;
        action.running = true;
    }
    function requirements(id) { dependencyGroup = id; switchPage("Dependencias", true); }
    function openCatalog(force) {
        page = "Añadir skins";
        if (catalogLoader.running || (!force && catalogReady)) {
            Qt.callLater(root.focusCurrentPage);
            return;
        }
        catalogError = "";
        catalogLoader.command = ["python3", scripts + "/bwm-skin-catalog.py", "discover"].concat(previewMode ? ["--local"] : force ? ["--refresh"] : []);
        catalogLoader.running = true;
        Qt.callLater(root.focusCurrentPage);
    }
    function hasPlan(group) {
        return [group.plan || {}, group.recommendPlan || {}].some(p => (p.commands || []).length || (p.manual || []).length);
    }
    function planText(group) {
        let result = [];
        for (const pair of [["plan", MenuLanguage.tr("Necesario")], ["recommendPlan", MenuLanguage.tr("Opcional")]]) {
            const plan = group[pair[0]] || {};
            const items = (plan.commands || []).concat(plan.manual || [], plan.notes || []);
            if (items.length) result.push(pair[1] + "\n" + items.join("\n"));
        }
        return result.join("\n\n") || MenuLanguage.tr("Todos los requisitos de este grupo están completos.");
    }

    Component.onCompleted: {
        refresh();
        Qt.callLater(root.focusCurrentPage);
    }
    IpcHandler {
        target: "bwmenu"
        function inspect(): string { return JSON.stringify({page:root.page, language:MenuLanguage.code, pageTitle:MenuLanguage.tr(root.page), languageCount:sharedSettings.languages.length, startup:sharedSettings.startup, files:sharedSettings.fileManagers.current || "", cursorSize:sharedSettings.cursorSize, cursorTheme:sharedSettings.cursorTheme, skin:root.look.skin, theme:root.look.themeName, background:root.look.background, accent:root.look.accent, font:root.look.font, radius:root.look.radius, preview:root.previewMode, busy:root.busy, ready:root.diagnosticsReady, health:root.report.skins.map(s => ({id:s.id, state:s.versionHealth?.state || "unknown"})), rows:root.dependencies.length, catalogCount:root.catalogData.skins.length, catalogSource:root.catalogData.source, catalogLoading:catalogLoader.running, mascot:{variant:mascot.variant, ready:mascot.ready, moving:mascot.moving}}); }
        function navigate(name: string): void { if (root.pages.includes(name)) root.page = name; }
        function selectSkin(id: string): void { if (root.look.skins.some(s => s.id === id)) root.selectedSkin = id; }
        function requirementsFor(id: string): void { if (id === "core" || root.report.skins.some(s => s.id === id)) root.requirements(id); }
        function catalog(): void { root.openCatalog(false); }
        function refreshCatalog(): void { root.openCatalog(true); }
        function closeMenu(): void { closeButton.clicked(); }
    }
    Shortcut {
        sequence: "Escape"
        onActivated: {
            if (sharedSettings.closeOpenPopup()) return;
            if (depSearchField.activeFocus) {
                if (depSearchField.text.length > 0) depSearchField.text = "";
                else requirementsTable.focusRow(0) || root.focusSidebarItem(3);
                return;
            }
            if (catalogSearchField.activeFocus) {
                if (catalogSearchField.text.length > 0) catalogSearchField.text = "";
                else root.focusSidebarItem(0);
                return;
            }
            if (page !== "Skins") switchPage("Skins", true);
            else if (!busy) Qt.quit();
        }
    }
    Shortcut { sequence: "Ctrl+R"; onActivated: root.page === "Añadir skins" ? root.openCatalog(true) : root.refresh() }
    Shortcut { sequence: "Ctrl+Tab"; onActivated: root.cyclePage(1) }
    Shortcut { sequence: "Ctrl+Shift+Tab"; onActivated: root.cyclePage(-1) }
    Shortcut { sequence: "PgDown"; enabled: !root.typingInField; onActivated: root.cyclePage(1) }
    Shortcut { sequence: "PgUp"; enabled: !root.typingInField; onActivated: root.cyclePage(-1) }
    Shortcut { sequence: "/"; enabled: !root.typingInField; onActivated: { if (root.page === "Dependencias") depSearchField.forceActiveFocus(); else if (root.page === "Añadir skins") catalogSearchField.forceActiveFocus(); } }
    Shortcut { sequence: "1"; enabled: !root.typingInField; onActivated: root.switchPage("Skins", true) }
    Shortcut { sequence: "2"; enabled: !root.typingInField; onActivated: root.switchPage("Ajustes", true) }
    Shortcut { sequence: "3"; enabled: !root.typingInField; onActivated: root.switchPage("Estado", true) }
    Shortcut { sequence: "4"; enabled: !root.typingInField; onActivated: root.switchPage("Dependencias", true) }
    Shortcut { sequence: "5"; enabled: !root.typingInField; onActivated: root.switchPage("Recuperación", true) }
    Shortcut { sequence: "6"; enabled: !root.typingInField; onActivated: root.switchPage("Ayuda", true) }

    Process {
        id: diagnostic
        command: ["python3", root.scripts + "/bwm-menu.py", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.report = JSON.parse(text); root.diagnosticsReady = true; if (root.report.error) root.notice = root.report.error; }
                catch (e) { root.notice = MenuLanguage.tr("No se pudo leer el diagnóstico. Usa el modo de consola para consultar los errores."); }
            }
        }
    }
    Process {
        id: watcher
        running: !root.previewMode
        command: ["python3", root.scripts + "/bwm-menu.py", "--watch-appearance"]
        stdout: SplitParser {
            onRead: data => { try { root.acceptAppearance(JSON.parse(data)); } catch (e) { console.warn("BWMenu: paleta incompleta", e); } }
        }
    }
    Timer { interval: 5000; running: !root.previewMode; repeat: true; onTriggered: { if (!watcher.running) watcher.running = true; } }
    FileView {
        path: root.previewFile
        printErrors: false
        watchChanges: root.previewMode
        onFileChanged: reload()
        onLoaded: { if (root.previewMode) { try { root.acceptAppearance(JSON.parse(text())); } catch (e) {} } }
    }
    Process {
        id: action
        stdout: StdioCollector { onStreamFinished: root.actionOutput += text }
        stderr: StdioCollector { onStreamFinished: root.actionOutput += text }
        onExited: (exitCode, exitStatus) => {
            root.notice = exitCode === 0 ? MenuLanguage.tr("Orden terminada. Consulta el estado actualizado.") : MenuLanguage.tr("La orden necesita revisión. Consulta el registro de la acción.");
            root.refresh();
        }
    }
    Process {
        id: logReader
        command: ["python3", root.scripts + "/bwm-menu.py", "--shell-log"]
        stdout: StdioCollector { onStreamFinished: root.shellLog = text }
    }
    Process {
        id: catalogLoader
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(text);
                    if (result.error) root.catalogError = result.error;
                    else { root.catalogData = result; root.catalogReady = true; }
                } catch (e) { root.catalogError = MenuLanguage.tr("No se pudo leer el catálogo."); }
            }
        }
    }

    component Label: Text {
        color: root.look.foreground
        font.family: root.look.font
        font.pixelSize: 13
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
    }
    component Surface: Rectangle {
        color: root.look.surface
        radius: root.look.radius
        border.color: root.look.border
        border.width: 1
    }
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.preferredWidth: 180
            Layout.fillHeight: true
            color: root.look.surface
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 18
                spacing: 7
                RowLayout {
                    Layout.bottomMargin: 26
                    Label { text: "✦"; color: root.look.accent; font.pixelSize: 25 }
                    Label { text: "BWMenu"; font.pixelSize: 22; font.bold: true }
                }
                Repeater {
                    id: sidebarRepeater
                    model: root.pages
                    MenuButton {
                        id: navBtn
                        required property string modelData
                        required property int index
                        Layout.fillWidth: true
                        style: root.look
                        text: MenuLanguage.tr(modelData)
                        chosen: root.page === modelData || (modelData === "Skins" && root.page === "Añadir skins")
                        onClicked: root.switchPage(modelData, true)
                        Keys.onUpPressed: event => {
                            const prev = (index - 1 + sidebarRepeater.count) % sidebarRepeater.count;
                            root.page = root.pages[prev];
                            root.focusSidebarItem(prev);
                            event.accepted = true;
                        }
                        Keys.onDownPressed: event => {
                            const next = (index + 1) % sidebarRepeater.count;
                            root.page = root.pages[next];
                            root.focusSidebarItem(next);
                            event.accepted = true;
                        }
                        Keys.onRightPressed: event => {
                            root.switchPage(modelData, true);
                            event.accepted = true;
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                BwmMascot {
                    id: mascot
                    Layout.alignment: Qt.AlignHCenter
                    Layout.bottomMargin: 9
                    style: root.look
                    motionEnabled: root.visible
                }
                Label { text: root.previewMode ? MenuLanguage.tr("Vista previa") : root.look.skinName; color: root.look.accent; font.pixelSize: 11; Layout.fillWidth: true }
                Label { text: root.look.themeName; color: root.look.muted; font.pixelSize: 11; Layout.fillWidth: true }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 28
            spacing: 18
            RowLayout {
                Layout.fillWidth: true
                Label { text: MenuLanguage.tr(root.page); color: root.page === "Dependencias" ? root.dependencyInk : root.look.foreground; font.pixelSize: 26; font.bold: true; Layout.fillWidth: true }
                MenuButton { visible: root.page === "Skins"; style: root.look; text: MenuLanguage.tr("+ Añadir skins"); onClicked: root.openCatalog(false) }
                MenuButton { visible: root.page === "Añadir skins"; style: root.look; text: MenuLanguage.tr("Instaladas"); onClicked: root.switchPage("Skins", true) }
                MenuButton { id: closeButton; style: root.page === "Dependencias" ? root.dependencyStyle : root.look; text: "×"; enabled: !root.busy; onClicked: root.close(); Accessible.name: MenuLanguage.tr("Cerrar BWMenu"); ToolTip.text: MenuLanguage.tr("Cerrar"); ToolTip.visible: hovered }
            }
            Rectangle {
                visible: root.notice.length > 0
                Layout.fillWidth: true
                implicitHeight: noticeText.implicitHeight + 22
                radius: Math.min(root.look.radius, 10)
                color: root.look.selection
                Label { id: noticeText; anchors.fill: parent; anchors.margins: 11; text: (root.busy ? "◌  " : "") + root.notice; color: root.page === "Dependencias" ? Theme.ink(parent.color) : root.look.accent }
            }

            ScrollView {
                id: pageScroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                ColumnLayout {
                    id: pageContent
                    width: parent.width
                    spacing: 18

                    ColumnLayout {
                        visible: root.page === "Skins"
                        Layout.fillWidth: true
                        spacing: 18
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 3
                            columnSpacing: 14
                            Repeater {
                                id: skinRepeater
                                model: root.look.skins
                                SkinCard {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    skin: modelData
                                    style: root.look
                                    selected: modelData.id === root.selectedSkin
                                    active: modelData.id === root.look.skin
                                    health: (root.report.skins.find(s => s.id === modelData.id) || {}).versionHealth || ({state:"unknown", description:MenuLanguage.tr("Comprobando")})
                                    onChosen: root.selectedSkin = modelData.id
                                    onActivateRequested: root.applySelectedSkin()
                                    onMoveDelta: delta => {
                                        if (delta === -1 && index % 3 === 0) {
                                            root.focusSidebarItem(0);
                                            return;
                                        }
                                        const next = index + delta;
                                        if (next >= 0 && next < skinRepeater.count) root.focusSkinCard(next);
                                    }
                                    onFocusActions: {
                                        if (applySkinBtn.enabled) applySkinBtn.forceActiveFocus();
                                        else depsSkinBtn.forceActiveFocus();
                                    }
                                }
                            }
                        }
                        Surface {
                            Layout.fillWidth: true
                            implicitHeight: detailRow.implicitHeight + 32
                            RowLayout {
                                id: detailRow
                                anchors.fill: parent
                                anchors.margins: 16
                                spacing: 14
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 4
                                    Label { text: root.card.name || "…"; font.family: root.card.font || root.look.font; font.pixelSize: 18; font.bold: true; Layout.fillWidth: true }
                                    Label { text: (root.card.imitates || "").replace(/\s*\(.*\)/, ""); color: root.look.muted; Layout.fillWidth: true; font.pixelSize: 11; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                                }
                                MenuButton {
                                    id: applySkinBtn
                                    style: root.look
                                    primary: true
                                    text: root.selectedSkin === root.look.skin ? MenuLanguage.tr("Activa") : MenuLanguage.tr("Aplicar")
                                    enabled: !root.previewMode && !root.busy && !!root.selectedReport.ready && root.selectedSkin !== root.look.skin
                                    Keys.onUpPressed: event => { root.focusSelectedSkinCard(); event.accepted = true; }
                                    Keys.onLeftPressed: event => { root.focusSidebarItem(0); event.accepted = true; }
                                    Keys.onRightPressed: event => { depsSkinBtn.forceActiveFocus(); event.accepted = true; }
                                    onClicked: root.applySelectedSkin()
                                }
                                MenuButton {
                                    id: depsSkinBtn
                                    style: root.look
                                    text: MenuLanguage.tr("Dependencias")
                                    Keys.onUpPressed: event => { root.focusSelectedSkinCard(); event.accepted = true; }
                                    Keys.onLeftPressed: event => {
                                        if (applySkinBtn.enabled) applySkinBtn.forceActiveFocus();
                                        else root.focusSidebarItem(0);
                                        event.accepted = true;
                                    }
                                    onClicked: root.requirements(root.selectedSkin)
                                }
                            }
                        }
                    }

                    ColumnLayout {
                        visible: root.page === "Añadir skins"
                        Layout.fillWidth: true
                        spacing: 13
                        RowLayout {
                            Layout.fillWidth: true
                            TextField {
                                id: catalogSearchField
                                Layout.fillWidth: true
                                placeholderText: MenuLanguage.tr("Buscar skins…")
                                color: root.dependencyFieldInk
                                placeholderTextColor: root.dependencyFieldInk
                                font.family: root.look.font
                                font.pixelSize: 12
                                onTextChanged: root.catalogQuery = text
                                Keys.onDownPressed: event => {
                                    if (catalogRepeater.count > 0) catalogRepeater.itemAt(0).forceActiveFocus();
                                    event.accepted = true;
                                }
                                background: Rectangle { color: root.look.surface; radius: Math.min(root.look.radius, 6); border.color: catalogSearchField.activeFocus ? root.look.accent : root.look.border; border.width: catalogSearchField.activeFocus ? 2 : 1 }
                            }
                            MenuButton { style: root.look; text: MenuLanguage.tr("Actualizar"); enabled: !catalogLoader.running; onClicked: root.openCatalog(true) }
                            MenuButton { style: root.look; text: MenuLanguage.tr("Repositorio"); enabled: root.catalogData.repository.length > 0; onClicked: Qt.openUrlExternally(root.catalogData.repository) }
                            MenuButton { style: root.look; text: MenuLanguage.tr("Cómo publicar"); enabled: root.catalogData.publishingGuide.length > 0; onClicked: Qt.openUrlExternally(root.catalogData.publishingGuide) }
                        }
                        Label { visible: catalogLoader.running; text: MenuLanguage.tr("Consultando catálogo…"); color: root.look.muted; font.pixelSize: 11 }
                        Label { visible: root.catalogError.length > 0 || root.catalogData.warning.length > 0; text: root.catalogError || root.catalogData.warning; Layout.fillWidth: true; color: root.look.muted; font.pixelSize: 11 }
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 14
                            rowSpacing: 14
                            Repeater {
                                id: catalogRepeater
                                model: root.catalogSkins
                                CatalogCard {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    entry: modelData
                                    style: root.look
                                    onMoveDelta: delta => {
                                        if (delta === -1 && index % 2 === 0) { root.focusSidebarItem(0); return; }
                                        const next = index + delta;
                                        if (next < 0) { catalogSearchField.forceActiveFocus(); return; }
                                        if (next < catalogRepeater.count) {
                                            const item = catalogRepeater.itemAt(next);
                                            item.forceActiveFocus();
                                            root.revealItem(item);
                                        }
                                    }
                                    onOpenRequested: {
                                        if (modelData.installed) { root.selectedSkin = modelData.id; root.switchPage("Skins", true); }
                                        else if (!root.previewMode) Qt.openUrlExternally(modelData.installationUrl);
                                    }
                                }
                            }
                        }
                        Label { visible: !catalogLoader.running && !root.catalogSkins.length; text: root.catalogQuery ? MenuLanguage.tr("Sin skins para esta búsqueda.") : MenuLanguage.tr("Aún no hay skins adicionales publicadas."); color: root.look.muted }
                    }

                    SharedSettings {
                        id: sharedSettings
                        visible: root.page === "Ajustes"
                        Layout.fillWidth: true
                        scripts: root.scripts
                        style: root.look
                        previewMode: root.previewMode
                        onFocusSidebar: root.focusSidebarItem(1)
                        onRevealItem: item => root.revealItem(item)
                    }

                    ColumnLayout {
                        visible: root.page === "Estado"
                        Layout.fillWidth: true
                        spacing: 12
                        Repeater {
                            model: [
                                ["BWM", root.report.version || MenuLanguage.tr("Consultando…")],
                                [MenuLanguage.tr("Referencias de versiones"), root.report.referenceEnvironment?.recorded || MenuLanguage.tr("Sin fecha")],
                                [MenuLanguage.tr("Hyprland en ejecución"), root.report.hyprland?.version || MenuLanguage.tr("Sin conexión")],
                                [MenuLanguage.tr("Hyprland instalado"), root.report.installedHyprland || MenuLanguage.tr("Sin dato")],
                                [MenuLanguage.tr("Barra y paneles"), root.report.shellPids.length ? MenuLanguage.tr("En marcha · PID ") + root.report.shellPids.join(", ") : MenuLanguage.tr("Sin instancia detectada")],
                                [MenuLanguage.tr("Configuración"), root.report.hyprland?.version ? root.report.configErrors || MenuLanguage.tr("Sin errores detectados") : MenuLanguage.tr("Sin conexión")],
                                [MenuLanguage.tr("Carpeta de BWM"), root.report.repo || ""]]
                            Surface {
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: statusRow.implicitHeight + 28
                                RowLayout { id: statusRow; anchors.fill: parent; anchors.margins: 14; Label { text: modelData[0]; color: root.look.muted; Layout.preferredWidth: 190 } Label { text: modelData[1]; Layout.fillWidth: true } }
                            }
                        }
                    }

                    ColumnLayout {
                        visible: root.page === "Dependencias"
                        Layout.fillWidth: true
                        spacing: 10
                        Flow {
                            Layout.fillWidth: true
                            spacing: 7
                            MenuButton {
                                id: depCoreBtn
                                style: root.dependencyStyle
                                text: MenuLanguage.tr("Núcleo")
                                statusHealth: root.report.core.versionHealth || ({state:"unknown", description:MenuLanguage.tr("Comprobando")})
                                chosen: root.dependencyGroup === "core"
                                Keys.onLeftPressed: event => { root.focusSidebarItem(3); event.accepted = true; }
                                Keys.onRightPressed: event => { if (depSkinRepeater.count > 0) depSkinRepeater.itemAt(0).forceActiveFocus(); event.accepted = true; }
                                Keys.onDownPressed: event => { depSearchField.forceActiveFocus(); event.accepted = true; }
                                onClicked: root.dependencyGroup = "core"
                            }
                            Repeater {
                                id: depSkinRepeater
                                model: root.report.skins
                                MenuButton {
                                    required property var modelData
                                    required property int index
                                    style: root.dependencyStyle
                                    text: modelData.name
                                    statusHealth: modelData.versionHealth || ({state:"unknown", description:MenuLanguage.tr("Comprobando")})
                                    chosen: root.dependencyGroup === modelData.id
                                    Keys.onLeftPressed: event => {
                                        if (index === 0) depCoreBtn.forceActiveFocus();
                                        else depSkinRepeater.itemAt(index - 1).forceActiveFocus();
                                        event.accepted = true;
                                    }
                                    Keys.onRightPressed: event => {
                                        if (index + 1 < depSkinRepeater.count) depSkinRepeater.itemAt(index + 1).forceActiveFocus();
                                        event.accepted = true;
                                    }
                                    Keys.onDownPressed: event => { depSearchField.forceActiveFocus(); event.accepted = true; }
                                    onClicked: root.dependencyGroup = modelData.id
                                }
                            }
                        }
                        TextField {
                            id: depSearchField
                            Layout.fillWidth: true
                            placeholderText: MenuLanguage.tr("Buscar…")
                            color: root.dependencyFieldInk
                            placeholderTextColor: root.dependencyFieldInk
                            selectionColor: root.look.accent
                            selectedTextColor: root.look.onAccent
                            font.family: root.look.font
                            font.pixelSize: 12
                            onTextChanged: root.query = text
                            Keys.onUpPressed: event => { depCoreBtn.forceActiveFocus(); event.accepted = true; }
                            Keys.onDownPressed: event => { requirementsTable.focusRow(0); event.accepted = true; }
                            background: Rectangle { color: root.dependencyField; radius: Math.min(root.look.radius, 6); border.color: depSearchField.activeFocus ? root.look.accent : root.look.border; border.width: depSearchField.activeFocus ? 2 : 1 }
                        }
                        RowLayout {
                            spacing: 15
                            Repeater {
                                model: [{state:"ok", label:MenuLanguage.tr("Correcta")}, {state:"error", label:MenuLanguage.tr("Falta")}, {state:"newer", label:MenuLanguage.tr("Desactualizado")}]
                                RowLayout {
                                    required property var modelData
                                    spacing: 3
                                    StatusLight { state: modelData.state; description: modelData.label }
                                    Label { text: modelData.label; color: root.dependencyInk; font.pixelSize: 11 }
                                }
                            }
                        }
                        DependencyTable {
                            id: requirementsTable
                            Layout.fillWidth: true
                            rows: root.dependencies
                            style: root.dependencyStyle
                            fontFamily: root.look.font
                            onFocusAbove: depSearchField.forceActiveFocus()
                            onFocusSidebar: root.focusSidebarItem(3)
                            onRevealItem: item => root.revealItem(item)
                        }
                        MenuButton { visible: root.hasPlan(root.depGroup); style: root.dependencyStyle; text: root.showPlan ? MenuLanguage.tr("Ocultar comandos") : MenuLanguage.tr("Resolver incidencias"); onClicked: root.showPlan = !root.showPlan }
                        Rectangle {
                            visible: root.showPlan && root.hasPlan(root.depGroup)
                            Layout.fillWidth: true
                            radius: 6
                            color: root.dependencyField
                            implicitHeight: plan.implicitHeight + 28
                            Label { id: plan; width: parent.width - 28; anchors.left: parent.left; anchors.top: parent.top; anchors.margins: 14; text: root.planText(root.depGroup); color: root.dependencyFieldInk; font.pixelSize: 11 }
                        }
                    }

                    ColumnLayout {
                        visible: root.page === "Recuperación"
                        Layout.fillWidth: true
                        spacing: 14
                        MenuButton {
                            id: recRestartBtn
                            style: root.look
                            text: MenuLanguage.tr("Reiniciar barra y paneles")
                            primary: true
                            enabled: !root.previewMode && !root.busy && root.diagnosticsReady
                            Keys.onDownPressed: event => { recReloadBtn.forceActiveFocus(); event.accepted = true; }
                            Keys.onLeftPressed: event => { root.focusSidebarItem(4); event.accepted = true; }
                            onClicked: root.run(["python3", root.scripts + "/bwm-theme-manager.py", "set", root.report.current, "--restart-shell"], MenuLanguage.tr("Reiniciando barra y paneles…"))
                        }
                        MenuButton {
                            id: recReloadBtn
                            style: root.look
                            text: MenuLanguage.tr("Recargar configuración de Hyprland")
                            enabled: !root.previewMode && !root.busy
                            Keys.onUpPressed: event => { if (recRestartBtn.enabled) recRestartBtn.forceActiveFocus(); event.accepted = true; }
                            Keys.onDownPressed: event => { recLogBtn.forceActiveFocus(); event.accepted = true; }
                            Keys.onLeftPressed: event => { root.focusSidebarItem(4); event.accepted = true; }
                            onClicked: root.run(["hyprctl", "reload"], MenuLanguage.tr("Recargando configuración…"))
                        }
                        MenuButton {
                            id: recLogBtn
                            style: root.look
                            text: MenuLanguage.tr("Ver registro de la barra")
                            Keys.onUpPressed: event => { if (recReloadBtn.enabled) recReloadBtn.forceActiveFocus(); event.accepted = true; }
                            Keys.onDownPressed: event => { if (recConsoleBtn.enabled) recConsoleBtn.forceActiveFocus(); event.accepted = true; }
                            Keys.onLeftPressed: event => { root.focusSidebarItem(4); event.accepted = true; }
                            onClicked: logReader.running = true
                        }
                        MenuButton {
                            id: recConsoleBtn
                            style: root.look
                            text: MenuLanguage.tr("Abrir consola de rescate")
                            enabled: !root.previewMode && !root.busy
                            Keys.onUpPressed: event => { recLogBtn.forceActiveFocus(); event.accepted = true; }
                            Keys.onLeftPressed: event => { root.focusSidebarItem(4); event.accepted = true; }
                            onClicked: { Quickshell.execDetached(["python3", root.scripts + "/bwm-menu.py", "--open", "--tui"]); Qt.quit(); }
                        }
                        Label { text: root.actionOutput; visible: text.length > 0; Layout.fillWidth: true; color: root.look.muted; font.pixelSize: 11 }
                        Label { text: root.shellLog; visible: text.length > 0; Layout.fillWidth: true; color: root.look.muted; font.pixelSize: 11 }
                    }
                    ColumnLayout {
                        visible: root.page === "Ayuda"
                        Layout.fillWidth: true
                        spacing: 16
                        Label { text: MenuLanguage.tr("Consola de rescate\n\nbwm menu --open --tui\n\nSi cae Hyprland: Ctrl+Alt+F3, inicia sesión y ejecuta:\n\nbwm menu --tui\n\nActualizar: Ctrl+R · Cerrar o volver: Esc"); Layout.fillWidth: true; color: root.look.foreground; lineHeight: 1.4 }
                    }
                }
            }
        }
    }
}
