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

El nuevo `src/breezebars/KWinBlur.cpp` reproduce la captura local de KWin 6.7.5
para las superficies que publican una petición de desenfoque. Conserva sus 15
intensidades, offsets, dimensiones lógicas y kernels downsample/upsample. La
división de QSize redondea: 180/8 da 23, no 22. La máscara se escala y redondea
respecto al origen del recorte, como el `effectiveShape` de KWin, y se aplica
sólo al fondo; el SVG mantiene sus bordes suavizados originales.

El orden también importa: KWin filtra el fondo **antes** de pintar la sombra de
la propia ventana. `KdeShadow` prepara ese fondo antes de componer los ocho tiles
originales. La superficie posterior pinta su SVG una sola vez. Capturar la sombra
y filtrarla aclaraba esquinas de Nordic hasta 32/255, aunque el interior pareciese
correcto. No se corrige cambiando opacidades del tema ni con radios propios.

La captura sin filtrar se conserva por superficie y salida y se actualiza sólo
en lo dañado: volver a capturar el framebuffer completo en un repintado parcial
realimentaría contenido anterior de la propia ventana. La caché tiene límites
de 32 vistas y 16 millones de píxeles lógicos; invalida geometría, formato e
identidad y libera las superficies destruidas por eventos de renderizado.
Los estados GL se restituyen, incluida la caché de viewport del compositor.

El puente conserva las preferencias KDE `BlurStrength`, `Saturation` y
`NoiseStrength`. El renderer usa la matriz lineal de saturación y ruido aditivo
gris repetido en 256×256, con semilla propia por proceso. Como KWin también usa
una semilla de tiempo, no se espera identidad píxel a píxel del ruido aleatorio.
Las comparaciones deterministas lo desactivan en ambos compositores.

**Comprobado:** Sweet, Nordic, Layan, default y Blur-Glassy, escalas 1 y 1,5,
fondo de colores contrastados,
ventana de 600×320, recreación, tamaño pequeño, opacidad y modificación/restauración
de una zona de 12×12 del fondo: 90 comparaciones con máximo 2/255, sin errores GL,
con liberación de capturas, cierre del compositor con sombras vivas y sesión
anfitriona sin cambios. El ensayo usa el `kwin.lua` real de la skin, con estado y
compositores privados, y no sólo una configuración manual del renderer.

La ruta nueva admite renderizado SDR de 8 bits en salidas sin rotación. HDR,
recortes que salen de la salida, transformaciones de salida/efectos y la opción explícita
`render:use_shader_blur_blend=true` conservan el renderer de Hyprland. Los plugins
anteriores también conservan esa aproximación; no se instalan ni cargan en caliente.
Su ajuste de cuatro pasadas evitaba la contaminación de fondo lejano de las siete
pasadas anteriores (37/255 frente a 2/255 en `distant`), pero no equivalía a KWin.

Las pruebas están en `check-r6-surfaces.py --native-theme-blur --kwin-blur`;
`--partial-damage --fixture-size 600,320 --blur-pattern color-edge` comprueba los
repintados parciales. `--effects` conserva los ensayos de regiones solicitadas y
del veto de desenfoque por reglas del usuario. Sólo usan escenas de prueba.

Además pasan 28 comparaciones de `widgets/tooltip` (Sweet/Layan a escalas 1,25 y 2),
14 de fondo lejano (máximo 1/255), 14 con intensidad 6 y saturación 100 (máximo 4/255)
y siete con ruido 5 (máximo 4/255 entre semillas distintas). El ruido añade entre
0 y 2 niveles tras la capa Sweet, con media ~0,61, acorde con su alfa.
El efecto desactivado conserva alfa/recursos en siete casos (máximo 1/255 y cero
ejecuciones del renderer). En una ventana decorada se comprueba la región pedida,
su retirada sin restos y el veto de una regla `no_blur`; esto no certifica paridad
de todos los píxeles de las decoraciones. La prueba de daño usa una subsuperficie
raster de 12×12 y deja quietos el padre EGL y la ventana Plasma.

