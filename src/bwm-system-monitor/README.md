# Monitor del sistema de Breeze: agrupación BWM

Adaptador de los modelos públicos de **KDE Plasma System Monitor 6.7.5**. El ejecutable,
las páginas, las tablas, las gráficas y los temas siguen siendo los originales de KDE.
`prepare.py` adapta cuatro archivos QML de sus dos sensorfaces originales; no modifica
el sistema, la configuración de las páginas ni los cgroups de ningún proceso.

## Uso

- Overview y Aplicaciones muestran una fila **BWM**, con el consumo de los componentes
  identificados del escritorio. «Mostrar detalles» conserva la vista nativa de sus procesos.
- Procesos → **Mostrar: BWM** muestra exclusivamente sus componentes. Este filtro es una
  lista, para que el árbol de KDE no incorpore automáticamente las aplicaciones hijas
  del compositor. Al salir del filtro se conserva el modo de vista previo del usuario.
- No se permite cerrar todo BWM desde la fila agregada, como hace KDE con su grupo
  de servicios. Las acciones individuales de la página Procesos siguen siendo las de KDE.

## Qué entra

`ownership.cpp` aplica una lista limitada, por UID, rutas canónicas y modo de ejecución:

- Compositor de esta sesión, comprobado por `SO_PEERCRED` de su socket y PID/inicio.
  No se identifica por el nombre «Hyprland»; se excluyen instancias anidadas.
- Su XWayland, sólo con ejecutable esperado y paternidad directa comprobada.
- Quickshell `-c ii` y las interfaces QML concretas de BWM; se excluyen sus clientes
  de IPC/log/list y otras configuraciones de Quickshell.
- Binarios `bwm-plasma-host`, `bwm-decorator`, `bwm-kglobalaccel`, `bwm-screenshot`
  instalados en el prefijo BWM; no se incluyen versiones de prueba de `build/`.
- Los modos persistentes explícitos de `window-guard.py`, `bwm-bookmarks-sync.py`,
  `bwm_polkit.py`, `bwm-menu.py` y `kde-config-bridge.py` del checkout real.
- Shells lanzadoras de un único componente comprobado, hijas directas del compositor.

No se hereda pertenencia a los hijos. Firefox, terminales y otras aplicaciones abiertas
por BWM conservan su identidad. Tampoco se atribuyen servicios compartidos como
NetworkManager, PipeWire, portales, kded, KSystemStats, ni procesos dudosos de terceros.
El propio Monitor del sistema es una aplicación de diagnóstico y queda fuera de BWM.

Cada lectura de pertenencia valida PID/inicio; al terminar un componente se elimina
sin atribuir su PID reutilizado a BWM. El inventario se actualiza sólo mientras existe
el monitor, al ritmo de 2 s de KDE, sin otro servicio permanente ni archivos de procesos.

## Métricas

`Runtime` usa `KSysGuard::ProcessDataModel`, incluidas sus unidades y datos de memoria
(PSS/privada/RSS según lo que KDE pueda leer). No analiza `top`, no estima memoria y no
suma a la vez un proceso y sus hijos. Sólo agrega atributos aditivos declarados: CPU,
memoria, swap, E/S, red e hilos. No inventa promedios ni sumas para columnas desconocidas.
La disponibilidad de contadores de red/GPU sigue dependiendo de los proveedores originales
(el auxiliar nativo de red puede carecer de permisos de captura; aquí no se cambian permisos).

El proxy de Aplicaciones retira los PID propios de sus filas anteriores y recalcula
las métricas compatibles del resto; después añade BWM una sola vez. Búsqueda, orden,
selección, columnas, historial y formato siguen pasando por los proxies originales.

## Instalación y reproducción

```sh
bash ~/.config/hypr/skins/plasma/scripts/install-system-monitor.sh --integration-only
```

Necesita las bibliotecas de desarrollo Qt 6, libksysguard y KService (las del monitor).
Sin la opción también instala el ejecutable original 6.7.5. Se usan generaciones privadas
en `~/.local/share/bwm/system-monitor-integration-builds/` y un enlace actualizado de forma
atómica en `system-monitor-integration`, sin sobrescribir bibliotecas cargadas. Se conservan
fuentes BWM, archivo oficial de KDE y licencias con cada generación. El lanzador limita sus
rutas QML/datos a este proceso y a Breeze. No se toca Quickshell ni un plugin de Hyprland.

Pruebas:

```sh
cmake -S src/bwm-system-monitor -B build/bwm-system-monitor -DBUILD_TESTING=ON
cmake --build build/bwm-system-monitor -j8
ctest --test-dir build/bwm-system-monitor --output-on-failure
python3 src/bwm-system-monitor/check-tables.py
python3 -m unittest discover -s tests -p test_plasma_system_monitor.py
```

El CTest usa procesos propios desechables (incluido trabajo real de CPU), comprueba
clasificación/exclusiones, memoria/CPU, ausencia de doble cómputo, vida de PID y el contrato
Qt del modelo. `check-tables.py`, con Breeze activo y el adaptador instalado, carga las
**dos tablas originales** en una ventana offscreen, con contexto de traducción KDE;
comprueba la fila visible, las columnas, el número de componentes y que el filtro no
contenga procesos ajenos. `--preview` conserva sólo la imagen de la fila BWM en `build/`.
No usa entrada virtual ni cambia el escritorio del usuario.
