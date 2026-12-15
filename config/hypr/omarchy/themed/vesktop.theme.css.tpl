/**
 * @name BWM Omarchy TUI
 * @author BWM
 * @version 2.1.0
 * @description Estilo Retro de BWM: Discord como una terminal de Omarchy (monoespaciada, sin redondeos, paneles enmarcados, selección invertida). Colores del tema Retro activo.
 */

/* ==============================================================================
 * Omarchy no tematiza Discord (es una web app) y omarchy-theme-hook sólo cambia colores
 * cargando un CSS remoto; este tema es propio de BWM y se genera con cada tema Retro
 * (bwm_omarchy.apply_vesktop) desde ~/.local/state/bwm/omarchy/colors.toml.
 * ============================================================================== */

:root {
    --bwm-bg: {{ background }};
    --bwm-bg-dark: {{ dark_background }};
    --bwm-bg-darker: {{ darker_background }};
    --bwm-bg-light: {{ lighter_background }};
    --bwm-fg: {{ foreground }};
    --bwm-fg-dim: {{ dark_foreground }};
    --bwm-fg-bright: {{ bright_foreground }};
    --bwm-muted: {{ muted }};
    --bwm-accent: {{ accent }};
    --bwm-selection: {{ selection }};
    --bwm-red: {{ red }};
    --bwm-green: {{ green }};
    --bwm-yellow: {{ yellow }};
    --bwm-blue: {{ blue }};
    --bwm-cyan: {{ cyan }};
    --bwm-magenta: {{ magenta }};
    --bwm-hover: color-mix(in srgb, var(--bwm-accent) 10%, transparent);
    --bwm-active: color-mix(in srgb, var(--bwm-accent) 18%, transparent);
    --bwm-border-faint: color-mix(in srgb, var(--bwm-muted) 45%, transparent);
    --bwm-border-subtle: color-mix(in srgb, var(--bwm-muted) 75%, transparent);
    /* Fallbacks for symbols, CJK and kaomoji the monospace font lacks, then colour emoji */
    --bwm-font: "JetBrainsMono Nerd Font", "Noto Sans Mono", "DejaVu Sans Mono", "Noto Sans",
        "Noto Sans Symbols 2", "Noto Sans Symbols", "DejaVu Sans", "FreeSerif", "Noto Color Emoji", monospace;
}

/* Excluir .custom-user-profile-theme para no romper los perfiles personalizados de Nitro.
   Incluir html.visual-refresh y #app-mount para ganar a .theme-darker / .theme-onyx sin !important. */
