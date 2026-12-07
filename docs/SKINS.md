# Skins de BWM

> Esta página hace de wiki de skins: la enlaza la bienvenida (`bwm`, paso «Añadir skins»).

## Qué es una skin

BWM (Better Window Manager) es un gestor de ventanas que trata de encapsular todos los gestores de
ventanas y escritorios que existen como **skins**. Una skin reproduce otro escritorio entero sobre
Hyprland + Quickshell: su barra y paneles, sus menús, su lanzador, sus notificaciones, su bloqueo,
sus atajos, sus decoraciones de ventana y, sobre todo, **sus temas**. Al cambiar de skin
(`Alt + T`, `bwm skin <id>`) cambia todo el sistema: GTK, Qt, terminales, navegador y apps.

**Regla del proyecto: compatibilidad con el ecosistema de temas del original.** Una skin no está
terminada cuando se parece al escritorio que imita, sino cuando acepta lo que la gente ya usa para
cambiar su aspecto. Si estás en la skin Breeze (Kde plasma) y pones un tema de Plasma de internet, debe
aplicarse y funcionar; en Retro, un tema o plugin de Omarchy. Cuando haya que elegir, se adapta BWM
al formato del original y no al revés.

**Pocas skins, fáciles y con lo mismo.** BWM ofrece muy pocas skins —las tres actuales— que hacen
lo esencial y se aprenden enseguida. Comparten casi las mismas funciones básicas, así que cambiar de
una a otra no obliga a reaprender. Si un escritorio tiene algo muy importante y propio, su skin lo
trae; el resto de complejidad la puede añadir quien la quiera, pero BWM no la ofrece de serie.

**Un único compositor.** BWM porta a Hyprland escritorios que no corren sobre él —KDE Plasma está en
curso— para tenerlo todo en un solo compositor. Cada escritorio porteado es una skin.

## Mosaico o WM tradicional: la variable `windows`

Toda skin declara en su `skin.json` cómo gestiona las ventanas:

* `"windows": "tiling"` — **mosaico** (default (end-4), Retro): las ventanas se reparten la pantalla sin solaparse.
* `"windows": "traditional"` — **WM tradicional** (Breeze (Kde plasma); el modelo de Windows, macOS o GNOME):
  cada ventana flota con su barra de título y se solapan. Añade un bloque `"traditional"` con la barra
  de título, el panel, el margen con los bordes y el hueco entre ventanas.

El paso entre las dos familias lo resuelve BWM para cualquier skin (`scripts/bwm_windows.py`): al
entrar en una tradicional, cada ventana flota **en el mismo sitio** que tenía en mosaico; al volver a
una de mosaico, se rehace el mosaico. Detalle y ejemplo en
[`config/hypr/skins/README.md`](../config/hypr/skins/README.md).

La geometría reutilizable de ventanas tradicionales vive en `config/hypr/windowing/traditional.lua`.
Breeze la usa para tamaños iniciales, área útil y adaptación entre monitores; las preferencias
de colocación siguen en su adaptador. Política, excepciones y pruebas en
[Geometría de ventanas tradicionales](TRADITIONAL_WINDOWS.md).

## Skins incluidas

| id | Skin | Imita | Tema por defecto | Ecosistema de temas |
| :--- | :--- | :--- | :--- | :--- |
| `default` | default (end-4) | end-4 / illogical-impulse | Material You **dinámico** (matugen desde el fondo) | Plantillas de matugen, fondos |
| `retro` | Retro | Omarchy 4 (`quattro`) | Paleta **dinámica** con formato de Omarchy; 23 temas **estáticos** de Omarchy | `colors.toml` de Omarchy, plugins del shell de Omarchy (Ajustes → Temas / Plugins) |
| `plasma` | Breeze (Kde plasma) | Plasma 6 (Breeze) | Tema global Breeze Oscuro, **estático** | Esquemas de color, estilos de Plasma, iconos y temas globales de Plasma (`plasma-theme.py`, «Obtener nuevos…») |

*Dinámico* = la paleta se genera del fondo de pantalla y cambia con él. *Estático* = colores fijos
de un tema; cambiar el fondo no los toca.

## Compatibilidad actual (estimación)