**Despliegue:** instalado mediante `make install` atómico, con el mismo SHA256 del
candidato ensayado. El compositor diario conserva el módulo anterior hasta el
próximo inicio de sesión; no se ha usado unload/load ni cerrado aplicaciones.
Su preferencia `blurEnabled=false` sigue igual. `breezebars-blur` estará disponible
al adoptar el módulo nuevo. No se certifican todos los efectos/plugins de KWin.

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

## Sombras exteriores de ventanas

La decoración Aurorae/KDecoration y la sombra que un cliente integra en su propia
superficie se conservan como fuentes originales. Medir sólo la imagen que entrega
KDecoration no acredita la sombra final de todas las ventanas. Sweet y Nordic
pueden compartir recursos de decoración sin que eso explique la composición de
una ventana con marco propio en el escritorio real.

La comparación controlada con KWin reprodujo una pérdida de sombra en BWM:
Hyprland 0.56.2 anuncia maximizado y todos los bordes en mosaico incluso a una
ventana flotante. Los clientes que responden quitando su sombra dejan de enviarla.
El antiguo respaldo de BWM añadía la sombra de la decoración elegida; con Sweet
resultaba mucho más tenue que la sombra original que se había perdido.

`ClientFrame.cpp` recupera el contrato xdg de las ventanas Wayland con marco propio,
flotantes y libres: estados normales, tamaño confirmado por el cliente, superficie
completa y coordenadas correctas de pintura, daño y entrada. Los mínimos/máximos
excluyen el margen de sombra; las asas de redimensionado conservan la región de
entrada publicada por la aplicación. La sombra no reserva espacio de colocación.
No se cambia el SVG, la opacidad ni la configuración GTK del usuario.

La Lua de la skin Breeze activa esta ruta cuando el plugin dispone de todos los
hooks necesarios. La ruta anterior permanece disponible al desactivarla o si la
ABI no es compatible. Se respetan geometrías explícitas, `bwm-keep-geometry`,
ventanas especiales/minimizadas y estados de maximizado/encaje/pantalla completa.
Las sombras X11 se amplían por separado en §431 del contexto (abajo); la paridad de
todos los clientes/efectos queda fuera de esta corrección CSD Wayland. Su adopción diaria requiere iniciar sesión de nuevo después del
`make install` atómico; no se recarga el plugin en caliente.

La prueba reproducible `src/breezebars/check-r6-surfaces.py --kind csd` usa el mismo
cliente GTK y los mismos recursos de tema en KWin y Hyprland aislados. Compara
sólo los píxeles exteriores al marco completo, incluidos los superiores; el
contenido de otra ventana que cambia de posición no cuenta como sombra. También
prueba foco, tamaños, mínimos, asas, arrastre y restauración del protocolo.
La opción Firefox usa un perfil temporal vacío para verificar que las dimensiones
confirmadas y las del compositor sigan coincidiendo. Desde §432 también compara
píxeles laterales/inferiores de una página local frente a KWin. Las pruebas anteriores
de tamaños no certificaban esos píxeles. No usa el perfil personal.

Comprobado el 2026-12-01: 28 comparaciones exteriores con Sweet/Nordic a escalas
1/2, error 0/255, incluidos tamaños, foco y subsuperficies; 12 comparaciones de
sus decoraciones originales, error máximo 1/255. También se verifican gestos,
restauraciones, geometría de Firefox y el estilo GTK adw-gtk3-dark. Las 65 pruebas
Python de regresión pasan. Los informes distinguen el resultado gráfico de los
movimientos concurrentes del cursor en la sesión anfitriona; se mantiene esa
guarda. Módulo instalado atómicamente y adopción confirmada tras el inicio de
sesión del usuario: ruta nativa activa y marco/geometría real coincidentes en
Firefox. La comprobación de sesión no certifica todas las aplicaciones X11 ni
una igualdad completa con la captura de la VM (BWM_CONTEXT §427).

## Recorte rectangular con subsuperficies opacas (§432)

