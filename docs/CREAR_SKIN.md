# Wiki: Cómo crear tu propia skin de BWM

En BWM, cada skin es una carpeta autónoma con un manifiesto `skin.json` y, opcionalmente, sus propios archivos de Hyprland (`hypr/*.lua`), capturas, recursos y módulos de interfaz.

Esta guía te lleva de cero a tener una skin funcionando y lista para compartir en menos de 10 minutos. Usaremos **Luna** como ejemplo. Desde un checkout sin instalar puedes sustituir `bwm` por `./config/hypr/scripts/bwm`.

---

## 1. Crear el esqueleto en un comando

```bash
bwm skin-new ./luna --name "Luna"
bwm skin-validate ./luna
```

* El nombre de la carpeta (`luna`) es el identificador interno: minúsculas `a-z`, números, `-` o `_`, empezando por letra (máx. 64 caracteres).
* `--name "Luna"` es el nombre visible en BWMenu, la bienvenida y los selectores (admite espacios y acentos).
* Para un escritorio de ventanas flotantes con barra de título, añade `--windows traditional`.
* `bwm skin-new` nunca toca tu sesión activa ni sobrescribe una carpeta existente.

### Estructura recomendada de una skin externa

```text
luna/
├── skin.json                # Obligatorio: identidad, aspecto, paleta, requisitos
├── preview.png              # Opcional: captura para BWMenu y la bienvenida
└── hypr/                    # Opcional: módulos Lua de Hyprland propios de la skin
    ├── animations.lua       # Si falta, BWM usa las animaciones de default
    ├── misc.lua             # Opciones extra de Hyprland (opacidad, sombras, etc.)
    ├── rules.lua            # Reglas de ventana propias de la skin
    ├── lock.lua             # Configuración de bloqueo propia
    └── environment.lua      # Función function(original) -> tabla de variables Qt/entorno
```

---

## 2. Personalizar `skin.json`

Abre `luna/skin.json` y ajusta lo que define la personalidad de tu skin:

| Campo | Para qué sirve | Ejemplo |
| --- | --- | --- |
| `name`, `imitates`, `upstream`, `description` | Nombre visible, escritorio original que reproduce, enlace y resumen. | `"imitates": "Mi Escritorio"` |
| `windows` | `"tiling"` (mosaico) o `"traditional"` (ventanas flotantes con barra de título). | `"tiling"` |
| `palette` | Motor de colores: `"matugen"` (dinámico desde el wallpaper), `"omarchy"` (paleta viva/temas de Omarchy) o `"breeze"` (esquema KDE). | `"matugen"` |
| `look` | `rounding`, `roundingPower`, `borderSize`, `gapsIn`, `gapsOut`, `wallpaper`, `btopRounded`. | `rounding: 4, borderSize: 2, gapsIn: 6` |
| `bar` | `height`, `bottom` (`true`/`false`), `cornerStyle`, `showAppIcons`, `alwaysShowNumbers`. | `height: 36, bottom: true` |
| `fonts` | Familias tipográficas reales instaladas (`main`, `monospace`, `title`, etc.). | `"Inter"`, `"JetBrains Mono"` |
| `fileManager` | Gestor de archivos nativo cuando el usuario usa el modo «Según la skin». | `"org.kde.dolphin.desktop"` |
| `notifications` | `"swaync"` (por defecto) o `"shell"` (notificaciones dibujadas por Quickshell/host). | `"swaync"` |
| `firefox` | `{"theme": "native"}` si la skin respeta temas nativos de Firefox en lugar del CSS de BWM. | *(omitir para usar tema BWM)* |
| `polkitAgent` / `polkitEmbedded` | Lista de ejecutables del agente polkit o `true` si lo dibuja la propia interfaz. | *(por defecto `hyprpolkitagent`)* |
| `preview` | Ruta relativa a una captura dentro de la carpeta de la skin (o `""` mientras pruebas). | `"preview.png"` |
| `requires`, `recommends`, `catalog` | Requisitos del catálogo global (`config/hypr/skins/requirements.json`) o propios en `catalog`. | `["matugen", "swaync"]` |
| `parts` | Inventario de archivos propios que distribuye tu skin (rutas relativas a `luna/`). | `{"hyprland": ["hypr/animations.lua"]}` |

