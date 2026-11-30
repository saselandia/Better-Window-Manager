# Temas de Plasma: panel, desplegables y aplicaciones

Revisión del 2026-11-29/30, con Plasma/libplasma 6.7.5, KSvg 6.29.0, Qt 6.11.2,
Kvantum 1.1.8 y Hyprland 0.56.2. No es una certificación de todos los temas de KDE.

## El tema conserva sus recursos y geometría

El host carga el `Panel.qml`, los applets y los marcos originales instalados de
Plasma. La opacidad, los SVG, las máscaras y los márgenes vienen del estilo de
Plasma. No se añaden radios, opacidades, bordes ni cambios a los paquetes Sweet,
Nordic u otros. Un tema global se aplica según sus componentes reales; una imagen
de muestra puede incluir preferencias o componentes que su paquete no declara.

Los estilos de Plasma, el esquema de color, los iconos, las decoraciones y el
estilo de aplicaciones son componentes diferentes del formato nativo de KDE.
Kvantum interviene en aplicaciones Qt como Dolphin; la barra y Kickoff usan los
SVG de Plasma. No se fuerza Kvantum a los temas que declaran otro estilo.

## Máscaras antiguas después de cambiar de estilo

La prueba de una vista reutilizada frente a otra recién creada reprodujo dos
fallos: Sweet Ambar Blue → Nordic y Layan → Utterly-Round conservaban una máscara
anterior aunque los píxeles pintados ya fueran los del nuevo estilo.

En KSvg 6.29, `FrameSvgPrivate::alphaMask()` retiene `maskFrame` mientras coincidan
el tamaño, los bordes y la ruta lógica. El cambio de estilo puede mantener los
tres, y `clearCache()` no renueva los márgenes de ese objeto. Por eso limpiar la
caché, actualizar una propiedad o volver a pedir la máscara no basta para todos
los temas.

`PanelViewHost` mantiene un lector `KSvg::FrameSvg` para la máscara del fondo
original. Usa su image set, ruta, prefijo, bordes, escala, tamaño, colores y estado,
y lo recrea al cambiar el tema o al actualizarse el SVG. La región conserva el
desplazamiento flotante del `Panel.qml`. No modifica el objeto que pinta el panel
ni sus bindings. Si cambia el contrato del QML instalado, conserva la lectura
original de `panelMask` en vez de adivinar una geometría.

La prueba `check-native-theme-cycle.py` compara píxeles, máscara efectiva y
márgenes con vistas nuevas. Comprueba también el `PopupPlasmaWindow` moderno y la
reapertura del `Dialog` antiguo, además de los cuatro bordes sin bucles de binding.
Es una prueba de renderizado Qt offscreen: no acredita el desenfoque del compositor
ni la interacción del lanzador. Sus PNG contienen sólo elementos de prueba.

**Resultado:** 15 estilos distintos, 17 pasos y 4/4 casos QtTest aprobados. Incluye
default, Sweet y sus variantes, las seis variantes Nordic, Layan, Gently,
Blur-Glassy, Utterly-Round y Se7enAeroStyle. No se extrapola a estilos no probados.

## Desenfoque sin mezclar zonas lejanas del fondo

### La referencia del usuario y el estado del efecto

La VM de las capturas tiene KWin/libplasma 6.8.0 y KSvg 6.31.0. Una consulta de
sólo lectura confirma que su efecto `blur` está **sin cargar**, aunque lo declara
compatible. El SVG de Sweet `dialogs/background.svgz` es idéntico al del equipo
(SHA256 `ecaf59b699e2b06ff39fc652cc84cf0504614d40e4fd3ff681347f34e408bb3c`),
con alfa 0,7 en el centro. BWM tenía desenfoque activo: la mezcla de colores del
fondo hace que la superficie parezca más opaca. Esto explica la diferencia de
las capturas sin suponer que se haya perdido el alfa de Sweet.

En este equipo se ha establecido la preferencia nativa `kwinrc [Plugins]
blurEnabled=false`, con notificación KConfig; el puente la aplica globalmente.
Es una elección del perfil del usuario para igualar la referencia, no un nuevo
valor forzado para todos los usuarios. El efecto puede activarse desde las
preferencias de KDE y los temas conservan sus opacidades originales.

### Selección compartida de las variantes del tema

Había además un fallo independiente que Sweet no delataba: Hyprland sigue
anunciando el protocolo de efectos de fondo cuando su desenfoque está apagado.
El observador de libplasma interpreta esa capacidad como un efecto activo y,
después de su temporizador, selecciona `translucent/`. Blur-Glassy reproduce el
cambio de recurso al recrear la ventana. En KWin sin el efecto la selección es
la ruta normal del tema.

`ThemeEffectPolicy` mantiene los selectores del `KSvg::ImageSet` compartido de
Plasma según la preferencia KDE y la disponibilidad del efecto: `translucent`
con desenfoque, lista vacía sin él. Usa la API pública de KSvg y las mismas
rutas/fallbacks originales. Reacciona a notificaciones del tema, cambios de
capacidad y configuración KConfig, incluidas sustituciones del archivo. No
hay sondeo ni reglas por tema o por applet. Así lo reciben conjuntamente el
panel, Kickoff, desplegables, notificaciones y marcos nativos del anfitrión.
La misma implementación se exporta como `ThemeEffects` en `org.bwm.kcm` API 3 y
se carga sólo en Breeze dentro de Quickshell: OSD, cambiador y ayudas usan así
los mismos selectores. `BlurPath` conserva su interfaz para los adaptadores,
pero deja la búsqueda de variantes y fallbacks enteramente a KSvg.