:root,
html,
body,
html:is(.theme-dark, .theme-light, [class*="theme-dark"], [class*="theme-light"]),
html.visual-refresh:is(.theme-dark, .theme-light, [class*="theme-dark"], [class*="theme-light"]),
.theme-dark:not(.custom-user-profile-theme),
.theme-light:not(.custom-user-profile-theme),
#app-mount :is(.theme-dark, .theme-light, [class*="theme-dark"], [class*="theme-light"]):not(.custom-user-profile-theme) {
    /* Fondos (Visual Refresh 2025/2026 + variables clásicas) */
    --app-frame-background: var(--bwm-bg-darker) !important;
    --app-frame-border: var(--bwm-border-subtle) !important;
    --background-base-lowest: var(--bwm-bg-darker) !important;
    --background-base-lower: var(--bwm-bg-dark) !important;
    --background-base-low: var(--bwm-bg) !important;
    --background-surface-high: var(--bwm-bg-light) !important;
    --background-surface-higher: var(--bwm-bg-light) !important;
    --background-surface-highest: var(--bwm-selection) !important;

    --bg-base-primary: var(--bwm-bg) !important;
    --bg-base-secondary: var(--bwm-bg-dark) !important;
    --bg-base-tertiary: var(--bwm-bg-darker) !important;
    --bg-surface-raised: var(--bwm-bg-light) !important;
    --bg-surface-raised-hover: var(--bwm-selection) !important;
    --bg-surface-overlay: var(--bwm-bg-dark) !important;
    --bg-surface-overlay-tmp: var(--bwm-bg-dark) !important;
    --bg-brand: var(--bwm-accent) !important;
    --background-brand: var(--bwm-accent) !important;

    --background-primary: var(--bwm-bg) !important;
    --background-secondary: var(--bwm-bg-dark) !important;
    --background-secondary-alt: var(--bwm-bg-dark) !important;
    --background-tertiary: var(--bwm-bg-darker) !important;
    --background-accent: var(--bwm-selection) !important;
    --background-floating: var(--bwm-bg-dark) !important;
    --background-nested-floating: var(--bwm-bg-dark) !important;
    --background-mobile-primary: var(--bwm-bg) !important;
    --background-mobile-secondary: var(--bwm-bg-dark) !important;
    --chat-background-default: var(--bwm-bg) !important;
    --home-background: var(--bwm-bg) !important;
    --channeltextarea-background: var(--bwm-bg-darker) !important;
    --modal-background: var(--bwm-bg) !important;
    --modal-footer-background: var(--bwm-bg-dark) !important;
    --card-background-default: var(--bwm-bg-dark) !important;
    --card-primary-bg: var(--bwm-bg-dark) !important;
    --card-secondary-bg: var(--bwm-bg-light) !important;
    --activity-card-background: var(--bwm-bg-dark) !important;
    --deprecated-card-bg: var(--bwm-bg-dark) !important;
    --embed-background: var(--bwm-bg-darker) !important;
    --background-code: var(--bwm-bg-darker) !important;
    --spoiler-hidden-background: var(--bwm-selection) !important;
    --spoiler-hidden-background-hover: var(--bwm-bg-light) !important;
    --spoiler-revealed-background: var(--bwm-bg-dark) !important;
    --background-scrim: rgba(0, 0, 0, 0.7) !important;
    --background-scrim-lightbox: rgba(0, 0, 0, 0.88) !important;

    /* Modificadores translúcidos */
    --bg-mod-faint: color-mix(in srgb, var(--bwm-accent) 6%, transparent) !important;
    --bg-mod-subtle: var(--bwm-hover) !important;
    --bg-mod-strong: var(--bwm-active) !important;
    --background-mod-muted: color-mix(in srgb, var(--bwm-accent) 6%, transparent) !important;
    --background-mod-subtle: var(--bwm-hover) !important;
    --background-mod-normal: var(--bwm-active) !important;
    --background-mod-strong: color-mix(in srgb, var(--bwm-accent) 24%, transparent) !important;
    --background-modifier-hover: var(--bwm-hover) !important;
    --background-modifier-active: var(--bwm-active) !important;
    --background-modifier-selected: var(--bwm-selection) !important;
    --background-modifier-accent: var(--bwm-border-subtle) !important;

    /* Mensajes y reacciones */
    --background-message-hover: color-mix(in srgb, var(--bwm-accent) 5%, transparent) !important;
    --message-background-hover: color-mix(in srgb, var(--bwm-accent) 5%, transparent) !important;
    --background-mentioned: color-mix(in srgb, var(--bwm-yellow) 9%, transparent) !important;
    --background-mentioned-hover: color-mix(in srgb, var(--bwm-yellow) 14%, transparent) !important;
    --message-mentioned-background-default: color-mix(in srgb, var(--bwm-yellow) 9%, transparent) !important;
    --message-mentioned-background-hover: color-mix(in srgb, var(--bwm-yellow) 14%, transparent) !important;
    --message-highlight-background-default: color-mix(in srgb, var(--bwm-accent) 10%, transparent) !important;
    --message-highlight-background-hover: color-mix(in srgb, var(--bwm-accent) 15%, transparent) !important;
    --message-reacted-background-default: color-mix(in srgb, var(--bwm-accent) 18%, transparent) !important;
    --message-reacted-text-default: var(--bwm-fg-bright) !important;
    --mention-foreground: var(--bwm-yellow) !important;
    --mention-background: color-mix(in srgb, var(--bwm-yellow) 15%, transparent) !important;
    --reaction-background-default: var(--bwm-bg-dark) !important;
    --reaction-background-hover: var(--bwm-bg-light) !important;
    --reaction-background-active: var(--bwm-selection) !important;
    --reaction-background-reacted-default: color-mix(in srgb, var(--bwm-accent) 18%, transparent) !important;
    --reaction-background-reacted-hover: color-mix(in srgb, var(--bwm-accent) 26%, transparent) !important;
    --reaction-border-default: var(--bwm-border-subtle) !important;
    --reaction-border-hover: var(--bwm-accent) !important;
    --reaction-border-active: var(--bwm-accent) !important;
    --reaction-border-reacted-default: var(--bwm-accent) !important;
    --reaction-text-default: var(--bwm-fg) !important;
    --reaction-text-hover: var(--bwm-fg-bright) !important;
    --reaction-text-active: var(--bwm-fg-bright) !important;
    --reaction-text-reacted-default: var(--bwm-fg-bright) !important;

    /* Entradas de texto */
    --input-background: var(--bwm-bg-darker) !important;
    --input-background-default: var(--bwm-bg-darker) !important;
    --input-border-default: var(--bwm-border-subtle) !important;
    --input-border-hover: var(--bwm-accent) !important;
    --input-border-active: var(--bwm-accent) !important;
    --input-text-default: var(--bwm-fg) !important;
    --input-placeholder-text-default: var(--bwm-fg-dim) !important;
    --input-icon-default: var(--bwm-fg-dim) !important;
    --channel-text-area-placeholder: var(--bwm-fg-dim) !important;

    /* Acento y controles */
    --brand-260: var(--bwm-accent) !important;
    --brand-360: var(--bwm-accent) !important;
    --brand-500: var(--bwm-accent) !important;
    --brand-560: var(--bwm-accent) !important;
    --brand-600: var(--bwm-accent) !important;
    --brand-experiment: var(--bwm-accent) !important;
    --brand-experiment-500: var(--bwm-accent) !important;
    --brand-experiment-560: var(--bwm-accent) !important;
    --brand-experiment-600: var(--bwm-accent) !important;
    --blurple-50: var(--bwm-accent) !important;
    --control-brand-foreground: var(--bwm-accent) !important;
    --control-brand-foreground-new: var(--bwm-accent) !important;

    --control-primary-background-default: var(--bwm-accent) !important;
    --control-primary-background-hover: color-mix(in srgb, var(--bwm-accent) 85%, var(--bwm-fg-bright)) !important;
    --control-primary-background-active: color-mix(in srgb, var(--bwm-accent) 75%, var(--bwm-bg)) !important;
    --control-primary-border-default: var(--bwm-accent) !important;
    --control-primary-border-hover: var(--bwm-accent) !important;
    --control-primary-border-active: var(--bwm-accent) !important;
    --control-primary-text-default: var(--bwm-bg) !important;
    --control-primary-text-hover: var(--bwm-bg) !important;
    --control-primary-text-active: var(--bwm-bg) !important;
    --control-primary-icon-default: var(--bwm-bg) !important;
    --control-primary-icon-hover: var(--bwm-bg) !important;
    --control-primary-icon-active: var(--bwm-bg) !important;

    --control-secondary-background-default: var(--bwm-bg-light) !important;
    --control-secondary-background-hover: var(--bwm-selection) !important;
    --control-secondary-background-active: var(--bwm-selection) !important;
    --control-secondary-border-default: var(--bwm-border-subtle) !important;
    --control-secondary-border-hover: var(--bwm-accent) !important;
    --control-secondary-border-active: var(--bwm-accent) !important;
    --control-secondary-text-default: var(--bwm-fg) !important;
    --control-secondary-text-hover: var(--bwm-fg-bright) !important;
    --control-secondary-text-active: var(--bwm-fg-bright) !important;
    --control-secondary-icon-default: var(--bwm-fg-dim) !important;
    --control-secondary-icon-hover: var(--bwm-fg) !important;
    --control-secondary-icon-active: var(--bwm-fg) !important;

    --control-icon-only-background-hover: var(--bwm-hover) !important;
    --control-icon-only-background-active: var(--bwm-active) !important;
    --control-icon-only-border-hover: transparent !important;
    --control-icon-only-border-active: transparent !important;
    --control-icon-only-icon-default: var(--bwm-fg-dim) !important;
    --control-icon-only-icon-hover: var(--bwm-fg) !important;
    --control-icon-only-icon-active: var(--bwm-accent) !important;

    --control-critical-primary-background-default: var(--bwm-red) !important;
    --control-critical-primary-background-hover: color-mix(in srgb, var(--bwm-red) 85%, var(--bwm-fg-bright)) !important;
    --control-critical-primary-background-active: color-mix(in srgb, var(--bwm-red) 75%, var(--bwm-bg)) !important;
    --control-critical-primary-text-default: var(--bwm-bg) !important;
    --control-critical-primary-text-hover: var(--bwm-bg) !important;
    --control-critical-primary-text-active: var(--bwm-bg) !important;
    --control-critical-primary-icon-default: var(--bwm-bg) !important;
    --control-critical-primary-icon-hover: var(--bwm-bg) !important;
    --control-critical-primary-icon-active: var(--bwm-bg) !important;
    --control-critical-secondary-background-default: var(--bwm-bg-light) !important;
    --control-critical-secondary-background-hover: var(--bwm-selection) !important;
    --control-critical-secondary-text-default: var(--bwm-red) !important;
    --control-critical-secondary-text-hover: var(--bwm-red) !important;
    --control-critical-secondary-icon-default: var(--bwm-red) !important;
    --control-critical-secondary-icon-hover: var(--bwm-red) !important;

    --control-connect-background-default: var(--bwm-green) !important;
    --control-connect-background-hover: color-mix(in srgb, var(--bwm-green) 85%, var(--bwm-fg-bright)) !important;
    --control-connect-background-active: color-mix(in srgb, var(--bwm-green) 75%, var(--bwm-bg)) !important;
    --control-connect-text-default: var(--bwm-bg) !important;
    --control-connect-text-hover: var(--bwm-bg) !important;
    --control-connect-text-active: var(--bwm-bg) !important;
    --control-connect-icon-default: var(--bwm-bg) !important;
    --control-connect-icon-hover: var(--bwm-bg) !important;
    --control-connect-icon-active: var(--bwm-bg) !important;

    --badge-background-default: var(--bwm-accent) !important;
    --badge-text-default: var(--bwm-bg) !important;
    --badge-expressive-background-default: var(--bwm-accent) !important;
    --badge-expressive-text-default: var(--bwm-bg) !important;

    /* Texto e iconos */
    --header-primary: var(--bwm-fg-bright) !important;
    --header-secondary: var(--bwm-fg-dim) !important;
    --text-default: var(--bwm-fg) !important;
    --text-normal: var(--bwm-fg) !important;
    --text-primary: var(--bwm-fg) !important;
    --text-secondary: var(--bwm-fg-dim) !important;
    --text-subtle: var(--bwm-fg-dim) !important;
    --text-tertiary: var(--bwm-fg-dim) !important;
    --text-muted: var(--bwm-fg-dim) !important;
    --chat-text-muted: var(--bwm-fg-dim) !important;
    --text-strong: var(--bwm-fg-bright) !important;
    --text-link: var(--bwm-cyan) !important;
    --text-brand: var(--bwm-accent) !important;
    --text-positive: var(--bwm-green) !important;
    --text-warning: var(--bwm-yellow) !important;
    --text-danger: var(--bwm-red) !important;
    --text-feedback-critical: var(--bwm-red) !important;
    --text-feedback-info: var(--bwm-cyan) !important;
    --text-feedback-positive: var(--bwm-green) !important;
    --text-feedback-warning: var(--bwm-yellow) !important;
    --channels-default: var(--bwm-fg-dim) !important;
    --channel-icon: var(--bwm-fg-dim) !important;
    --interactive-normal: var(--bwm-fg-dim) !important;
    --interactive-hover: var(--bwm-fg) !important;
    --interactive-active: var(--bwm-accent) !important;
    --interactive-muted: var(--bwm-muted) !important;
    --interactive-background-hover: var(--bwm-hover) !important;
    --interactive-background-active: var(--bwm-active) !important;
    --interactive-background-selected: var(--bwm-selection) !important;
    --interactive-text-default: var(--bwm-fg-dim) !important;
    --interactive-text-hover: var(--bwm-fg) !important;
    --interactive-text-active: var(--bwm-accent) !important;
    --interactive-icon-default: var(--bwm-fg-dim) !important;
    --interactive-icon-hover: var(--bwm-fg) !important;
    --interactive-icon-active: var(--bwm-accent) !important;
    --icon-default: var(--bwm-fg-dim) !important;
    --icon-strong: var(--bwm-fg) !important;
    --icon-subtle: var(--bwm-fg-dim) !important;
    --icon-muted: var(--bwm-muted) !important;

    /* Switches, checkboxes, sliders */
    --switch-background-default: var(--bwm-bg-light) !important;
    --switch-background-hover: var(--bwm-selection) !important;
    --switch-background-selected-default: var(--bwm-accent) !important;
    --switch-background-selected-hover: var(--bwm-accent) !important;
    --switch-border-default: var(--bwm-border-subtle) !important;
    --switch-border-hover: var(--bwm-accent) !important;
    --switch-thumb-background-default: var(--bwm-fg) !important;
    --switch-thumb-background-selected-default: var(--bwm-bg) !important;
    --checkbox-background-default: var(--bwm-bg-light) !important;
    --checkbox-background-hover: var(--bwm-selection) !important;
    --checkbox-background-selected-default: var(--bwm-accent) !important;
    --checkbox-background-selected-hover: var(--bwm-accent) !important;
    --checkbox-border-default: var(--bwm-border-subtle) !important;
    --checkbox-icon-active: var(--bwm-bg) !important;
    --radio-background-default: var(--bwm-bg-light) !important;
    --radio-background-hover: var(--bwm-selection) !important;
    --radio-background-selected-default: var(--bwm-accent) !important;
    --radio-thumb-background-active: var(--bwm-bg) !important;
    --slider-track-background: var(--bwm-bg-light) !important;
    --progressbar-track-background: var(--bwm-bg-light) !important;
    --progressbar-indicator-background: var(--bwm-accent) !important;

    /* Perfiles estándar */
    --user-profile-overlay-background: var(--bwm-bg-dark) !important;
    --user-profile-overlay-background-hover: var(--bwm-hover) !important;
    --user-profile-background-hover: var(--bwm-hover) !important;
    --user-profile-border: var(--bwm-border-subtle) !important;
    --user-profile-toolbar-background: var(--bwm-bg-darker) !important;
    --user-profile-toolbar-border: var(--bwm-border-subtle) !important;
    --user-profile-note-background-focus: var(--bwm-bg-darker) !important;

    /* Bordes, estados y sombras discretas para flotantes */
    --border-faint: var(--bwm-border-faint) !important;
    --border-muted: var(--bwm-border-faint) !important;
    --border-subtle: var(--bwm-border-subtle) !important;
    --border-normal: var(--bwm-muted) !important;
    --border-strong: var(--bwm-accent) !important;
    --border-focus: var(--bwm-accent) !important;
    --status-positive: var(--bwm-green) !important;
    --status-online: var(--bwm-green) !important;
    --status-idle: var(--bwm-yellow) !important;
    --status-dnd: var(--bwm-red) !important;
    --status-offline: var(--bwm-muted) !important;
    --status-warning: var(--bwm-yellow) !important;
    --status-danger: var(--bwm-red) !important;
    --info-positive-foreground: var(--bwm-green) !important;
    --info-warning-foreground: var(--bwm-yellow) !important;
    --info-danger-foreground: var(--bwm-red) !important;
    --button-danger-background: var(--bwm-red) !important;
    --button-positive-background: var(--bwm-green) !important;
    --scrollbar-auto-thumb: var(--bwm-muted) !important;
    --scrollbar-auto-track: transparent !important;
    --scrollbar-thin-thumb: var(--bwm-muted) !important;
    --scrollbar-thin-track: transparent !important;

    /* Tipografía y formas TUI */
    --font-primary: var(--bwm-font) !important;
    --font-display: var(--bwm-font) !important;
    --font-headline: var(--bwm-font) !important;
    --font-code: var(--bwm-font) !important;
    --radius-xs: 0 !important;
    --radius-sm: 0 !important;
    --radius-md: 0 !important;
    --radius-lg: 0 !important;
    --radius-xl: 0 !important;
    --radius-xxl: 0 !important;
    --radius-round: 0 !important;
    --custom-border-radius: 0 !important;

    /* Elevación TUI: paneles planos, pero popouts y diálogos con relieve real */
    --elevation-stroke: 0 0 0 1px var(--bwm-border-subtle) !important;
    --elevation-low: 0 1px 0 rgba(0, 0, 0, 0.35) !important;
    --elevation-medium: 0 4px 12px rgba(0, 0, 0, 0.45) !important;
    --elevation-high: 0 10px 26px rgba(0, 0, 0, 0.60) !important;
    --shadow-border: 0 0 0 1px var(--bwm-border-subtle) !important;
    --shadow-ledge: 0 1px 0 rgba(0, 0, 0, 0.35) !important;
    --shadow-low: 0 2px 6px rgba(0, 0, 0, 0.35) !important;
    --shadow-medium: 0 6px 16px rgba(0, 0, 0, 0.45) !important;
    --shadow-high: 0 10px 28px rgba(0, 0, 0, 0.60) !important;
}