Consulta la [referencia completa de campos](../config/hypr/skins/README.md) y qué ajustes conserva BWM entre skins en [docs/SKINS.md](SKINS.md).

---

## 3. Añadir módulos Lua de Hyprland (sin tocar BWM)

BWM busca automáticamente archivos opcionales en `~/.local/share/bwm/skins/<id>/hypr/`:

* **`hypr/animations.lua`**: curvas bezier y animaciones de Hyprland. Si no existe, BWM carga automáticamente las de `default` sin mostrar ningún aviso.
* **`hypr/misc.lua`**: ajustes adicionales de `hl.config(...)` que sólo aplican en tu skin (BWM restaura los valores comunes al salir de la skin).
* **`hypr/rules.lua`**: reglas de ventana de la skin (`hl.window_rule(...)`).
* **`hypr/environment.lua`**: debe devolver una función `function(original) return { ... } end` para añadir rutas/variables Qt o de entorno sin perder las del usuario.

Ejemplo mínimo de `luna/hypr/misc.lua`:

```lua
hl.config({
    decoration = {
        active_opacity = 0.96,
        inactive_opacity = 0.90,
        blur = { enabled = true, size = 8, passes = 3 },
    },
})
```

---

## 4. Probar sin tocar tu sesión (descubrimiento y validación)

```bash
bwm skin-validate ./luna
prueba=$(mktemp -d)
mkdir -p "$prueba/bwm/skins"
cp -R ./luna "$prueba/bwm/skins/"
XDG_DATA_HOME="$prueba" bwm skins
```

* `bwm skin-validate` comprueba el esquema JSON, los requisitos declarados y que todas las rutas de `parts`/`preview` existan dentro de la carpeta, sin ejecutar código.
* `XDG_DATA_HOME="$prueba" bwm skins` comprueba que BWM descubre **Luna** y evalúa sus requisitos sin afectar a tu sesión.

---

## 5. Activarla en vivo en tu sesión

Enlaza la carpeta en el directorio de skins de usuario para iterar al instante:

```bash
skins="${XDG_DATA_HOME:-$HOME/.local/share}/bwm/skins"
mkdir -p "$skins"
ln -sT "$(realpath ./luna)" "$skins/luna"
bwm check --skin luna
```

Guarda tu skin actual y pruébala:

```bash
anterior=$(bwm skin)
bwm skin luna
```

Qué comprobar al probarla:
1. **Aislamiento de perfil**: BWM crea `~/.config/illogical-impulse/config-luna.json` sin sobrescribir `config-default.json`.
2. **Colores y apps**: cambia de fondo con `Alt + W` y comprueba bordes, barra, Kitty, GTK, Spotify y Discord.
3. **Ida y vuelta**: vuelve con `bwm skin "$anterior"` y regresa a `bwm skin luna`; tus ajustes compartidos (red, pantallas, idioma, gestor de archivos, workspaces, cursor, luz nocturna) deben permanecer intactos.
4. **Retirar la prueba**: vuelve a tu skin habitual y ejecuta `unlink "$skins/luna"`.

---

## 6. Paneles propios en Quickshell y publicación

* Sin código QML propio, una skin nueva hereda automáticamente la barra, notificaciones, selector de fondos y polkit comunes de BWM (configurables desde su perfil `config-<id>.json`).
* Si quieres reproducir un panel, lanzador o menú propio de otro escritorio en Quickshell, sigue la [guía de integración modular](../config/hypr/skins/README.md#crear-una-skin-paso-a-paso) (código propio en `config/quickshell/ii/modules/<id>/`, activado por condición en `IllogicalImpulseFamily.qml`).
* Para que cualquier usuario pueda encontrarla e instalarla desde **BWMenu → Añadir skins**, publícala en el catálogo de comunidad siguiendo [docs/SKIN_CATALOG.md](SKIN_CATALOG.md).

### Lista rápida antes de compartir tu skin

- [ ] `bwm skin-validate ./mi-skin` pasa sin errores.
- [ ] `bwm check --skin mi-skin` verifica todos los requisitos.
- [ ] Incluye `preview.png` y explica en `themes.compatibility` qué temas del escritorio original soporta.
- [ ] Incluye licencia y procedencia de cualquier recurso de terceros.
- [ ] Probada la ida y vuelta (`default` / `retro` / `plasma` ↔ `mi-skin`) conservando ajustes compartidos y sin cerrar aplicaciones.
