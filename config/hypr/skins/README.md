# Skins de BWM

Cada skin es **una carpeta con un `skin.json`**. Ese archivo es todo lo que BWM necesita saber de
ella: lo leen el gestor de skins, la colocación de ventanas, el comprobador de requisitos, el
instalador y la bienvenida (a través de `scripts/bwm_skins.py`). Para crear una skin no hay que
tocar el código del gestor.

```
config/hypr/skins/
├── README.md            ← esta guía
├── requirements.json    ← núcleo (lo que necesitan todas) + catálogo de requisitos por distro
├── _template/skin.json  ← plantilla comentada para empezar una skin nueva
├── default/skin.json    ← default (end-4)   · ventanas: tiling
├── retro/skin.json      ← Retro (Omarchy 4)                     · ventanas: tiling
└── plasma/skin.json     ← Plasm                          · ventanas: traditional
```

Las skins de la comunidad van en `~/.local/share/bwm/skins/<id>/skin.json` (mismo formato). Las
carpetas que empiezan por `_` no son skins.

## La variable de ventanas: `windows`

Lo primero que decide una skin es cómo gestiona las ventanas:

| `"windows"` | Qué es | Ejemplos |
| :--- | :--- | :--- |
| `"tiling"` | **Mosaico**: las ventanas se reparten la pantalla sin solaparse | default (end-4), Retro (Hyprland, i3, Sway, Omarchy) |
| `"traditional"` | **WM tradicional**: cada ventana flota con su barra de título y se solapan | Plasm (Windows, macOS, GNOME) |

Una skin `"traditional"` añade su bloque `"traditional"`:

```json
"windows": "traditional",
"traditional": {
  "titlebar": 30,                              // alto de la barra de título que pone encima de cada ventana
  "panel": { "edge": "bottom", "size": 44 },   // su panel: borde (top/bottom/left/right) y grosor
  "edgeMargin": 10,                            // separación de las ventanas con los bordes del monitor
  "gap": 10                                    // hueco entre ventanas vecinas
}
```

Con eso BWM resuelve solo el paso entre familias, para cualquier skin: al entrar en una
tradicional, cada ventana flota **en el mismo sitio** que tenía en mosaico (con su barra, el margen
y el hueco); al volver a una de mosaico, se rehace el mosaico. Hyprland recibe la variable en
`modules/theme.lua` (`windows = "…"`) y `modules/rules.lua` hace flotar todo en las tradicionales.

El módulo común `windowing/traditional.lua` ofrece cálculo del área útil, límites de tamaño y
seguimiento entre monitores; `plasma/hypr/placement.lua` es su primer adaptador. Las futuras skins
tradicionales pueden reutilizarlo con su autoridad de marcos/interacción. Véase
[la política y sus pruebas](../../../docs/TRADITIONAL_WINDOWS.md).

## Campos de `skin.json`

