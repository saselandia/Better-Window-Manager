# Geometría de ventanas tradicionales

Breeze utiliza `config/hypr/windowing/traditional.lua`, un módulo común reutilizable por otras
skins tradicionales. `skins/plasma/hypr/placement.lua` conserva la colocación Smart y las
preferencias de `kwinrc`; `breezebars` aporta el marco y los datos nativos del cliente.
No cambia las skins en mosaico ni el modo flotante de Omarchy.

## Criterio y fuentes

Se contrastaron las fuentes de **KWin 6.7.5** disponibles en `build/r6-upstream/kwin-6.7.5`:
`src/window.cpp` (`keepInArea`, `moveToArea`, `sendToOutput`), `src/xdgshellwindow.cpp`
(`sendConfigure`) y `src/placement.cpp`. Fuentes originales:
[KWin 6.7.5](https://invent.kde.org/plasma/kwin/-/tree/v6.7.5/src).
El protocolo [xdg-shell](https://gitlab.freedesktop.org/wayland/wayland-protocols/-/blob/main/stable/xdg-shell/xdg-shell.xml)
expresa el tamaño en coordenadas de superficie y permite comunicar límites recomendados sin
paneles mediante `configure_bounds`.

La política actual conserva el tamaño elegido por el cliente o por el usuario. Se retiró la
ampliación proporcional entre monitores y el mínimo por listas de aplicaciones introducidos
en la primera versión (§403 del contexto).

## Política aplicada

- Área útil en unidades lógicas: resolución, escala, giro, reservas reales del panel y cuatro
  bordes reales de la decoración. Margen de Breeze: 10 px.
- **Una regla general de apertura para toda ventana normal redimensionable**, según el tipo,
  parentesco y límites de protocolo. Sin distinguir nombres, clases o etiquetas de navegador.
  Marco máximo inicial: 85 % de cada dimensión útil. Mínimo inicial de contenido: 800×500,
  reducido cuando la pantalla es pequeña al 50 % del ancho / 55 % del alto útiles, descontando
  la decoración. Los mínimos/máximos del cliente prevalecen. Smart coloca con el tamaño final.
- Los diálogos, ventanas transitorias, tipos especiales y ventanas fijas conservan su tamaño
  nativo; se limita lo que no cabe cuando sus límites lo permiten. No se intenta reconocer un
  splash por el nombre de una aplicación o por un umbral de tamaño. Si una aplicación anuncia
  una ventana de carga como una principal normal redimensionable, recibe la regla general.
- **Entre monitores, una ventana que cabe y no fue reducida automáticamente conserva su tamaño.**
  Se permite que cruce parcialmente una unión. No se amplía en proporción a la resolución.
- Si su marco es mayor que el área útil del monitor **bajo el puntero**, se adapta como máximo
  al **90 % de cada dimensión útil**, dejando algo de aire alrededor, siempre dentro de los
  mínimos/máximos de la aplicación. Sólo se activa si desbordaba: una ventana que ya cabe, aunque
  ocupe más del 90 %, conserva el tamaño elegido. Se aplica **durante el movimiento**, sin esperar
  a soltar. `breezebars` actúa después de que Hyprland haya
  procesado esa entrada, conserva el punto relativo de agarre, aplica `warpPositionSize()` y
  rebasa el arrastre con la API pública `updateDragWindow()`. No termina/reinicia el gesto ni
  modifica captura, foco o puntero.
- **Al volver a una pantalla donde cabe, recupera el tamaño anterior a la reducción automática**,
  durante el gesto y con el mismo agarre. Funciona desde la barra, desde una petición CSD de la
  aplicación y con Alt + clic izquierdo. La memoria conserva dimensiones exactas, sin ampliación
  proporcional ni acumulación de reducciones, tanto en un mismo gesto como entre gestos separados.
  Si pasa por una pantalla intermedia, recupera hasta donde permitan su área útil y los hints.
  Redimensionar a mano o recibir otro tamaño del cliente sustituye el tamaño recordado;
  MBIND_RESIZE lo descarta incluso si se acaba en las mismas dimensiones. La memoria pertenece a
  la identidad nativa débil de esa ventana, no a su dirección reutilizable, y se limpia al
  desactivar el ajuste o recargar la configuración. No se guarda en disco. Los traslados por
  dispatcher y los cambios de resolución/reservas sin arrastre siguen el ajuste Lua al 90 %
  si desbordan, sin memoria de restauración.
- El seguimiento responde a eventos de workspace, disposición de monitores y apertura/cierre
  de capas. **No hay un temporizador permanente por ventana.** Si existe un traslado pendiente,
  en un plugin anterior se espera al fin del arrastre. Con `geometry.liveFit`, la parte Lua
  sólo toma referencia durante el gesto: el ajuste lo hace el plugin y no se repite al soltar. Durante los
  primeros 2 s de una apertura hay una guarda acotada de crecimiento tardío (cada 50 ms), que
  termina al interactuar el usuario. Al quedar estable no sigue consultando.
- Los ajustes fuera del movimiento (apertura o cambio de área sin arrastrar) usan la etiqueta temporal propia `bwm-fitting` con `no_anim=true`
  durante 50 ms, y la retiran por dirección/PID/identidad. No se impone un `set_prop` ni se
  cambian las animaciones globales o los overrides del usuario. Una recarga limpia etiquetas
  interrumpidas para que no quede ninguna ventana con animaciones deshabilitadas.
- Fullscreen, maximizado BWM, snapping, minimizadas, especiales, fijadas, juegos y geometrías
  explícitas conservan su autoridad. Las reglas KDE de tamaño/posición/pantalla también mandan.
  Opt-out del usuario: etiqueta `bwm-keep-geometry`, en su Lua cargado al final.

Si el mínimo de una aplicación supera la pantalla, se respeta y se deja accesible la esquina
superior izquierda. Una salida sin modo válido o con todo el espacio reservado se deja en
espera; no se considera un escritorio de 1×1. No se escribe configuración del usuario.

## Validación y activación

Pruebas Lua ejecutadas desde Python: `test_traditional_geometry.py`, `test_plasma_placement.py`;
regresiones de reglas KDE y manifiestos. Cubren: regla general acotada, tipos fijos/transitorios,
20 viajes sin cambiar tamaño ni posición si la ventana cabe, reducción fuera de un gesto sin
ampliación proporcional, memoria nativa de ida/vuelta sin deriva, arrastre pausado, reservas, giro/escala, identidad reutilizada, monitor sin modo,
limpieza de la etiqueta temporal y ausencia de temporizadores permanentes.

Ensayo real aislado:

```sh
mkdir -p build/traditional-geometry
c++ -fPIC -pie -std=c++20 -O1 tests/traditional_window_client.cpp \
  -o build/traditional-geometry/client $(pkg-config --cflags --libs Qt6Gui)
python3 tests/check_traditional_nested.py --module src/breezebars/breezebars.so \
  --client build/traditional-geometry/client --report build/traditional-geometry/nested-general.json
```

El ensayo utiliza clientes de prueba con identificadores arbitrarios y dos salidas Wayland en
Hyprland 0.56.2, animaciones activadas, reserva inferior de 48 px y el marco real del plugin.
Sin `--drag-input` no inyecta entrada. El ensayo de arrastre usa `tests/traditional_drag_input.cpp`,
con puntero y teclado virtuales que exigen PID/UID del peer Wayland, configuración temporal exacta y bandera
privada del runner; rechaza la sesión diaria. No modifica monitores físicos ni plugins diarios. La percepción de fluidez
con arrastre físico sigue requiriendo aceptación del usuario; comprobar las geometrías finales
no acredita por sí solo el resultado visual.

La corrección durante el gesto amplía el plugin C++ y **requiere el próximo inicio de sesión**;
`hyprctl reload` no sustituye un plugin ya cargado. API: `drag_fit({enabled=true,margin=10})`,
configurada por el adaptador de Breeze antes del Lua del usuario, y `geometry.liveFit`. El permiso
por ventana es la etiqueta gestionada `bwm-fit-drag`, concedida sólo a ventanas elegibles; se
retira y recalcula al recargar. El ajuste se deshabilita antes de cada reload hasta que la skin
lo habilite de nuevo. Con el plugin anterior se conserva el ajuste al soltar de §405.

Los plugins se instalan sólo con `make install`, compilados con `-fno-gnu-unique`, sin
unload/load en caliente. El resto de skins conserva sus políticas.

El ensayo `--drag-input build/traditional-geometry/drag-input` verifica una ventana Wayland
real de 2000×1000: se reduce a 1134×643 con el botón todavía pulsado al pasar de una salida de
2560×1440 a otra de 1280×800 con panel de 48 px. El siguiente movimiento (-40,+10) traslada la
ventana exactamente (-40,+10), y soltar no modifica posición/tamaño. También comprueba que
recupera exactamente los 2000×1000 al volver. Prueba barra real y Alt + clic con el bind nativo,
umbrales de arrastre 0 y 8 px, tres viajes dentro del mismo gesto, otro gesto separado,
agarre al restaurar y prioridad del
redimensionado manual. Informe actual: `build/traditional-geometry/nested-restore-alt.json`.
El control negativo deja la ventana enorme con el botón pulsado cuando se deshabilita el hook;
se habilita y se mueve 1 px sin soltar para comprobar la reducción. El fixture rechaza un PID
incorrecto antes de crear su dispositivo. La prueba comprueba comportamiento de entrada y
geometría; aceptación visual física pendiente.