| Skin | Temas del original | Plugins del original | Falta |
| :--- | :---: | :---: | :--- |
| Retro | ~90 % | ~80 % | `hyprland.lua` e `icons.theme` de los temas, tema de Chromium (root); plugins que sustituyen barra, bloqueo, overlays o paneles |
| default (end-4) | ~90 % | — | Plantillas de matugen de terceros: se añaden a mano en `matugen/config.toml` |
| Breeze (Kde plasma) | **75 %** (12/16; 16/16 con diferencias) | **50 %** (1/2) | **Medido el 2026-11-27** (muestra de 18 paquetes más descargados de la KDE Store en aislamiento): 12/16 temas/recursos funcionan sin cambios y 4/16 con diferencias (efectos KWin ausentes en temas globales; compilación necesaria en decoraciones C++); 1/2 plasmoides funciona (`Andromeda Launcher`), `KDE Control Station` falla por falta de PowerDevil (`brightnesscontrolplugin`). [Tabla medida](BREEZE_STORE_COMPAT.md) · [Resultados T7](BREEZE_T7_RESULTS.md). |

Para Retro y default (end-4) los porcentajes siguen siendo estimaciones. Para Breeze (Kde plasma)
corresponden a la muestra medida de 18 paquetes del 2026-11-27 (13/18 funcionan, 4/18 con diferencias,
1/18 no funciona; 18/18 instalan y retiran limpios) y no certifican todos los paquetes de la tienda.
Siguen pendientes pruebas físicas de [BREEZE_CSD_RESULTS.md](BREEZE_CSD_RESULTS.md),
[BREEZE_F10_CHECKLIST.md](BREEZE_F10_CHECKLIST.md) y la integración de PowerDevil.

## Qué se conserva entre skins

Al cambiar de skin, todo esto sigue igual (es del usuario, no de la skin):

| Qué | Dónde vive |
| :--- | :--- |
| Red, Bluetooth, dispositivos de audio | El sistema (NetworkManager, BlueZ, PipeWire) |
| Cursor (tema y tamaño) | `hypr/modules/cursor.lua`, GTK `settings.ini` (`cursor-manager.py`) |
| Luz nocturna: temperatura en Kelvin | `~/.local/state/bwm/nightlight.json` y `light.night.colorTemperature`, sincronizados por `nightlight.py` |
| Aplicaciones predeterminadas | `~/.config/bwm/default-apps.json`, sección `apps`, `xdg-mime`. El gestor de archivos (`bwm-file-manager`, `Alt+E`) admite modo «Según la skin» (Dolphin en default/Breeze, Nautilus con extensiones de Omarchy en Retro) o fijar uno único para todas; los favoritos (`gtk-3.0/bookmarks` ↔ `user-places.xbel`) se sincronizan en común (`bwm-bookmarks-sync.py`) |
| Workspaces: los mismos 1–N y sus monitores | Hyprland + `monitor-manager.py`; cuántos se muestran (`bar.workspaces.shown`) es común |
| Pantallas: resolución, Hz, posición, escala | `monitor-manager.py` (`monitors_layout.json`, `monitors.lua`); un cambio en una skin vale para todas |
| Inicio automático | `autostart-manager.py` (fuera de `config.json`) |
| Servicios: tiempo, IA, búsqueda, actualizaciones… | Secciones comunes de `config.json` y `bar.weather` |
| Interfaz: logo, vista general, OSD, bloqueo, ventanas, superposiciones | `cheatsheet`, `overview`, `osd`, `lock`, `windows`, `overlay`… y `bar.topLeftIcon` |
| General: idioma, hora, batería, políticas | Secciones comunes de `config.json` |
| Atajos | `hypr/keybinds.json` (salvo los propios de una skin, como Ctrl+flechas en Plasma) |

Propio de cada skin: el aspecto y las fuentes (las de la skin y, en Retro, las de su tema), el fondo,
la barra (salvo cuántos workspaces, el tiempo y el logo) y el dock (el de BWM o el de Omarchy).
Mecanismo: `bwm-theme-manager.py` (`THEME_SPECIFIC_SECTIONS`, `SHARED_KEYS_IN_SKIN_SECTIONS`) guarda
un perfil `config-<id>.json` por skin y, al cambiar, hereda las secciones comunes del perfil saliente.

