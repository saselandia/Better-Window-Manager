# breezebars (BWM)

Plugin de Hyprland de la skin Breeze de BWM, fork de hyprbars (hyprwm/hyprland-plugins,
BSD-3-Clause, ver `LICENSE`). Se registra como `breezebars` (`plugin:breezebars:*`, reglas
`breezebars:*`) para poder convivir con el de Omarchy de Retro, que se llama `hyprbars`.

## Decoraciones de KDE (F6b de `docs/BREEZE_PLAN.md`)

Las barras las dibuja **bwm-decorator** (`src/bwm-decorator`, protocolo en su `PROTOCOL.md`) con la
decoración de KWin activa (Breeze, Aurorae, de terceros). El plugin es el pegamento:

- `DecoClient.{hpp,cpp}`: socket `SOCK_SEQPACKET` no bloqueante, leído desde el bucle de eventos de
  Wayland; envíos con `MSG_DONTWAIT` (nunca bloquea a Hyprland). Si el auxiliar no está, lo lanza
  (`decorator.py start`, como mucho cada 15 s) y reintenta; mientras tanto, la barra plana de siempre.
- `barRemote.{hpp,cpp}`: por ventana, estado (tamaño, escala, activa, maximizada, fijada, bordes de
  pantalla, título, app) enviado sólo si cambia; bordes reservados en los cuatro lados
  (`DECORATION_POSITION_ABSOLUTE`); una textura con el búfer del auxiliar copiado al recibirlo y
  subida sólo en los rectángulos dañados; la última imagen se estira mientras llega la del tamaño
  nuevo; contorno del tema; sombra de nueve trozos como KWin en una decoración aparte
  (`CBreezeShadow`, sin reservar espacio); redondeo del contenido = radio inferior de la decoración
  convertido con `contentRounding`: el entero que deja el radio de Hyprland (regla × escala − 1)
  más cerca de `round(radio × escala)` de KWin, con potencia 2 (prioridad mínima, las reglas del
  usuario mandan; arriba lo cuadra `SquareTop.cpp`: el original se recorta bajo la franja
  superior y una copia sin redondeo dibuja sólo esa franja, sin mezclar dos veces una ventana
  translúcida). Desenfoque como KWin: `no_blur` con prioridad mínima en las ventanas que no lo
  piden por `ext_background_effect_v1`; `hl.plugin.breezebars.blur_on_request` lo anuncia a las
  reglas de Breeze.
- Puntero como KWin: movimiento, pulsar, soltar y rueda van a la decoración sin aceptar; lo que
  ningún botón acepta (`PointerResult`) es del compositor: mover desde la barra (con el snapping de
  siempre), redimensionar desde los bordes que diga la decoración, doble clic (`on_double_click`,
  de `kwinrc [Windows] TitlebarDoubleClickCommand`), rueda (`on_wheel`, de `kwinrc [MouseBindings]
  CommandTitlebarWheel`) y menú de la ventana con el botón derecho.
- Peticiones: cerrar, maximizar (izquierdo: ambos ejes; central: vertical; derecho: horizontal) y
  minimizar con `skins/plasma/scripts/kwin-window.py` (F8; el modo de maximizado de la decoración sale
  de las etiquetas `bwm-max-v`/`bwm-max-h`), menú de la ventana por IPC a Quickshell
  (`qs -c ii ipc call plasmaWindowMenu open <dirección> <x> <y>`, lo dibuja F9), tooltip (con los
  colores `[Colors:Tooltip]` de `kdeglobals`) y fijar en todos los escritorios. Encima/debajo,
  enrollar, ayuda contextual y menú de aplicación no existen en Hyprland: no hacen nada.
- `DecoWire.hpp` y `DecoLogic.hpp` no dependen de Hyprland: los prueba
  `tests/breezebars_wire_test.cpp` (vía `tests/test_breezebars.py`), también contra el auxiliar real.
  La sombra sigue el algoritmo de `ShadowItem::buildQuads` de KWin v6.7.5 (`src/scene/shadowitem.cpp`),
  reescrito, sin copiar su código.