/* ------------------------------------------------------------------ Base TUI */
*, *::before, *::after {
    font-family: var(--bwm-font) !important;
    border-radius: 0 !important;
}

html,
body,
#app-mount {
    background-color: var(--bwm-bg-darker);
}

/* Ocultar únicamente arte decorativo promocional/collectibles — NUNCA ocultar
   [class*="nameplate"] porque el propio miembro en la lista lleva la clase nameplated_*! */
svg[class*="avatarDecoration"],
img[class*="avatarDecoration"],
img[src*="/collectibles/nameplates/"],
video[src*="/collectibles/nameplates/"],
[class*="profileEffects_"],
[class*="upsell"],
[class*="premiumPromo"],
[class*="giftButton"],
[class*="nitroWheel"] {
    display: none !important;
}

/* Limpiar el fondo del nameplate en filas de miembros/DMs manteniendo al usuario siempre visible */
[class*="nameplated_"] {
    background: transparent !important;
    background-image: none !important;
}

/* Asegurar que los nombres con Display Name Styles (gradientes / efectos) nunca se vuelvan invisibles */
[class*="member_"] [style*="--custom-display-name-styles-"],
[class*="channel_"] [style*="--custom-display-name-styles-"] {
    --custom-display-name-styles-main-color: currentColor;
}

