# Colores nativos de KDE para GTK

Exportador sin interfaz ni escritura de ajustes: imprime el CSS que calcula
`ConfigValueProvider::colors()` de **kde-gtk-config v6.8.0**, commit
`3310c5ba5aa943dcae6069f7ce89ae24353bb178`, a partir del kdeglobals efectivo.
Fuente: <https://github.com/KDE/kde-gtk-config/blob/v6.8.0/kded/configvalueprovider.cpp>.

Se conserva el cálculo original, incluidas las paletas inactiva/deshabilitada,
mezclas, contraste y roles Header. Cambios BWM: función independiente, configuración
`kdeglobals` explícita y salida CSS a stdout. No inicializa GTK, abre ventanas,
cambia el tema o arranca otro kded. Copyright/licencias originales en main.cpp y
LICENSES. `make install` instala mediante rename atómico y conserva los avisos.

`skins/plasma/scripts/gtk-theme.py` usa esa salida con Breeze GTK original. El
envoltorio GTK que alterna BWM sólo permite recargar colores: no modifica sombras,
radios, márgenes ni otros recursos del tema. Temas GTK elegidos explícitamente se
conservan. default (end-4) y Retro mantienen su integración anterior.