R6 (2026-11-20): uniones fraccionarias y esquinas asimétricas contrastadas contra el método
original de KWin, transporte de sombra con lectura acotada `pread`, y daños del área anterior.
`check-r6-shadows.py` compara geometrías/UV y raster CPU; `check-r6-nested.py` comprueba el
render en un compositor desechable con anfitrión en una salida virtual temporal. La política
diaria de sombras sigue deshabilitada: alcance, límites y comandos en
`docs/BREEZE_R6_RESULTS.md`. El candidato sólo se ha instalado en `build/`, con `make install`.

R6, iteración 2 (2026-11-21): `KdeShadow.cpp` sirve `org_kde_kwin_shadow_manager` v2
(`protocols/shadow.xml`, generado con `wayland-scanner` en la compilación) para que
`KWindowShadow`, los diálogos de libplasma y los paneles envíen sus ocho piezas originales.
Sólo SHM; el estado se aplica con el commit real de la superficie y KDecoration tiene
prioridad. Diagnóstico `hyprctl -j breezebars-shadows`. El plugin ya no conecta con X11 al
cargarse (bloqueaba el XWayland a demanda). `check-r6-surfaces.py` compara con KWin 6.7.5 en
compositores privados (piezas, diálogo original, desenfoque); resultados en el mismo documento.
`--kind decorated` compara la decoración completa (marco, contorno y sombra KDecoration) de una
ventana con decoración del servidor; el contorno se pasa a `renderBorder` en unidades lógicas
(Hyprland ya aplica la escala del monitor).

Sombra en ventanas con marco propio (2026-11-28, extensión de BWM, no de KWin): una ventana Wayland
que negoció CSD no lleva barra, pero el auxiliar crea para ella una decoración de tamaño fijo cuya
imagen no se muestra y sólo se usa su sombra (`m_shadowOnly`, la sombra del tema activo envuelve el
contenido). Excluidas: sin borde/`decorate=false`, `no_bar`, pantalla completa y ventanas
que ya pintan su sombra (geometría xdg desplazada
dentro de la superficie: GTK/Chromium CSD) o publican `org_kde_kwin_shadow`. `no_shadow` del usuario
manda. Activa como `activeWindow` de KWin (`keyboardActive()`): la ventana con foco deja de estar
activa mientras una capa (lanzador, desplegable del panel, KRunner) o el bloqueo tienen el teclado,
así Breeze pinta marco y sombra inactivos (sombra al 50 %). Hyprland ya desactiva el estado
`activated` del cliente en ese caso; no se atenúa el contenido (Atenuar inactivas de KWin viene
apagado). `hyprctl -j breezebars-csd` añade `shadow` (`kde`/`shadow-only`/`none`) y `active`.
Ensayo `check-shadow-activation.py` en Hyprland anidado con el auxiliar real.

Desde 2026-12-01, `ClientFrame.cpp` recupera también las sombras que ya dibuja el
cliente Wayland. Hyprland 0.56.2 anuncia `MAXIMIZED` y los cuatro `TILED_*` incluso
en ventanas flotantes: algunos clientes suprimen entonces su sombra y BWM sólo
podía añadir la de KDecoration. Cambiar Sweet por Breeze disimulaba esa pérdida.
`hl.plugin.breezebars.client_frames({enabled=true})`, cargado por la Lua de Breeze,
retira esos estados falsos sólo en CSD flotantes libres y adopta su geometría xdg
confirmada. Conserva el buffer completo, sus UV y su origen para pintar, dañar y
recibir entrada; los mínimos/máximos siguen las dimensiones xdg sin sumar el margen.
Dos decoraciones invisibles registran por separado el área visual y la región de
entrada real del cliente: el halo no captura clics, sus asas de redimensionado sí.

