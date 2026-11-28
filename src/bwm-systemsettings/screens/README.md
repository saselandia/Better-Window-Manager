# Configuración de pantallas (Breeze) — interfaz de kscreen 6.7.5

`kcm_bwm_screens` es la página «Configuración de pantallas» de Plasma 6.7.5: el QML original de
`kscreen/kcm/ui` y su `OutputModel` (disposición arrastrable, resolución, escala por pantalla,
orientación, frecuencia, réplica, prioridad, «¿Mantener la configuración?» con cuenta atrás,
aviso de huecos y de todas las pantallas apagadas).

Lo único que cambia es de dónde salen y adónde van los datos: en lugar del backend de libkscreen
(KWin, que no existe sobre Hyprland) la KCM habla con `config/hypr/scripts/monitor-manager.py`,
el mismo gestor que usan las páginas de pantallas de default (end-4) y Retro. Por eso un cambio
hecho aquí se ve en las demás skins y al revés: todas escriben `monitors.lua` por descripción
(`desc:`) y `monitors_layout.json`.

- `bwmbackend.*`: `list` → `KScreen::Config` y vuelta a `apply`. Conserva lo que la página no
  edita (escritorios por pantalla, transformaciones con reflejo, pantallas sin EDID). La pantalla
  con prioridad 1 es la principal de BWM: recibe los escritorios 1-9, como `set-primary`.
  Vigila `monitoradded/monitorremoved/configreloaded` en el socket de eventos de Hyprland.
- `outputidentifier.*`: «Identificar pantallas» sin el efecto OutputLocator de KWin (capa
  LayerShellQt con nombre y modo en cada pantalla).
- Sin capacidades que Hyprland/BWM no cubren en esta página: HDR, VRR, rango RGB, sobrebarrido,
  perfiles ICC, brillo DDC, escala global X11 y tearing quedan ocultos (los decide el QML original
  según `capabilities` y las propiedades de la KCM).

Pruebas: `screens-backend` (conversión) y `screens-kcm` (carga la KCM con su QML, edita y guarda
contra `fake-monitor-manager.py`, sin tocar Hyprland). Traducciones: dominio `kcm_kscreen`, que
sólo existe si está instalado kscreen; sin él la página sale en inglés.
