# Recarga de Kvantum en aplicaciones Qt

Plugin genérico de Qt, GPL-2.0-or-later, código propio de BWM. No sustituye el
proveedor KDE ni cambia archivos de los temas. Se añade al entorno de aplicaciones
de Breeze; al salir de la skin se devuelven las rutas y plugins anteriores.

Plasma Integration 6.7.5 evita `QApplication::setStyle` si el nombre del estilo no
cambia. Kvantum carga su tema al construir el estilo: pasar de un tema Kvantum a
otro deja los procesos abiertos con el anterior. Este auxiliar recrea únicamente
el `Kvantum::Style` activo cuando cambia `Kvantum/kvantum.kvconfig`.

El observador existente de `kde-config-bridge.py` distribuye
`/QtStyleSync`, `org.bwm.QtStyleSync.configChanged` por el bus de sesión. El auxiliar
no crea instancias inotify ni sondea archivos. Coalesce los avisos, comprueba la
huella del archivo y conserva estilos personalizados, proxies, `-style` y
`QT_STYLE_OVERRIDE`. Acepta `kvantum` y `kvantum-dark`. No cierra ventanas ni toca
su geometría. El proveedor y Kvantum siguen decidiendo la paleta y el dibujo.

```sh
make -C src/bwm-qt-style-sync install
make -C src/bwm-qt-style-sync check
python3 src/bwm-qt-style-sync/check-dolphin.py \
  --build build/bwm-qt-style-sync --report build/dolphin-theme-live.json
```

Instalación atómica en `$XDG_DATA_HOME/bwm/plugins/generic` (por defecto
`~/.local/share/bwm`). Los procesos que ya existían antes de instalarlo necesitan
abrirse de nuevo una vez para cargarlo. No se inyecta código en procesos abiertos.

`check-live.py` usa Qt Widgets y Kvantum reales con configuración y D-Bus privados:
control sin auxiliar, cambio y vuelta en el mismo proceso, aviso repetido y
respeto de tres formas de estilo explícito. `check-dolphin.py` abre Dolphin sobre
dos carpetas vacías en KWin virtual, captura sólo su ventana y verifica que cambia
y vuelve al aspecto inicial con el mismo PID. Requiere los Kvantum Sweet y
Sweet-Mars instalados, Pillow, KWin, el compilador y las dependencias del cliente
de referencia; no es una prueba automática en equipos sin esos temas.

La recarga cubre la selección de tema Kvantum (también desde Kvantum Manager).
Las ediciones internas de los SVG/configuraciones de un tema sin cambiar el
selector no se vigilan. Las aplicaciones Qt 5 y Flatpak no cargan este plugin Qt 6
local automáticamente.

Referencias: [KDE Plasma Integration 6.7.5, StyleChanged](https://github.com/KDE/plasma-integration/blob/v6.7.5/qt6/src/platformtheme/khintssettings.cpp),
[Kvantum y la integración de plataforma](https://github.com/tsujan/Kvantum/issues/861).