La activación exige todos los hooks de la ABI disponible; si falta alguno, se
conserva la ruta anterior. Reload/desactivación devuelve el contrato de Hyprland.
Fullscreen, maximizado/encaje, especiales/minimizadas, geometría explícita y
`bwm-keep-geometry` conservan su política. Esa ruta CSD no implementa sombras X11 ni inventa una
intensidad por tema. La ruta `shadow-only` sigue siendo una extensión de BWM para
clientes sin sombra propia; `shadow=client-buffer` identifica los píxeles nativos.

La ampliación X11 del 2026-12-01 aplica esa política por propiedades y tipo de ventana,
sin listas de apps: Motif sin marco y GTK con los cuatro márgenes a cero pueden recibir
la sombra original de KDecoration sin una barra adicional. Márgenes GTK positivos
conservan el buffer propio. Se excluyen override-redirect, escritorio, docks, menús,
tooltips y demás superficies especiales, además de las reglas explícitas del usuario.
Es un respaldo de BWM, no una política universal de KWin.

`X11Shadow.hpp` lee `_KDE_NET_WM_SHADOW` y sus ocho pixmaps ARGB de forma asíncrona,
premultiplica sus colores para la subida a GPU como KWin,
con geometría/formatos/bytes/plazo acotados, cancelación por generación y propietario
débil+PID. `KdeShadow.cpp` los integra en el mismo atlas y composición que el protocolo
Wayland. Una sombra nativa aplicada tiene prioridad sobre el respaldo; al retirar o
invalidar la propiedad se retira la imagen anterior y se vuelve a evaluar el caso.
`breezebars-shadows.x11Hints=true` identifica esta versión; en el informe CSD se añade
`shadow=x11-protocol`, `gtkShadowExtents` y `shadowAllowed` (política, no prueba de píxeles).
Las pruebas X11 de `check-r6-nested.py --xwayland` miden píxeles externos, alfa/color,
mutaciones, límites, destrucción y exclusiones. `--decoration-library/--decoration-theme`
permiten ensayar otra decoración original en el mismo entorno privado. Requiere
`make install` atómico e iniciar sesión de nuevo; nunca hot unload/load diario.
`hyprctl -j breezebars-client-frame` informa disponibilidad, adopciones y geometría
confirmada frente a la del compositor. `surfaceRegionsVersion=1` identifica la corrección
de oclusión CSD: cada región opaca usa la misma transformación que su imagen. Sin
ella, una subsuperficie opaca podía recortar la sombra derecha/inferior en rectángulos.
No modifica los paquetes de los temas.

`check-r6-surfaces.py --kind csd --gtk-client /ruta/gtk-client --gtk-theme Breeze
--gtk-theme-dir /ruta/Breeze --input-driver /ruta/input-driver --firefox /ruta/firefox
--csd-subsurface`
compara la misma ventana GTK real con KWin privado: sombra exterior completa,
activo/inactivo/restauración, tamaños y mínimos. Verifica además coordenadas,
arrastre/asas de redimensionado, posición de una subsuperficie real,
reload/opt-out/fullscreen y tamaños de Firefox con
perfil temporal. `--csd-opaque-subsurface` reproduce la estructura de un navegador
con contenido opaco y marco transparente; debe coincidir con KWin también por fuera.
`--firefox` añade una página local con perfil desechable y compara píxeles de los
laterales y la sombra inferior con KWin, además de los tamaños. No certifica el resto
de ventanas ni todos los estados del navegador. Los binarios salen de `tests/client_frame_gtk.cpp` y
`tests/traditional_drag_input.cpp`; la entrada exige UID/PID del peer y configuración
temporal. Las capturas son de clientes sintéticos. `--host-output` permite reutilizar
una salida virtual de pruebas ya conocida sin añadir monitores al perfil diario.

`hyprctl breezebars-interactive move|resize <dirección>` (F9, «Mover»/«Redimensionar» del menú de la
ventana): la ventana sigue al puntero hasta el siguiente clic, como KWin. La etiqueta `bwm-no-border`
(«Sin barra de título ni marco») quita la barra.