Breeze usa los plasmoides originales de KDE para el gestor de tareas de la barra
(`org.kde.plasma.icontasks` o `org.kde.plasma.taskmanager`, según el panel elegido).
El **Monitor del sistema** también es la aplicación original `plasma-systemmonitor`:
se abre desde el lanzador o con **Super+Esc**, atajo nativo editable en Preferencias → Atajos.
Sus entradas y acciones aparecen sólo en Breeze; los lanzadores antiguos comprueban la skin
antes de abrirlo. Una ventana ya abierta se conserva al cambiar de skin, como las demás apps.
No modifica la aplicación predeterminada de monitorización compartida entre skins.
Se prefiere el paquete de la distribución; con las bibliotecas de desarrollo instaladas,
`bash ~/.config/hypr/skins/plasma/scripts/install-system-monitor.sh` compila KDE 6.7.5
sin cambios en `~/.local/share/bwm/plasma-systemmonitor`, sin sudo. El prefijo privado
incluye las fuentes correspondientes y licencias; sus módulos y datos sólo se exponen al monitor.
Antes de abrirlo, el lanzador consulta KSystemStats por D-Bus y espera como máximo dos segundos
a que descubra las interfaces físicas conectadas. Esto evita que la página original de redes
guarde sensores ausentes durante el primer ciclo del servicio; con los sensores listos no añade
espera. No modifica las páginas ni oculta errores reales de sensores.

El monitor incorpora una fila **BWM** en Overview/Aplicaciones con el consumo de sus
componentes identificados, y **Procesos → Mostrar: BWM** para verlos individualmente.
Conserva las métricas y las tablas de KDE; evita contar sus procesos otra vez en otros
grupos. Incluye el compositor de esta sesión, Quickshell y auxiliares/servicios propios
comprobados; excluye las aplicaciones del usuario y los servicios compartidos o dudosos.
La fila agregada no permite cerrar todo el escritorio. Detalle, alcance y pruebas en
[`src/bwm-system-monitor/README.md`](../src/bwm-system-monitor/README.md).

## Estructura modular

Regla del proyecto: cada skin vive en sus propias carpetas/módulos y lo común en carpetas comunes,
sin mezclar. Así una skin nueva o un cambio en una no rompe las demás.

| | Común a todas | De una skin |
| :--- | :--- | :--- |
| Manifiesto, aspecto y requisitos | `hypr/skins/requirements.json` | `hypr/skins/<id>/skin.json` |
| Ajustes de Quickshell | Secciones comunes de `config.json` | `illogical-impulse/config-<id>.json` (secciones propias) |
| Interfaz QML | `quickshell/ii/modules/common`, `services`, `modules/settings` | default (end-4): `modules/ii/*` de illogical-impulse; Retro: `modules/ii/omarchy*`, `modules/ii/bar/omarchy`, `Commons`, `Ui`, `omarchy-plugins`; Plasma: `modules/plasma/{theme,panel,kickoff,tray,applets,menus,tiling,settings,switcher,osd,lock,runtime}` |
| Qué se carga en cada skin | `panelFamilies/IllogicalImpulseFamily.qml` (`extraCondition`) | — |
| Selector de fondos (Alt+W) | `hypr/scripts/wallpaper-picker.sh` elige la skin | default: `modules/ii/wallpaperSelector`; Retro: `bar/omarchy/image-picker` + `hypr/skins/retro/scripts/wallpaper-picker.py` (fondos del tema, extras de Omarchy y `~/Pictures/Wallpapers`); Breeze: rofi |
| Colores de Hyprland y apps | `hypr/modules/*.lua`, `matugen/` | `colors.lua` (default (end-4)), `retro_colors.lua` + `hypr/omarchy/` (Retro), `plasma_colors.lua` (Plasma) |
| Sincronización de ajustes | `scripts/bwm_settings_hooks.py` (hook del manifiesto, llamado por los gestores comunes) | Breeze: `skins/plasma/scripts/kde-config-bridge.py` y `hypr/kwin.lua`; autoridad y límites en `docs/BREEZE_ARCH.md` §9 |
| Entrega común entre skins | `services/SharedSettingsRuntime.qml` sólo en `shell.qml` + `bwm_settings_hooks.py shared`; no vive en Config ni paneles | Adaptadores incluidos declaran `hooks.sharedSettings`; Breeze: `native_workspaces.py`, copia del contador compartido por IPC sin mantener el puente KDE fuera de Breeze |
| Plugins de Hyprland | — | `src/breezebars` (Plasma) |

