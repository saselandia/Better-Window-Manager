hxxxxxxANTES DE LA 1.0:

--hacer un selector de wallpaper, tema y skin en breeze


--agregar el las kde plasma settings y hacer que coincidan con las settings que tenemos y las respeten, para la skin breeze

--task manager de breeze

HECHO (Breeze III T3, 2026-11-26): añadir en kde plasma el selector de wallpaper bien integrado con el de kde plasma settings para  que se pueda cambiar desde los dos sitios — docs/BREEZE_T3_RESULTS.md

--ºhacer que firefox en breeze no tenga tema como tal y que le puedas aplicar tu el que quieras de la tienda de firefox, pero que luego al volver a otra skin vuelva el tema de BWM, que no se cierre al hacer todo esto

--arreglar la parte de cursor en settings de breeze

--MEJORAR ALT TAB EN TODOS

--mejorar rapidez de animaciones, por ejemplo el lanzador de breeze abre muy lento al darle a super, tambien hacer que vayan a mas hz si se puede las animaciones, hacer que en general todo se sienta mas rapido e inmediato, sin hacer que consuma mucho mas

--arreglar tema spoti y discord

--cambiar de nautilus a dolphin, dejar nautilus en omarchy y añadirle los plugins que ellos le añaden, hacer que funcione uno en cada skin y que compartan bookmarks y demas, que alt + e abra el que sea de cada skin, añadir la opcion de solo usar uno de los dos o usar los dos para depende de cada skin. Lo integraría como una pieza común a todas las skins, con este comportamiento:
- Al iniciar sesión, reúne los favoritos existentes de ambos gestores sin borrar ninguno.
- Después, sincroniza altas, cambios de nombre y eliminaciones en ambos sentidos.
- Guarda un pequeño estado anterior para distinguir una eliminación de un marcador nuevo y evitar que reaparezcan los borrados.
- Vigila las carpetas que contienen los archivos, porque las aplicaciones pueden sustituirlos al guardar; agrupa los avisos próximos para no trabajar varias veces por una sola edición.
- Conserva las entradas especiales de KDE y los datos que no tengan equivalente en GTK. Si detecta cambios simultáneos que no pueda conciliar con seguridad, conserva la información y vuelve a intentar la sincronización.

--- hacer que bwmenu salga como app para buscarla en el lanzador
--cambiar el nombre a breeze a otra cosa (Plasm)

--pruebas de rendimiento y optimizacion, limpiar codigo y mds inutiles


--hacer mas comodo el cambiar de skin, que no cierre firefox, que las ventanas esten donde deberian estar

--adaptar bien todo de BWM para facilitar a la gente crear sus propias skins, con una buena wiki y todo bien explicado, hacer que sea muy sencillo

--traducciones a todos los idiomas (y selector de idioma + opciones compartidas de BWM en install.sh y BWMenu GUI/TUI)

CHECK  DETAILS BEFORE 1.0:

videos de instalacion en youtube y algunas features y un video a modo de gif en el readme cambiando de skins a camara un poquito rapida

hablar con la ia sobre el proyecto, quiero saber los puntos clave sobre como publicitarlo, que me diga exactamente que hace BWM y que comprate entre skins, que me de la identidad del proyecto

mejorar el github/lab

limpiar el codigo y preguntarle a la ia que es necesario antes de la 1.0

analisis de seguridad del proyecto


hasta ahora, hemos estado poniendo ladrillo a ladrillo desde la fundacion todo BWM, pero ha sido improbisado, quiero tener una manera grafica de ver desglosado cada funcion y cada diferencia entre skins bien explicado y facil de leer PERO QUE ESTE TODO DE BWM es decir que sea el plano de la casa si este proyecto fuera una, algo para que alguien como yo pueda estar informado de todo y  tomar decisiones en modificaciones, para esto estudia todo el proyecto a fondo, creo que obsidian puede ser una buena opcion para esto

instalador y desinstalador funcional en todas las distros, que maneje si puede los paquetes que use BWM para que no se actualicen con el sistema, que este en GUI y en TUI para que se pueda instalar desde otro window manager o desde un pc limpio, que tenga poquitas dependencias el menu de BWM solo, por si lo hacemos paquetes, tambien agregar todo esto al BWMenu, ya que sera el mismo menu exacto, hacer que se puede actualizar desde ahi y demas

hacer que se pueda cambiar a bwm desde los distintos logins como de kde y demas, por si alguien lo instala desde otros wms tengan opcion de volver a desde donde lo habian instalado y vicebersa

crear un paquete para poder subirlo a packages managers de distros

un updater adaptado a todas las distros

pruebas en todas las distros




AFTER 1.0:


skin win11, xfce4, gnome y win7

integrar alguna shell mas de qt facilita de poner para una skin mas


Haz que claude no se cierre sesion cada vez que lo abro, de hecho en retro el widget de la barra de tareas de agentes requiere que inicie sesion en claude cada vez que reinicio, ya que estas añadele tambien el uso que tengo de antigravity alli y resets de todas las aplicaciones de ia que hay ahora mismo