`hyprctl hyprbars-csd` dice si hay conexión con el auxiliar y, por ventana, si lleva barra de KDE
(`kde`), la plana (`plana`) o ninguna.

Compilar e instalar: `make && make install` (copia temporal + `mv` atómico a
`config/hypr/plugins/breezebars.so`). Nunca `cp` sobre el `.so` cargado ni cargarlo/descargarlo en
caliente: se carga al iniciar sesión en Breeze (`autostart.sh`).

## Detección y negociación CSD/SSD (F7)

`CSDLogic.hpp` contiene la política y el estado comprobables sin compositor. `CSDDetect.cpp`
integra esa política con los protocolos de Hyprland **0.56.2**, commit
`efb50993780079460b0cbed1363e2166a2de1d9f`. Referencias leídas de KWin **v6.7.5**:
`src/xdgshellwindow.cpp`, `src/wayland/xdgdecoration_v1.cpp`,
`src/wayland/server_decoration.cpp` y `src/x11window.cpp`. Es una implementación propia de la
política, sin copiar C++ de KWin. El auxiliar Qt de F6 sigue fuera de Hyprland.

- Wayland sin protocolo de decoración: CSD. Con xdg-decoration: petición client-side → CSD;
  server-side o sin preferencia → SSD. El modo visible cambia tras **ack_configure y commit**,
  asociando el primer configure al commit vacío inicial; no se reserva la barra por la petición
  antes de que el cliente haya aplicado el modo. Si existen ambos protocolos, manda xdg.
- El protocolo KDE antiguo respeta None/Client/Server; sin petición explícita prefiere Server.
  Aplica al siguiente commit (no tiene ack) y admite más de cuatro cambios consecutivos.
- Hyprland responde siempre Server de origen y limita las peticiones KDE antiguas. Dos hooks
  sobre los setters de callbacks de las fábricas generadas sustituyen esa política sólo con
  Breeze habilitado. Se verificaron sus símbolos exportados y llamadas en el binario 0.56.2;
  no se interceptan funciones pequeñas que el compilador integra en sus llamadores. Si falla
  un hook, la inicialización falla y restaura los callbacks; no continúa con negociación falsa.
  Esta integración es específica de la ABI de Hyprland: recompilar y revisar al actualizarlo.
- XWayland: `_MOTIF_WM_HINTS` con flag decorations y decorations=0, o un
  `_GTK_FRAME_EXTENTS` válido de cuatro CARDINAL, implica CSD. **También cuenta el hint GTK con
  ceros**, como exige F7; KWin 6.7.5 comprueba valores no nulos. Ventanas override-redirect o
  especiales no llevan barra. XCB usa otra conexión, respuestas asíncronas y PropertyNotify;
  no espera respuestas en el render ni en las consultas IPC. Mientras faltan hints: pendiente.
- `breezebars:no_bar=true`, `decorate=false` y fullscreen suprimen el marco. `no_bar=false`
  vuelve al automático: no fuerza otra barra sobre un CSD. La traducción de NoBorder desde
  `kwinrulesrc` sigue siendo F10. Destruir/recrear protocolos y cambiar sus modos recalcula el marco.