El usuario detectó una regresión real tras adoptar la ruta CSD: en Firefox podían
cortarse las sombras externas a la derecha y abajo. El tamaño y `client-buffer`
eran correctos, pero sólo la textura se había desplazado al origen del búfer.
La región opaca de una subsuperficie seguía trasladándose al origen anterior y
la optimización de oclusión descartaba fondo bajo la sombra. No era una propiedad
del tema Sweet ni se corrige aumentando la opacidad.

La corrección en `ClientFrame.cpp` transforma las regiones opacas con la misma
caja y escala que las imágenes, respetando alfa y límites del cliente. Es general,
sin clases de aplicaciones. Se añade al conjunto de hooks obligatorio; si falta
alguno, no se activa una ruta CSD incompleta. `surfaceRegionsVersion=1` en
`breezebars-client-frame` distingue el módulo corregido de las versiones anteriores.
La nueva prueba `--csd-opaque-subsurface` reproduce el recorte frente a KWin;
un marcador pequeño no cubría esa estructura. Sweet + Breeze GTK, 14 casos a
escalas 1/2: error exterior 48/255 con el módulo anterior y 0/255 con el corregido.
Firefox con página local también coincide en los laterales y borde inferior en
ambas escalas, pero esa página ya coincidía con el módulo anterior: no reproduce
todo el caso real del usuario. La aceptación de su ventana/contenido sigue pendiente.
Su adopción diaria requiere el siguiente inicio de sesión, tras instalar el candidato
probado de forma atómica.

## La base GTK también determina la sombra y las esquinas

La revisión del 2026-12-01 encontró que la skin Breeze seguía importando
adw-gtk3-dark en sus aplicaciones GTK. Recuperar la superficie nativa destapó su
radio de 15 px y su sombra más corta; la VM usaba Breeze GTK (radio de 5 px).
Que el compositor dibujase un buffer con sombra no demostraba que fuese el mismo
marco de la referencia.

La skin tiene ahora su propio proveedor GTK, mediante `hooks.gtkTheme`. Importa
Breeze GTK original y los colores calculados por KColorScheme con el código de
kde-gtk-config en `src/bwm-gtk-colors`. No ajusta radios ni intensidades por nombre
del tema global. El CSS de Breeze GTK v6.8.0 compilado desde KDE es idéntico al de
la VM. Los envoltorios `BWM-Plasma-1/2` sólo permiten recargar los colores en vivo;
las elecciones GTK explícitas se respetan al aplicar la paleta. El proveedor común
de default/Retro conserva su integración anterior. El instalador y el catálogo
incluyen los requisitos nuevos.

La prueba cruzada compara BWM con el recurso de la VM dentro de KWin: 14 casos a
escalas 1/2, error exterior 0 y esquinas idénticas. Un control negativo con Adwaita
anterior produce error exterior de 46/255. Esto corrige la falsa conformidad de
comparar el mismo GTK equivocado en ambos sistemas. En la sesión real se aplicó
sin cerrar Firefox: mismo PID/tamaño principal, margen exterior de 45 px y radio
pequeño, comprobados en recortes del marco visible. No requirió otro login ni
recargar el plugin. Detalle y límites en BWM_CONTEXT §428.

## Sombras al instalar o cambiar un tema global

El soporte está en la skin y carga los formatos originales; no hay una tabla de
intensidades por nombre de tema. El origen depende del tipo de marco:

