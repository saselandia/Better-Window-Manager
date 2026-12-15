import QtQuick
import Quickshell
import qs.services
import "AppSearchModel.js" as AppSearchModel

// The app library omarchy-shell gives its menu (shell.appLibrary), on top of BWM's AppSearch:
// sorted desktop entries, names, subtitles, icons and launching. Terminal apps open in the
// default terminal (bwm-terminal). Uninstalling from the menu is not offered (Gentoo packages
// are not removed from a menu).
QtObject {
    id: root

    // The menu re-reads its Apps rows on this (new or removed desktop entries)
    signal appsChanged()
    property int iconRevision: 0
    readonly property var watchedList: AppSearch.list
    onWatchedListChanged: appsChanged()

    function entryById(appId) {
        return AppSearch.list.find(e => e.id === appId) ?? null;
    }
    // Omarchy's ranking (services/AppSearch.js, MIT): name, id, generic name, keywords, acronyms
    function sortedEntries(query) {
        return AppSearchModel.sortedEntries(Array.from(AppSearch.list), query, null);
    }
    function entryName(entry) {
        return String(entry?.name ?? "");
    }
    function entrySubtext(entry) {
        return String(entry?.genericName || entry?.comment || "");
    }
    function iconSource(icon) {
        void root.iconRevision;
        const raw = String(icon || "").trim();
        if (!raw)
            return Quickshell.iconPath("image-missing");
        if (raw.startsWith("file://") || raw.startsWith("image://"))
            return raw;
        if (raw.startsWith("/"))
            return "file://" + raw;
        if (Quickshell.iconPath(raw, true).length > 0)
            return Quickshell.iconPath(raw, "image-missing");
        return Quickshell.iconPath(AppSearch.guessIcon(raw), "image-missing");
    }
    function launch(appId, label) {
        const entry = root.entryById(appId);
        if (!entry)
            return;
        AppSearch.launch(entry);
    }
    function remove(appId, label) {
        Quickshell.execDetached(["notify-send", "-a", "Menu", String(label || appId), "Uninstall it with your package manager (emerge --depclean / flatpak uninstall)."]);
    }
    function refreshIcons() {
        iconRevision += 1;
    }
}