Diagnóstico humano: `hyprctl breezebars-csd`; el alias `hyprbars-csd` se conserva.
`hyprctl -j breezebars-csd` devuelve API versión 1 con dirección **y PID**, petición, respuesta,
modo aplicado, hints/overrides, motivo, estado pendiente y los cuatro bordes visibles. La API Lua
`hl.plugin.breezebars.decoration(address, pid)` devuelve el mismo marco para `placement.lua`.
Desde la política tradicional de noviembre de 2026 añade `geometry`: `normal`, `parent`, `fixed`,
`interactive`, `explicitGeometry`, `minWidth/minHeight/maxWidth/maxHeight`. Se leen de objetos
nativos, límites de protocolo/reglas y controlador de arrastre/botones; sin consultas X11
síncronas. La API anterior, sin `geometry`, sigue admitiendo colocación inicial sin seguimiento.
`drag_fit({enabled,margin})` habilita el ajuste durante MBIND_MOVE de ventanas autorizadas con
`bwm-fit-drag`; `geometry.liveFit` anuncia esta capacidad. Después del movimiento nativo se usa
el área útil del monitor del puntero y el marco real; sólo si desborda, reduce al 90 % por dimensión
(respetando mínimos/máximos del cliente), hace warp y
rebasa con `updateDragWindow()` sin terminar el gesto. Guarda el tamaño anterior para recuperarlo
al volver a una salida donde quepa; barra, CSD y Alt + clic usan el mismo controlador nativo.
Una elección manual de tamaño descarta la memoria, al igual que MBIND_RESIZE y preReload.
No se modifica la geometría durante MBIND_RESIZE.
Opt-outs, geometría explícita, mínimos/máximos y estados especiales conservan autoridad. Se
deshabilita en preReload hasta que el adaptador lo configure; el Lua del usuario va al final.
Véase [Geometría de ventanas tradicionales](../../docs/TRADITIONAL_WINDOWS.md).
`bwm_windows.py` y `quick-tile.py` consumen el JSON; nunca adivinan por clase/título ni añaden
30 px si falta el plugin. Se cuentan todos los bordes reales de F6, también con Aurorae.

Pruebas: `tests/csd_logic_test.cpp`, `tests/test_csd_detection.py`,
`tests/test_plasma_placement.py` y las de F6. Incluyen ack/commit, seriales que desbordan,
cambios de modo, propiedades X11, identidad reutilizada y geometría del marco en cuatro lados.
`skins/plasma/scripts/csd-audit.py` prepara una tabla de sólo lectura sin guardar títulos.
**Pendiente de ejecutar dentro de Hyprland tras reiniciar sesión entrando en Breeze**:
ver `docs/BREEZE_CSD_RESULTS.md`. No cargar/descargar el plugin en caliente.

---

Texto original de hyprbars:

# hyprbars

Adds simple title bars to windows.

