# bwm-screenshot — Servicio `org.kde.KWin.ScreenShot2` v5 para Breeze sobre Hyprland

Implementa la interfaz D-Bus `org.kde.KWin.ScreenShot2` (versión 5, servicio dedicado
`org.kde.KWin.ScreenShot2`, objeto `/org/kde/KWin/ScreenShot2`) para que **Spectacle** (KDE
Plasma 6) funcione de forma nativa en la skin Breeze sobre Hyprland **sin** reclamar ni
suplantar `org.kde.KWin`.

## Cómo funciona

- Captura de monitores y ventanas por protocolos Wayland nativos de Hyprland
  (`ext-image-copy-capture-v1`, `ext-image-capture-source-v1`, `ext-foreign-toplevel-list-v1`
  y `hyprland-toplevel-mapping-v1`), con soporte nativo de `paint_cursors` y memoria compartida.
- Soporta todos los métodos de `ScreenShot2` v5:
  - `CaptureWorkspace`: compone todos los monitores activos en una única imagen respetando sus
    posiciones lógicas, escalas mixtas (`native-resolution`) y transformaciones (alimenta tanto
    «Todo el escritorio» como el modo «Región rectangular» multi-monitor de Spectacle).
  - `CaptureScreen` y `CaptureActiveScreen`.
  - `CaptureArea`: recorte rectangular incluso cruzando varios monitores.
  - `CaptureActiveWindow` y `CaptureWindow`: respeta `include-decoration`, `include-shadow`,
    `include-cursor` y `native-resolution` usando los datos de `breezebars-csd` /
    `breezebars-client-frame`.
  - `CaptureInteractive`: selector interactivo por `LayerShellQt` para ventana (`kind=0`) y
    pantalla (`kind=1`) con clic izquierdo / `Enter` y cancelación con `Esc` / clic derecho.
  - `hide-caller-windows`: aplica temporalmente la etiqueta `bwm-no-capture` (`no_screen_share`)
    a ventanas visibles del llamante durante la captura y la retira inmediatamente después.
- Escritura asíncrona no bloqueante al descriptor de tubería en `QThreadPool` (como KWin 6.7.5).
- Comprobación de autorización del proceso llamante (mismo UID + `.desktop` con
  `org.kde.KWin.ScreenShot2` o `spectacle` / `xdg-desktop-portal-kde`).

## Uso

```bash
python3 config/hypr/skins/plasma/scripts/kde-screenshot.py build|install|start|stop|status
~/.local/share/bwm/bin/bwm-screenshot --status
```

Licencia: GPL-2.0-or-later.