| Campo | Para qué |
| :--- | :--- |
| `id`, `name`, `imitates`, `upstream`, `description`, `preview` | Identidad: qué escritorio reproduce, enlace al original y captura (`assets/skin-previews/`) |
| `windows` (+ `traditional`) | Mosaico o WM tradicional (arriba) |
| `palette` | Motor de colores: `matugen` (dinámico desde el fondo), `omarchy` (`colors.toml` de Omarchy) o `breeze` (paleta fija de KDE) |
| `notifications` | Dueño de `org.freedesktop.Notifications`: `"swaync"` (por defecto; default) o `"shell"` (el servidor de Quickshell: avisos de Plasma en Plasm, de Omarchy en Retro). El gestor cierra o arranca swaync al cambiar de skin |
| `fileManager` | `.desktop` del gestor de archivos de la skin cuando Ajustes → Aplicaciones predeterminadas está en modo «Según la skin» (por defecto `org.kde.dolphin.desktop`; en Retro `org.gnome.Nautilus.desktop`) |
| `defaultTheme`, `themes` | Tema por defecto (dinámico/estático), temas incluidos y qué temas del original acepta |
| `look` | Fondo por defecto (de `~/Pictures/Wallpapers`), redondeo, borde, huecos del mosaico, btop |
| `bar` | Alto, posición (`bottom`), esquinas y workspaces de la barra |
| `fonts` | Fuentes de la skin (las de cada tema de Retro mandan sobre éstas) |
| `hooks.settingsChanged` | Script relativo a la carpeta de la skin que recibe `export --no-reload` cuando un gestor común guarda un ajuste; no debe escribir la configuración del usuario |
| `hooks.gtkTheme` | Script relativo que recibe `set light\|dark` o `reload` desde el gestor GTK común. Permite usar el estilo GTK original de la skin, conservando el formato GTK y elecciones explícitas del usuario; sin cerrar aplicaciones. Sin hook se conserva el comportamiento común |
| `hooks.skinChanged` | Script relativo que recibe `event before\|after ANTERIOR ACTUAL` para las skins involucradas. Before ocurre antes de mutar perfiles; si falla se aborta y se intenta recuperar el auxiliar anterior. After ocurre tras recargar el shell. Sólo actuar sobre auxiliares autorizados explícitamente; sin lanzar un segundo shell ni cerrar apps |
| `hooks.sharedSettings` | Sólo adaptadores incluidos/revisados: objeto `{script, requiresConfigFile, intervalMs}`. El shell principal entrega `shared` independientemente de la skin activa; prerequisito relativo a XDG_CONFIG_HOME, intervalo1000–30000ms, recibo JSONv1/applied booleano. No carga/habilita proveedores ni concede ejecución a temas/skins descargados. Sin watcher/demonio nuevo; detalles en BREEZE_R4_RESULTS §228 |
| `parts` | **Mapa de archivos** de la skin: QML, Hyprland, colores y scripts (rutas desde la raíz del repo; un test comprueba que existen) |
| `requires`, `recommends`, `catalog` | Requisitos (ids del catálogo de `requirements.json`, o propios en `catalog`) |

## Crear una skin, paso a paso

Para una skin de comunidad empieza por el [taller de creación](../../../docs/CREAR_SKIN.md).
`bwm skin-new` rellena esta plantilla y `bwm skin-validate` comprueba el paquete local.
Los pasos siguientes describen la integración de módulos en el **checkout de BWM**.

1. Copia `_template/` a `<tu-id>/` y rellena `skin.json`. Empieza por `windows`.
2. Elige `palette` según el ecosistema de temas del escritorio que imitas: la finalidad de BWM es
   que los temas de ese escritorio funcionen tal cual.
3. Interfaz (Quickshell): crea sus módulos en su propia carpeta (`quickshell/ii/modules/ii/<tu-id>*`)
   y cárgalos sólo en tu skin desde `quickshell/ii/panelFamilies/IllogicalImpulseFamily.qml`
   (`extraCondition`). Añade esas rutas a `parts.quickshell`.
4. Colores de Hyprland y apps: reutiliza el motor de tu `palette` (plantillas en `matugen/templates`
   o `hypr/omarchy/themed`) y anota los archivos en `parts.colors`/`parts.hyprland`.
5. Animaciones: `<tu-id>/hypr/animations.lua` con las curvas, `hl.animation` y reglas de capa
   de animación del escritorio original (`modules/appearance.lua` carga sólo el de la skin activa;
   sin archivo quedan las de Hyprland por defecto). Anótalo en `parts.hyprland`.
6. Atajos propios: `hypr/keybinds.json` vía `scripts/keybinds-manager.py`.
7. Captura en `assets/skin-previews/` y requisitos en `requires`.
8. Comprueba: `bwm skins` (aparece con su tipo de ventanas), `bwm check --skin <tu-id>` y
   `python3 -m unittest tests/test_skins.py`. Actívala con `bwm skin <tu-id>`.

Más contexto (qué se conserva entre skins, compatibilidad con temas, estructura modular):
`docs/SKINS.md`.

BWM incluye sólo estas tres skins. Las adicionales se publican por separado en
[`bwm-skins`](https://github.com/saselandia/bwm-skins) y aparecen en BWMenu → Añadir skins.
El índice se genera en ese repositorio, con `build --catalog-root /ruta/bwm-skins`.
[Guía de publicación y estado del soporte externo](../../../docs/SKIN_CATALOG.md).