| Marco | Origen de la sombra | Alcance actual |
| :--- | :--- | :--- |
| Decoración del servidor (SSD) | KDecoration3/Aurorae seleccionado y sus recursos/estados originales | Sweet/Nordic ensayados frente a KWin a escalas 1/2, error máximo 1/255; otros plugins dependen de su compatibilidad con el auxiliar |
| Marco propio que incluye sombra (CSD Wayland) | Buffer del cliente, conservando su margen | GTK3 Breeze contrastado con el recurso de la VM; el tema GTK es un componente separado del global |
| CSD Wayland con borde sólo de redimensionado (sin sombra propia) | Recorte a `xdg_geometry` + radio y sombra de la decoración activa (`ResizeInsetOnly`, §434) | Clasificación por protocolo (`input`/`opaque`/margen ≤ 16 px), sin listas de apps; mantiene las asas de redimensionado de 10 px y redondea subsuperficies de marco completo |
| CSD sin sombra propia, Wayland o X11 | Respaldo de BWM con la sombra de la decoración elegida, donde procede | Decisión por protocolo, márgenes y tipo; extensión de BWM, sin listas de aplicaciones |
| CSD X11 con márgenes GTK positivos | Buffer de la propia aplicación | Se evita una segunda sombra; los márgenes a cero se distinguen de los positivos |
| Hints de sombra X11 | Ocho pixmaps originales de `_KDE_NET_WM_SHADOW` | Lectura asíncrona acotada y composición compartida con Wayland, a partir de §431; necesita cargar el plugin nuevo al iniciar sesión |

Un nuevo tema compatible con una sombra de decoración mayor/menor se procesa por
la misma ruta; no requiere generar otra sombra de BWM. Si dos paquetes comparten
las mismas piezas, coincidirán. Firefox puede conservar su sombra al cambiar el
global porque sigue usando el mismo tema GTK, como en la referencia Plasma.
Esto no certifica efectos/scripts de KWin ni todos los paquetes descargables.

La comprobación específica de Dolphin (2026-12-01, BWM_CONTEXT §430) usa una ventana
nueva real, con marco KDE: la sombra sí cambia los píxeles exteriores en la sesión
diaria. Desactivarla sólo para esa ventana elimina el halo; reactivarla reproduce
exactamente la imagen inicial. Para ese tamaño y estado, el motor Aurorae original
de la VM y el auxiliar de BWM entregan una imagen de sombra idéntica byte a byte:
Sweet-Dark, margen 10 px y alfa máximo 18/255. Es muy tenue. Esta comparación del
recurso y de la pintura diaria no equivale a comparar escenas completas de ambos
compositores ni a resolver los casos de Codex/Steam sin decoración.

La ampliación posterior (§431) resuelve estos casos por características de la ventana,
sin reglas para esos nombres. Se conserva una sombra publicada por protocolo KDE o
integrada en un buffer con márgenes; si una ventana CSD normal no aporta ninguna de
ellas, BWM puede añadir la de la decoración activa. Una declaración Motif «sin marco»
no obliga a perder esa sombra ni a añadir una segunda barra. Las preferencias explícitas
`no_shadow`, `decorate=false` y `breezebars:no_bar` siguen mandando. Pantalla completa,
menús, tooltips, docks y ventanas no gestionadas mantienen sus exclusiones.
La aceptación en la sesión diaria de esta ampliación requiere otro login; las pruebas
aisladas no certifican cada versión de Chromium/Electron ni todos los programas futuros.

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

Fuentes primarias: [KWin 6.7.5, blur y shaders](https://github.com/KDE/kwin/tree/v6.7.5/src/plugins/blur),
[KSvg 6.29, FrameSvg](https://github.com/KDE/ksvg/blob/v6.29.0/src/ksvg/framesvg.cpp),
[selectores de libplasma 6.7.5](https://github.com/KDE/libplasma/blob/v6.7.5/src/plasma/private/theme_p.cpp),
[observador del efecto](https://github.com/KDE/libplasma/blob/v6.7.5/src/plasma/private/blureffectwatcher.cpp),
[ToolTipDialog original](https://github.com/KDE/libplasma/blob/v6.7.5/src/declarativeimports/core/tooltipdialog.cpp),
[Plasma Integration 6.7.5](https://github.com/KDE/plasma-integration/blob/v6.7.5/qt6/src/platformtheme/khintssettings.cpp),
[formatos de estilos de Plasma](https://develop.kde.org/docs/plasma/theme/theme-elements/),
[Kvantum y recarga de la integración de plataforma](https://github.com/tsujan/Kvantum/issues/861).