Las ayudas de Quickshell también conservan `widgets/tooltip` con el efecto
apagado, como el `ToolTipDialog` original; se retira su sustitución por
`solid/dialogs/background`.

El arnés R6 ahora deja transparente el contenido del `Dialog` y del
`PopupPlasmaWindow` reales. Antes, un rectángulo de prueba opaco ocultaba el
alfa del interior: sólo acreditaba sombras/contornos. `--native-theme-blur`
añade un fondo contrastado; `--disable-native-blur` desactiva el efecto en ambos
compositores privados. Se comprueban píxeles, SHA256 del recurso elegido,
recreación/restauración y cambios de selectores en vivo. `--svg-prefix` permite
usar recursos originales como `widgets/tooltip`.

### Cuando el desenfoque está activo

El ajuste anterior añadía tres pasadas a las iteraciones de KWin. Con una región
pequeña sobre un tablero parecía coincidir, pero el desenfoque global de Hyprland
mezclaba colores mucho más lejanos que la captura limitada de KWin. En el patrón
`distant`, una zona amarilla a 210 px de la región daba un error máximo de 37/255
con siete pasadas, frente a 2/255 con cuatro. Ahora se conserva el número de
iteraciones de KWin, sin las tres adicionales.

Esto mejora la localidad; no hace equivalentes los renderizadores. En el patrón
de cuadrantes el máximo pasa de 2/255 a 17/255, y en tablero el máximo es 6/255 a
escala 1 y 5/255 a 1,5. Hyprland no reproduce la captura por región, el muestreo,
el ruido ni la matriz de saturación de KWin. Los valores de brillo y contraste
siguen neutros; no se vuelve a recortar por alfa ni a ampliar las máscaras.

Los ensayos están en `src/breezebars/check-r6-surfaces.py --effects`, con patrones
`checker`, `edge` y `distant`, siempre en compositores aislados. El ensayo de
tablero superó las comprobaciones de píxeles y limpieza, pero su comprobación
global de sesión detectó movimiento del cursor; ese informe completo no se marca
como aprobado.

## Dolphin: estilo en vivo e identidad de las carpetas

KDE Plasma Integration 6.7.5 no recrea un estilo si su nombre no cambia. Kvantum
carga su tema al construirse, así que pasar de Sweet a Sweet Mars podía dejar
Dolphin abierto con el anterior. `bwm-qt-style-sync` recarga sólo el Kvantum activo
cuando cambia el selector nativo. El puente KDE existente observa el archivo y
distribuye un aviso D-Bus; no hay un observador inotify por aplicación.

Se conservan los estilos explícitos, proxies y claves ajenas. Se admiten
`kvantum` y `kvantum-dark`; el catálogo reconoce también el formato nativo
`themes/<nombre>/Kvantum`. El aplicador de temas y la restauración notifican
`StyleChanged`, como KDE. Detalles, límites y pruebas:
[`src/bwm-qt-style-sync/README.md`](../src/bwm-qt-style-sync/README.md).

**Comprobado:** Dolphin real, en KWin virtual con D-Bus y configuración privados,
Sweet → Sweet Mars → Sweet, mismo PID y misma ventana. Cambian 411 795 píxeles y
al volver la captura es idéntica (0 píxeles diferentes). Candy aporta las carpetas
morada de Documentos y rosa de Descargas de la referencia; no requieren instalar
otro paquete de carpetas para esta instalación.

También faltaban en el equipo las asociaciones XDG de las carpetas estándar:
`xdg-user-dir DOCUMENTS` y `DOWNLOAD` devolvían el directorio personal. La nueva
utilidad común `bwm-user-dirs.py` completa sólo roles ausentes para rutas de los
defaults XDG que ya existen. No crea ni mueve carpetas, conserva enlaces y no
sobrescribe roles configurados (incluido `$HOME`, que desactiva un rol). Se ejecuta
al instalar/iniciar BWM, para Dolphin y Nautilus en todas las skins.

## Alcance

Los procesos anteriores a instalar el auxiliar Qt tienen que abrirse de nuevo
una vez para cargarlo; BWM no inyecta código ni los cierra. No se garantiza la
recarga en Qt 5, Flatpak o aplicaciones que fijan su propio estilo. El selector
de Kvantum no declara una asociación estándar con el tema global: BWM conserva
la elección manual cuando no cambia el global/estilo y sólo elige una coincidencia
instalada. No descarga automáticamente componentes ausentes.

Esta corrección no implementa efectos, scripts o plugins de KWin que Hyprland no
tiene. Tampoco convierte todas las preferencias de las capturas de los autores
en contenido de un tema global.

Fuentes primarias: [KSvg 6.29, FrameSvg](https://github.com/KDE/ksvg/blob/v6.29.0/src/ksvg/framesvg.cpp),
[selectores de libplasma 6.7.5](https://github.com/KDE/libplasma/blob/v6.7.5/src/plasma/private/theme_p.cpp),
[observador del efecto](https://github.com/KDE/libplasma/blob/v6.7.5/src/plasma/private/blureffectwatcher.cpp),
[ToolTipDialog original](https://github.com/KDE/libplasma/blob/v6.7.5/src/declarativeimports/core/tooltipdialog.cpp),
[Plasma Integration 6.7.5](https://github.com/KDE/plasma-integration/blob/v6.7.5/qt6/src/platformtheme/khintssettings.cpp),
[formatos de estilos de Plasma](https://develop.kde.org/docs/plasma/theme/theme-elements/),
[Kvantum y recarga de la integración de plataforma](https://github.com/tsujan/Kvantum/issues/861).