![image](https://github.com/user-attachments/assets/184a66b9-eb91-4f6f-8953-b265a2735939)

## Config

All config options are in `plugin:hyprbars`:

```
plugin {
    hyprbars {
        # example config
        bar_height = 20

        # example buttons (R -> L)
        # hyprbars-button = color, size, on-click
        hyprbars-button = rgb(ff4040), 10, 󰖭, hyprctl dispatch killactive
        hyprbars-button = rgb(eeee11), 10, , hyprctl dispatch fullscreen 1

        # cmd to run on double click of the bar
        on_double_click = hyprctl dispatch fullscreen 1
    }
}
```

| property | type | description | default |
| --- | --- | --- | --- |
`enabled` | bool | whether to enable the bars |
`bar_color` | color | bar's background color
`bar_height` | int | bar's height | `15`
`bar_blur` | bool | whether to blur the bar. Also requires the global blur to be enabled.
`col.text` | color | bar's title text color
`bar_title_enabled` | bool | whether to render the title | `true`
`bar_text_size` | int | bar's title text font size | `10`
`bar_text_font` | str | bar's title text font | `Sans`
`bar_text_align` | left, center | bar's title text alignment | `center`
`bar_buttons_alignment` | right, left | bar's buttons alignment | `right`
`bar_part_of_window` | bool | whether the bar is a part of the main window (if it is, stuff like shadows render around it)
`bar_precedence_over_border` | bool | whether the bar should have a higher priority than the border (border will be around the bar)
`bar_padding` | int | left / right edge padding | `7`
`bar_button_padding` | int | padding between the buttons | `5`
`icon_on_hover` | bool | whether the icons show on mouse hovering over the buttons | `false`
`inactive_button_color` | col | buttons bg color when window isn't focused
`on_double_click` | str | command to run on double click of the bar (not on a button)

## Buttons Config

Use the `hyprbars-button` keyword.

```ini
hyprbars-button = bgcolor, size, icon, on-click, fgcolor
```

Please note it _has_ to be inside `plugin { hyprbars { } }`.

For Lua config, use `hl.config` for plugin options and
`hl.plugin.hyprbars.add_button` for buttons:

```lua
hl.config({
    plugin = {
        hyprbars = {
            bar_height = 20,
            on_double_click = "hyprctl dispatch fullscreen 1",
        },
    },
})

hl.plugin.hyprbars.add_button({
    bg_color = "rgb(ff4040)",
    fg_color = "rgb(ffffff)",
    size = 10,
    icon = "X",
    action = "hyprctl dispatch killactive",
})

hl.plugin.hyprbars.add_button({
    bg_color = "rgb(eeee11)",
    fg_color = "rgb(000000)",
    size = 10,
    icon = "_",
    action = "hyprctl dispatch fullscreen 1",
})
```

## Window rules

Hyprbars supports the following _dynamic_ [window rules](https://wiki.hypr.land/Configuring/Window-Rules/):

`hyprbars:no_bar` -> disables the bar on matching windows.  
`hyprbars:bar_color` -> sets the bar background color on matching windows.  
`hyprbars:title_color` -> sets the bar title color on matching windows.  

Example:
```bash
# Sets the bar color in red for all windows that have 'myClass' as a class
windowrule {
    name = myClass-red-bars
    match:class = ^(myClass)$
    hyprbars:bar_color = rgb(ff0000)
}
```

## Reglas y encaje de KWin (F10)

`KWinSnap.hpp` sustituye al antiguo `SnapHelper.hpp`. `SnapGeometry.hpp` concentra la geometría
pura de encaje, imanes, márgenes del mosaico y vecinos para poder probarla sin el compositor.
Referencia: KWin **v6.7.5**, `src/workspace.cpp`, `src/window.cpp`, `src/tiles/{quicktile,tile,
customtile,tilemanager}.cpp` y `src/plugins/tileseditor/`. Implementación C++ propia (BSD-3-Clause),
sin copiar C++ de KWin. El outline QML portado conserva su licencia KDE por separado.

- `hl.plugin.breezebars.snap_config({border,window,center,overlapOnly,cornerRatio,quickTile,maximize})`
  recibe kwinrc desde la skin, antes del Lua del usuario. El magnetismo de Hyprland se desactiva
  sólo en Breeze con este API presente para no competir con él. Se usa el marco completo de F7,
  también CSD sin marco y los cuatro bordes de Aurorae, en unidades lógicas con reserved real.
- Bordes laterales → mitades; esquinas → cuartos; arriba → maximizado de F8. El destino es el
  monitor del puntero. Se entrega a `kwin-tiles.py apply` la descripción, PID y rectángulo exacto
  de la previsualización; transfiere workspace primero, comprueba otra vez el PID y sólo entonces
  aplica geometría. Si cambió el área útil, rechaza un marco que ya no cabe en vez de adivinar otro.
- Imanes a bordes del área útil, ventanas del mismo workspace y centro, con Border/Window/Center
  SnapZone y SnapOnlyWhenOverlapping. Cálculo después del movimiento nativo del puntero. La
  redimensión de una ventana encajada mueve el borde compartido de vecinas también encajadas;
  conserva el borde lejano, comprueba mínimos/máximos nativos y termina al soltar. No persiste
  ese ajuste como proporción del árbol de mosaico ni reproduce todos los grupos de KWin.
- `snap_tiles(...)` recibe hojas del JSON original de KWin leído por `kwin_tiles.py`. Mayús al
  arrastrar selecciona una hoja y aplica el padding original (medio entre vecinas). El editor
  reducido está en `modules/plasma/tiling`; Meta+T lo abre, Ctrl+flechas queda igual.
- El plugin ya no pinta el outline azul con OpenGL: envía `plasmaOutline display <JSON>` / `hide <sequence>`
  al port de `src/qml/outline/plasma/outline.qml`, con KSvg y el tema de Plasma activo.
- La API CSD v1 añade `kdeMetadata` (rol X11, tipo NET y padre; Wayland normal/diálogo según
  transient). El puente F2 la usa para reglas; no se infiere el tipo por clases de aplicaciones.
  No están disponibles resourceName/WM_CLASS completo ni todos los tipos de shell de KWin.

El arranque genera primero la configuración de la skin y después carga el plugin, cuyo reload
inicial ya encuentra esos archivos. El vigilante único de F2 aplica/recuerda las reglas y agrupa
cambios de KCMs; no se añade un demonio. El antiguo override de CSD por clases de autostart se retira.
La lógica y compilación están verificadas; ratón/Wayland real con este plugin siguen pendientes de
**reiniciar sesión entrando en Breeze**. Ver `docs/BREEZE_F10_CHECKLIST.md` y arquitectura §13.


## Franja de redimensionado (§456–457, §459)

Breeze desactiva la franja propia de Hyprland (`general:resize_on_border = false`). En su lugar:

- **Decoraciones KDE:** las `resizeOnlyBorders` que declara la decoración (Breeze/Aurorae sin bordes
  laterales: `largeSpacing`, ≈10 px) se suman a su zona de entrada, como `Window::updateDecorationInputShape`
  de KWin. `hyprctl -j breezebars-csd` las informa en `resizeOnly`.
- **Cualquier ventana** (`EdgeResize.hpp`): una franja de `plugin:breezebars:resize_band` px lógicos
  (10 por defecto; 0 la apaga) fuera del marco visible de toda ventana flotante redimensionable.
  Las secciones de la decoración KDE tienen prioridad. Dentro de la franja BWM redimensiona también
  sobre el margen transparente del propio cliente (borde de 10 px de Electron `frame:false`, sombra
  GTK): todas las ventanas responden igual, aunque el cliente atienda mal sus asas (§459). Los popups
  del cliente conservan sus clics; más allá de la franja, el margen sigue siendo del cliente.
  Esquinas de 2×franja a lo largo de cada borde.
  Sin franja en pantalla completa, en ejes maximizados o de tamaño fijo, ni bajo paneles/menús.
  Pulsar activa, sube y redimensiona; al pasar sale el cursor de borde/esquina.

Ensayo: `tests/check_window_interaction_nested.py --decorator ~/.local/share/bwm/bin/bwm-decorator --universal`;
`--electron RUTA` añade una app Electron real (p. ej. Antigravity) con perfil desechable, y
`BWM_TEST_ELECTRON_PROBE=1` mide a qué distancias del borde redimensiona.

## Movimiento y redimensionado de clientes XWayland (corrección posterior a F13)

CSDDetect.cpp escucha _NET_WM_MOVERESIZE en el root con SubstructureNotify por XCB,
sin solicitar SubstructureRedirect. CsdMove.hpp valida movimiento (dirección 8) y
redimensionado (direcciones 0–7) con `button == 0` o `button == 1` (Chromium/Electron
`DoWMMoveResize` envía `button = 0` en arrastres con ratón y `1` sólo en táctil),
siempre exigiendo botón izquierdo físico pulsado (`leftHeld`), ventana flotante
mapeada bajo el puntero y fuera de fullscreen. main.cpp restaura la geometría previa
al encaje si la ventana estaba maximizada/encajada, comienza el arrastre o
redimensionado nativo (`MBIND_MOVE` / `MBIND_RESIZE` con su esquina EWMH) y la ruta
de release/snapping lo termina (sin snapping al redimensionar). Cancel (11) sólo
afecta a ese gesto. Se compensa el mensaje anunciado pero no manejado por XWM.cpp de
Hyprland 0.56.2. No se fuerzan barras a clientes CSD ni se usa una lista de clases.
El binario nuevo requiere reiniciar sesión; nunca plugin unload/load. Evidencia y
pruebas en docs/BREEZE_PANEL_FIXES.md.

## R7: entrada y cierre durante la apertura

`KWinScale.cpp` usa `window.openLate` para recordar débilmente ventana/PID, monitor, workspace
y geometría objetivo mientras dura la entrada nativa. En `window.close`, antes de
`makeSnapshotFB`, restaura el tamaño/posición objetivo y alfa de entrada completa, como
`ScaleEffect.slotWindowClosed` de KWin 6.7.5. El cierre y su textura siguen perteneciendo a
`CWindowFadeout` de Hyprland. No sustituye relojes/callbacks ni modifica geometría por frame.

Sólo con `scale_config({enabled=…, in_scale=…})` desde el animations.lua de Breeze. Respeta
no_anim, estilos/curvas propios, efectos desactivados, fullscreen y workspaces especiales;
un resize, cambio de monitor/workspace o recarga cancela la intervención. La ventana sigue
siendo de Hyprland; el plugin conserva sólo referencias débiles (máximo 256 entradas).
`breezebars-scale` devuelve contadores; `trace=true` añade hasta 512 registros en memoria,
sin títulos ni contenido, E/S de archivos, IPC adicional ni esperas en callbacks.

El aparente desacoplamiento entre escala y alfa medido inicialmente procedía del dim de
entrada de Hyprland: mapWindow pone dim_strength incluso con dim_inactive=false. Breeze
desactiva `fadeDim`; el muestreo del color sólo equivale a alfa en ausencia de ese tinte.
La traza distingue ambos valores. No se compensa esta diferencia alterando speed o geometría.

Ensayos y límites en `docs/BREEZE_R7_RESULTS.md`; `check-r7-animations.py --module` carga
únicamente un candidato separado en el compositor hijo, antes de clientes. El plugin diario
se despliega sólo mediante make install atómico y entra en vigor al iniciar sesión de nuevo.


## Desenfoque local de KWin (KWinBlur)

`KWinBlur.cpp` adapta los kernels GPL de KWin 6.7.5 al backend GL de Hyprland
0.56.2. Sólo interviene al recibir `breezebars.blur_config` de la skin Breeze y
una superficie que pide blur. Tabla nativa de 15 intensidades, captura lógica
por superficie/salida, redondeo QSize y de la máscara respecto al recorte,
saturación lineal y ruido aditivo. `KdeShadow` compone blur → sombra original →
SVG; no se desenfoca la propia sombra ni se pinta dos veces el cliente.

El puente lee `BlurStrength`, `Saturation` y `NoiseStrength` de `kwinrc`.
`blur_config({enabled, strength, saturation, noise})` devuelve si la ABI de los
hooks está disponible. La Lua de Breeze conserva el comportamiento anterior si
no existe la función o si devuelve false; la configuración del usuario se carga
después. Desactivar la skin/efecto desactiva la intervención. El control
`breezebars-blur` informa disponibilidad, ejecuciones, fondos preparados antes
de sombras, fallbacks, capturas y errores GL.

La caché guarda sólo el fondo sin filtrar y actualiza el daño, con referencias
débiles y límites de 32 vistas/16 millones de píxeles. No hay sondeo ni procesos
dentro del compositor. Los render targets HDR, rotaciones, transformaciones
activas, recortes fuera de la salida y shader_blur_blend explícito conservan Hyprland; no se promete paridad
en esas rutas. El ruido tiene distribución/rango nativos y semilla propia.

Ensayos en `check-r6-surfaces.py --native-theme-blur --kwin-blur` (opcionalmente
`--partial-damage --fixture-size 600,320 --blur-pattern color-edge`). Candidato
separado instalado con `make PLUGIN_DIR=/ruta/build install`, cargado sólo antes
de los clientes de un Hyprland desechable. En la sesión diaria: únicamente
`make install` atómico y próximo login, nunca unload/load.