::selection {
    background: var(--bwm-accent);
    color: var(--bwm-bg);
}

/* Avatares (miembros, voz, DMs, chat, cuenta), iconos de servidores y carpetas completamente cuadrados */
img, [class*="avatar"], [class*="icon_"], [class*="wrapper_"] svg foreignObject {
    border-radius: 0 !important;
}
svg mask rect, svg mask circle { rx: 0 !important; ry: 0 !important; }
nav[class*="guilds_"] svg foreignObject,
[class*="members_"] svg foreignObject,
[class*="membersWrap_"] svg foreignObject,
[class*="member_"] svg foreignObject,
[class*="privateChannels_"] svg foreignObject,
[class*="voiceUser_"] svg foreignObject,
section[class*="panels_"] svg foreignObject,
[class*="avatar_"] svg foreignObject,
[class*="wrapper_"] svg[class*="mask_"] foreignObject {
    mask: none !important;
    -webkit-mask: none !important;
    border-radius: 0 !important;
}
nav[class*="guilds_"] [class*="wrapper_"],
nav[class*="guilds_"] [class*="childWrapper_"],
nav[class*="guilds_"] [class*="folderIconWrapper_"],
nav[class*="guilds_"] [class*="closedFolderIconWrapper_"],
nav[class*="guilds_"] [class*="folderPreviewWrapper_"],
nav[class*="guilds_"] [class*="expandedFolderBackground_"],
nav[class*="guilds_"] [class*="circleIconButton_"],
nav[class*="guilds_"] img,
[class*="members_"] [class*="avatar_"],
[class*="members_"] img[class*="avatar_"],
[class*="member_"] [class*="avatar_"],
[class*="voiceUser_"] [class*="avatar_"],
[class*="avatarStack_"] img {
    border-radius: 0 !important;
    clip-path: none !important;
}