En Retro, Configuración forma parte del menú de Omarchy: el catálogo y los editores viven en
`modules/ii/omarchyMenu/omarchy/settings/`. `SettingsPage.qml` aloja los controles compartidos
más complejos en la misma capa; `modules/settings/retro/SettingsStyle.qml` los adapta a la paleta.
`open-settings.sh` usa IPC y `retroSettings.qml` conserva compatibilidad con comandos antiguos,
sin crear una ventana de Ajustes.

Lo que aún está mezclado (por ejemplo, barras de varias skins bajo `modules/ii/bar/`) se irá
separando cuando se toque; el código nuevo ya debe nacer en la carpeta de su skin.

## Crear una skin

Cada skin es una carpeta `config/hypr/skins/<id>/` con un único `skin.json` (identidad, variable
`windows`, motor de colores, aspecto, barra, fuentes, mapa de archivos `parts` y requisitos). Las de
la comunidad irán en `~/.local/share/bwm/skins/<id>/skin.json`. La guía paso a paso, la tabla de
campos y la plantilla (`_template/skin.json`) están en
[`config/hypr/skins/README.md`](../config/hypr/skins/README.md).

* La skin aparece **en verde** en la bienvenida cuando el núcleo y todos sus `requires` están.
  `bwm skin <id>` se niega a activarla si falta algo.
* Requisitos: ids del catálogo de `config/hypr/skins/requirements.json` (paquetes por distribución y
  cómo se comprueba cada uno: `cmd`, `version`, `qml`, `qtplugin`, `python`, `pymodule`, `path`,
  `font`, `pkgconfig`, `hyprland-plugin`). Una skin puede añadir los suyos en `catalog`.
* `tests/test_skins.py` comprueba que cada `skin.json` está completo, que su variable `windows` es
  válida y que las rutas de `parts` existen.

BWMenu → Skins → **Añadir skins** consulta el catálogo independiente
[`saselandia/bwm-skins`](https://github.com/saselandia/bwm-skins), con respaldo en GitLab.
BWM incluye sólo las tres skins actuales; las nuevas tendrán versiones y descargas
propias en ese repositorio. El menú ofrece búsqueda, vistas previas y acceso a sus
instrucciones. Consulta la [guía del catálogo](SKIN_CATALOG.md).

El instalador automático y la carga completa de módulos externos siguen pendientes.
Detectar un manifiesto externo no equivale a cargar todo su escritorio.

En Breeze, cursor/teclado/Kelvin/idioma/workspaces se exportan a los archivos de KDE. Sólo se
importa lo propio de la skin (fuentes, temas, opciones de ventana); la configuración en texto del
usuario sigue teniendo prioridad. El puente se detiene y retira sus exportaciones al salir.
Los KCMs de pantallas de KWin no representan la sesión Hyprland: se usa el gestor común de BWM.

El panel de Breeze se configura en bar.plasma: borde, grosor, longitud, alineación, visibilidad,
flotación y widgets incluidos. Usa SVG/márgenes/sombras de Plasma; ya no admite el antiguo color
plano superpuesto. Se necesitan los módulos KDE declarados en requires de Breeze. El Loader
carga su ruta sólo en esa skin. Los archivos nuevos requieren reinicio de mantenimiento del shell.

Bandeja de Breeze: modules/plasma/tray y applets; visibilidad por ID en bar.plasma.trayItems.
Los proveedores de red/Bluetooth/audio/avisos/portapapeles/energía siguen siendo comunes;
las vistas y los modelos de KDE compatibles se crean sólo al abrir su página.


Breeze: el panel usa las representaciones compactas de Kickoff, reloj, Mostrar escritorio
y la flecha de bandeja de Plasma 6.7.5, con márgenes por applet y cuadrícula original.
El detalle comprobado está en docs/BREEZE_PANEL_FIXES.md. La estimación anterior no cambia:
portar estos componentes no certifica equivalencia de toda la sesión ni de una captura
con otros iconos, aplicaciones y configuración regional.
