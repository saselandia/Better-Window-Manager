# Revisión de Breeze III — interacción y regresión

Fecha: 2026-11-28. Base: `6871b97`; cambios de esta revisión todavía sin commit.

## Fallos encontrados y corregidos

### Alt+X seleccionaba el destino al cargar los atajos

`keybinds-manager.py` llamaba a `close_window_target()` al construir el bind. El
dispatcher resultante retenía ese destino; si el cursor no estaba sobre una ventana
durante la carga, acababa usando la ventana activa al pulsar. La selección por cursor
existía, pero no se ejecutaba en el momento correcto.

Ahora el callback consulta el cursor en cada pulsación y ejecuta el dispatcher con
`hl.dispatch`. Para ventanas solapadas respeta el apilado de Hyprland, con prioridad de
fijadas/flotantes, en lugar del historial de foco. Conserva el marco comunicado por
`breezebars`, las exclusiones de ventanas ocultas y el workspace visible. Sin ventana
bajo el cursor mantiene el cierre de la activa. default y Retro conservan su cierre
por foco; no cambia `follow_mouse=2` de Breeze.
El atajo KDE `Alt+F4` conserva expresamente el cierre de la ventana activa; no hereda
la selección por cursor de Alt+X.

### Un desplegable abierto consumía el clic en otro panel

Reproducido con dos paneles originales de Plasma: abrir Kickoff en uno y pulsar el
lanzador del otro. La captura sólo admitía el panel propietario; Hyprland entregaba
el clic a la superficie anterior antes de soltar la captura. El segundo lanzador
necesitaba otro clic. Los cambios entre applets del mismo panel ya funcionaban.

`FocusGrab` admite ahora los demás paneles visibles del mismo host como acompañantes
opcionales. El cambio se aplica a quienes usan esa captura común, incluidos los
desplegables y los auxiliares de edición. Ocultar un panel ajeno no suelta el popup;
apps y escritorios siguen fuera. La primera confirmación sigue siendo exclusivamente
para el popup, conservando su teclado y evitando que libplasma lo cierre al enfocar
el panel. Los tooltips conservan su retirada independiente.

Se siguen cargando los paquetes, las interfaces y los temas originales de KDE.
No se modifica su QML instalado ni se introduce otra implementación del lanzador.
El modo edición conserva los manejadores de Plasma: sus clics sirven para configurar
el widget, no para lanzarlo a través del manejador.

## Verificación

- Prueba nueva `test-plasma-interactions`, mediante `check-focus-safety.py`: Alt+X
  generado desde el JSON real y pulsado por Wayland en teclado español, cursor
  trasladado tras registrar el bind, apilado cambiado sin enfocar y comportamiento
  de default/Retro, más Alt+F4 sobre la activa aunque el cursor esté en otra ventana.
  Clics sobre Kickoff, reloj digital y analógico originales con/sin
  tooltip; alternancia entre paneles; mapeo y teclado del popup, Escape y clic fuera.
  **8/8 PASS** (36,14 s), **53 aperturas/cambios con un clic**. Kickoff expuesto y
  activo en 142 ms en frío y 57–63 ms en las reaperturas medidas del ensayo.
- `test-focus-safety`: **13/13 PASS**, incluida la retirada de un panel acompañante.
- Edición nativa y escritura en otro cliente (`--edit-mode`): **6/6 PASS**.
- Python Breeze/Plasma/decorador/atajos/Preferencias: **154 tests, 0 fallos, 16 omitidos**.
- CTest del host, recompilado con `BUILD_TESTING=ON`: **17/17 PASS**, 94,66 s.
- CTest de atajos KDE: **2/2 PASS**; Preferencias/KCM: **3/3 PASS**.
- Tras separar Alt+F4: **27 tests Python de atajos/T6/T8/Retro, 0 fallos**, más la
  pulsación real cubierta en los 8 casos anteriores y precedencia del comando personalizado.
- `bwm check --skin plasma`: todos los requisitos satisfechos.

Los ensayos gráficos usan un Hyprland desechable, dispositivos virtuales autorizados
por UID/PID/configuración del peer y raíces XDG temporales. Los informes registran
retirada del compositor y salida virtual, pantallas físicas intactas y ausencia de
carga de plugins en la sesión diaria. No se certifica aquí una escala o monitor
adicional por haber ensayado dos paneles en una salida anidada.

## Aplicado en la sesión

Binario de producción (`BUILD_TESTING=OFF`) instalado atómicamente por
`plasma-host.py install`, SHA-256 `45603acdb1adb0c7220cd7f9bdc98f8f856cf9cc950da87af7f7b679036692be`.
Reinicio por su supervisor: host **151772**, `ready=true`, hash del ejecutable en
marcha idéntico al instalado. Atajos regenerados con `keybinds-manager.py reload`.
Hyprland sin errores de configuración; dos paneles, dos escritorios y dos sensores
activos. Notificaciones pertenecen al host y atajos KDE a `bwm-kglobalaccel` (3544).

El relevo de notificaciones reinició automáticamente Quickshell desde el supervisor:
una sola instancia final, **151861**. Ningún plugin del compositor fue recargado.
Comparación antes/después: **0 ventanas perdidas, 0 cambios de geometría/workspace**
en las 8 ventanas previas; pantallas, reservas y fondos físicos idénticos.

## Alcance del cierre

Esta revisión cubre los dos fallos reproducidos y la regresión técnica de Breeze III.
La aceptación física que ya figuraba en `BREEZE_T9_RESULTS.md` sigue distinguiéndose
de estas pruebas: disposición/atajos/widgets escogidos por el usuario y uso real
entre sus dos monitores. Tampoco amplía la muestra medida de la tienda ni integra
PowerDevil, efectos/scripts de KWin o restauración de sesión.