/* ------------------------------------------------------------------ Paneles (ventanas de una terminal) */
nav[class*="guilds_"],
nav[class*="guilds_"] [class*="scroller_"] {
    background-color: var(--bwm-bg-darker);
    border-right: 1px solid var(--bwm-border-subtle);
}

div[class*="sidebar_"] {
    border-right: 1px solid var(--bwm-border-subtle);
}

[class*="sidebarList_"],
[class*="privateChannels_"] {
    background-color: var(--bwm-bg-dark);
}

[class*="membersWrap_"],
[class*="members_"],
aside[class*="profilePanel"]:not(.custom-user-profile-theme) {
    background-color: var(--bwm-bg-dark);
}

[class*="membersWrap_"],
aside[class*="profilePanel"] {
    border-left: 1px solid var(--bwm-border-subtle);
}

main[class*="chatContent_"] {
    background-color: var(--bwm-bg);
}

section[class*="title_"][class*="container_"] {
    background-color: var(--bwm-bg-dark);
    border-bottom: 1px solid var(--bwm-border-subtle);
}

section[class*="panels_"] {
    background-color: var(--bwm-bg-darker);
    border-top: 1px solid var(--bwm-border-subtle);
}

/* Caja de cuenta inferior plana (sin nameplate detrás) manteniendo texto visible */
section[class*="panels_"] > div,
section[class*="panels_"] [class*="container_"] {
    background-color: var(--bwm-bg-darker);
    background-image: none;
    border-color: var(--bwm-border-subtle);
}

