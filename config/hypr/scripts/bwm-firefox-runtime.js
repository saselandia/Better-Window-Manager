// SPDX-License-Identifier: GPL-2.0-or-later
// Loaded by Firefox AutoConfig. No debugger, network listener or browsing data.
(() => {
  const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
  const stateDir = PathUtils.join(home, ".local", "state", "bwm", "firefox");
  const source = PathUtils.join(stateDir, "theme.json");
  const profile = Services.dirsvc.get("ProfD", Ci.nsIFile).path;
  const receipt = PathUtils.join(profile, "bwm-firefox.json");
  const styles = Cc["@mozilla.org/content/style-sheet-service;1"].getService(Ci.nsIStyleSheetService);
  const extensionID = "pywalfox@frewacom.org";
  const nativeThemePref = "bwm.firefox.nativeTheme";
  const managedPref = "bwm.firefox.managedPywalfox";
  let previous = null, currentSheet = null, busy = false, native = false, stamp = null;

  AddonManager.addAddonListener({
    onEnabled(addon) {
      if (native && addon.type === "theme") Services.prefs.setStringPref(nativeThemePref, addon.id);
    },
  });

  async function apply(state) {
    if (state.version !== 1 || typeof state.native !== "boolean" || typeof state.css !== "string")
      throw new Error("Invalid BWM theme state");
    const entering = previous === null || native !== state.native;
    native = state.native;
    await AddonManager.readyPromise;
    const addon = await AddonManager.getAddonByID(extensionID);
    if (native) {
      // Remember the installed theme, rather than a snapshot of its colours/images.
      const selected = Services.prefs.getStringPref(nativeThemePref,
        Services.prefs.getStringPref("extensions.activeThemeID", "default-theme@mozilla.org"));
      if (addon && !addon.userDisabled && !addon.appDisabled) {
        Services.prefs.setBoolPref(managedPref, true);
        await addon.disable();
      }
      if (entering) {
        let theme = await AddonManager.getAddonByID(selected);
        if (!theme || theme.type !== "theme") theme = await AddonManager.getAddonByID("default-theme@mozilla.org");
        if (theme) {
          // theme.reset() alone falls back to default. Re-enable the actual selected package.
          if (!theme.userDisabled) await theme.disable();
          await theme.enable();
        }
      }
    } else if (addon && Services.prefs.getBoolPref(managedPref, false)) {
      await addon.enable();
      Services.prefs.setBoolPref(managedPref, false);
    }
    const next = native || !state.css ? null : Services.io.newURI("data:text/css;charset=utf-8," + encodeURIComponent(state.css));
    // Register the new stylesheet before removing the previous one.
    if (next && (!currentSheet || next.spec !== currentSheet.spec)) styles.loadAndRegisterSheet(next, styles.USER_SHEET);
    if (currentSheet && (!next || next.spec !== currentSheet.spec)) styles.unregisterSheet(currentSheet, styles.USER_SHEET);
    currentSheet = next;
    await IOUtils.writeJSON(receipt, {version: 1, generation: state.generation, native, pid: Services.appinfo.processID});
  }

  async function tick() {
    if (busy) return;
    busy = true;
    try {
      const info = await IOUtils.stat(source);
      const nextStamp = `${info.lastModified}:${info.size}`;
      if (nextStamp === stamp) return;
      const state = await IOUtils.readJSON(source);
      if (state.generation !== previous) {
        await apply(state);
        previous = state.generation;
      }
      stamp = nextStamp;
    } catch (error) {
      if (error.name !== "NotFoundError") console.error("BWM Firefox:", error);
    } finally { busy = false; }
  }
  const timer = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
  Services.obs.addObserver({observe() { timer.cancel(); }}, "quit-application");
  // A single small local file, shared by all browser windows; no per-window watchers.
  timer.initWithCallback(tick, 1000, Ci.nsITimer.TYPE_REPEATING_SLACK);
  Services.obs.addObserver({observe() { tick(); }}, "browser-delayed-startup-finished");
})();
