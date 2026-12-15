/* ==============================================================================
 * BWM Live Theme Loader for Spotify (Spicetify theme.js)
 *
 * Watches colors.css and user.css served from Spotify's xpui directory and
 * updates live <style> tags in-place whenever the skin, wallpaper, or theme
 * changes — without ever closing, killing, or restarting Spotify.
 * ============================================================================== */
(function bwmLiveTheme() {
    if (window.__bwmLiveThemeLoaded) return;
    window.__bwmLiveThemeLoaded = true;

    const COLORS_STYLE_ID = "bwm-live-colors";
    const USER_STYLE_ID = "bwm-live-user";
    const VISIBLE_INTERVAL_MS = 1500;
    const HIDDEN_INTERVAL_MS = 6000;

    let lastColors = null;
    let lastUser = null;
    let busy = false;
    let timer = null;

    function ensureStyle(id) {
        let el = document.getElementById(id);
        if (!el) {
            el = document.createElement("style");
            el.id = id;
            (document.head || document.documentElement).appendChild(el);
        }
        return el;
    }

    function disableStaticUserCSS() {
        const links = document.querySelectorAll("link.userCSS, link[href^='colors.css'], link[href^='user.css']");
        for (const link of links) {
            if (!link.disabled) link.disabled = true;
        }
    }

    function applyMetadata(cssText) {
        const m = cssText.match(/\/\*\s*bwm-skin:\s*([a-z0-9_-]+)\s*\|\s*bwm-mode:\s*(dark|light)\s*\*\//i);
        if (!m) return;
        const root = document.documentElement;
        root.dataset.bwmSkin = m[1].toLowerCase();
        root.dataset.bwmMode = m[2].toLowerCase();
    }

    async function fetchFresh(path) {
        const resp = await fetch(`${path}?bwm=${Date.now()}`, { cache: "no-store" });
        if (!resp.ok) return null;
        const text = await resp.text();
        return text && text.trim().length > 0 ? text : null;
    }

    async function syncNow() {
        if (busy) return;
        busy = true;
        try {
            const [colorsText, userText] = await Promise.all([
                fetchFresh("colors.css"),
                fetchFresh("user.css"),
            ]);
            if (colorsText === null || userText === null) return;

            const changed = colorsText !== lastColors || userText !== lastUser;
            if (!changed) return;

            const colorsEl = ensureStyle(COLORS_STYLE_ID);
            const userEl = ensureStyle(USER_STYLE_ID);

            if (colorsText !== lastColors) {
                colorsEl.textContent = colorsText;
                lastColors = colorsText;
            }
            if (userText !== lastUser) {
                userEl.textContent = userText;
                lastUser = userText;
                applyMetadata(userText);
            }

            // Keep live style tags last in <head> so cascade overrides Spotify defaults
            const head = document.head || document.documentElement;
            if (colorsEl.parentNode === head && head.lastElementChild !== userEl) {
                head.appendChild(colorsEl);
                head.appendChild(userEl);
            }

            // Disable static <link class="userCSS"> once live styles are active so rules
            // from a previous skin (e.g. Retro border-radius: 0) never linger.
            disableStaticUserCSS();
        } catch (_) {
            // Transient error while spicetify refresh writes files; retry on next tick.
        } finally {
            busy = false;
        }
    }

    function schedule() {
        if (timer) clearTimeout(timer);
        const delay = document.hidden ? HIDDEN_INTERVAL_MS : VISIBLE_INTERVAL_MS;
        timer = setTimeout(async () => {
            await syncNow();
            schedule();
        }, delay);
    }

    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) syncNow();
        schedule();
    });

    window.addEventListener("focus", () => {
        syncNow();
    });

    // Initial sync after DOM is ready
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", () => {
            syncNow().finally(schedule);
        }, { once: true });
    } else {
        syncNow().finally(schedule);
    }
})();