section[class*="panels_"] video,
section[class*="panels_"] img[src*="/collectibles/nameplates/"],
section[class*="panels_"] [class*="videoContainer"] {
    display: none !important;
}

/* Cabeceras de categoría como títulos de panel de TUI: ── CANALES ── */
[class*="containerDefault_"] h3,
[class*="mainContent_"] h3[class*="name_"],
h2[class*="membersGroup_"],
h3[class*="membersGroup_"],
[class*="membersGroup_"] {
    color: var(--bwm-accent) !important;
    text-transform: uppercase !important;
    letter-spacing: 0.08em !important;
}
h2[class*="membersGroup_"],
h3[class*="membersGroup_"] {
    display: flex !important;
    align-items: center !important;
    gap: 6px !important;
}
h2[class*="membersGroup_"]::before,
h3[class*="membersGroup_"]::before {
    content: "──";
    color: var(--bwm-muted);
    flex-shrink: 0;
}

/* ------------------------------------------------------------------ Selección invertida (como en una TUI) */
[class*="modeSelected_"] [class*="link_"],
[class*="selected_"] > [class*="link_"],
[class*="interactiveSelected_"],
[class*="selected_"][class*="interactive_"],
[class*="channel_"][class*="selected_"] [class*="interactive_"] {
    background: var(--bwm-accent) !important;
    box-shadow: none !important;
}

[class*="modeSelected_"] [class*="link_"] *,
[class*="selected_"] > [class*="link_"] *,
[class*="interactiveSelected_"] *,
[class*="channel_"][class*="selected_"] [class*="interactive_"] * {
    color: var(--bwm-bg) !important;
    -webkit-text-fill-color: var(--bwm-bg) !important;
    background-image: none !important;
    fill: var(--bwm-bg) !important;
}

[class*="modeUnread"] [class*="name_"] { color: var(--bwm-fg-bright) !important; }
/* Sólo el indicador pequeño de canal no leído, nunca las barras flotantes unreadTop/unreadBottom del sidebar */
[class*="modeUnread"] [class*="unread_"],
[class*="modeUnreadImportant"] [class*="unread_"] {
    background: var(--bwm-accent) !important;
    width: 3px !important;
}
[class*="pill_"] [class*="item_"] { background: var(--bwm-accent) !important; border-radius: 0 !important; }

/* ------------------------------------------------------------------ Mensajes */
[class*="timestamp_"], [class*="timestamp_"] time { color: var(--bwm-fg-dim) !important; }
[class*="messageListItem"] [class*="message_"]:hover { background: var(--message-background-hover); }
[class*="mentioned_"] {
    background: var(--background-mentioned) !important;
    box-shadow: inset 2px 0 0 var(--bwm-yellow) !important;
}
[class*="mentioned_"]::before { display: none !important; }
[class*="divider_"][class*="isUnread_"] { border-color: var(--bwm-red) !important; }
[class*="embedWrapper_"], [class*="codeBlock"], code, pre, [class*="attachment_"], [class*="wrapperAudio_"] {
    background: var(--bwm-bg-darker);
    border: 1px solid var(--bwm-border-subtle);
}
[class*="embedWrapper_"] { border-left: 2px solid var(--bwm-accent) !important; }
blockquote [class*="blockquoteDivider"] { background: var(--bwm-accent) !important; border-radius: 0 !important; }
[class*="reaction_"] { background: var(--bwm-bg-dark); border: 1px solid var(--bwm-border-subtle); }
[class*="reaction_"][class*="reactionMe_"] { border-color: var(--bwm-accent) !important; }
.mention, [class*="mention"][class*="interactive"] {
    background: var(--mention-background) !important;
    color: var(--bwm-yellow) !important;
}

/* ------------------------------------------------------------------ Caja de mensaje: un prompt */
[class*="channelTextArea_"] > [class*="scrollableContainer_"] {
    background: var(--bwm-bg-darker);
    border: 1px solid var(--bwm-border-subtle);
}
[class*="channelTextArea_"]:focus-within > [class*="scrollableContainer_"] {
    border-color: var(--bwm-accent);
}
[class*="channelTextArea_"] [class*="textArea_"]::before {
    content: "❯";
    color: var(--bwm-accent);
    position: absolute;
    left: 2px;
    font-weight: 700;
}
[class*="channelTextArea_"] [class*="placeholder_"] { color: var(--bwm-fg-dim) !important; }

/* ------------------------------------------------------------------ Botones */
section[class*="panels_"] button,
section[class*="panels_"] [role="button"],
[class*="toolbar_"] [role="button"],
[class*="toolbar_"] button {
    background: transparent;
    border: 0;
}
section[class*="panels_"] button:hover,
section[class*="panels_"] [role="button"]:hover,
[class*="toolbar_"] [role="button"]:hover,
[class*="toolbar_"] button:hover {
    background: var(--bwm-hover);
}
section[class*="panels_"] [class*="redIcon_"],
section[class*="panels_"] [class*="strikethrough_"] {
    color: var(--bwm-red) !important;
}
section[class*="panels_"] button[class*="redIcon_"],
section[class*="panels_"] [class*="buttonRed"] {
    background: color-mix(in srgb, var(--bwm-red) 14%, transparent) !important;
}

/* ------------------------------------------------------------------ Campos y ventanas emergentes */
[class*="menu_"],
[class*="tooltip_"]:not([class*="tooltipPointer"]),
[class*="autocomplete_"],
[class*="userPopoutOuter_"]:not(.custom-user-profile-theme),
[role="dialog"][class*="root_"],
[class*="quickswitcher_"] {
    background-color: var(--bwm-bg-dark);
    border: 1px solid var(--bwm-accent);
    box-shadow: var(--shadow-high);
}
[class*="tooltipPointer"] { display: none !important; }
[class*="menu_"] [class*="item_"] { margin: 0 !important; }
[class*="menu_"] [class*="item_"][class*="focused_"],
[class*="menu_"] [class*="item_"]:hover {
    background: var(--bwm-accent) !important;
    color: var(--bwm-bg) !important;
}
[class*="menu_"] [class*="item_"][class*="focused_"] *,
[class*="menu_"] [class*="item_"]:hover * {
    color: var(--bwm-bg) !important;
    -webkit-text-fill-color: var(--bwm-bg) !important;
}
[class*="menu_"] [class*="colorDanger_"] { color: var(--bwm-red) !important; }
[class*="menu_"] [class*="separator_"] { background: var(--bwm-border-subtle) !important; }
[class*="checked_"] [class*="slider_"],
[class*="control_"][class*="checked_"] { background: var(--bwm-accent) !important; }

/* Barras de desplazamiento finas y cuadradas */
* { scrollbar-width: thin; scrollbar-color: var(--bwm-muted) transparent; }
::-webkit-scrollbar { width: 6px !important; height: 6px !important; }
::-webkit-scrollbar-thumb { border-radius: 0 !important; background: var(--bwm-muted) !important; border: 0 !important; }
::-webkit-scrollbar-thumb:hover { background: var(--bwm-accent) !important; }
::-webkit-scrollbar-track { background: transparent !important; border: 0 !important; }

/* Pantalla completa (emisiones, vídeos): Discord deja visible la línea --border-subtle
   del panel a la izquierda; aquí no hace falta */
:root:has(:fullscreen),
:root:has(:fullscreen) :is(.theme-dark, .theme-light, [class*="theme-dark"], [class*="theme-light"]),
:fullscreen,
:fullscreen * {
    --border-subtle: transparent !important;
}

:fullscreen,
:fullscreen * {
    border-left-width: 0 !important;
    border-top-width: 0 !important;
}
