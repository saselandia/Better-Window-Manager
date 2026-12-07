# Temas de Firefox por skin

Breeze (Kde plasma) declara `firefox.theme = "native"` en su `skin.json`.
Firefox conserva sus barras originales y permite instalar cualquier tema de
[Mozilla Add-ons](https://addons.mozilla.org/firefox/themes/). Al salir de Breeze
vuelve el aspecto de BWM; al regresar se reactiva el paquete del tema elegido,
incluidas sus imágenes. No se cierran pestañas ni ventanas durante estos cambios.

## Instalación única

El cambio de CSS en vivo requiere el cargador AutoConfig de Firefox. La instalación
es explícita: el instalador normal de BWM no ejecuta sudo ni modifica Firefox.
Para Firefox de Gentoo instalado en `/opt/firefox`:

```sh
sudo /mnt/HDD1TB/Projects/hyprland-de/config/hypr/scripts/install-firefox-integration.sh /opt/firefox
python3 ~/.config/hypr/scripts/bwm_firefox.py sync
python3 ~/.config/hypr/scripts/bwm_firefox.py prepare-profiles
```

Después hay que cerrar y abrir Firefox **una vez**. La reapertura no se ejecuta desde
los hooks de skin. El instalador rechaza otra configuración AutoConfig existente y
archivos BWM con contenido distinto. Una actualización de Firefox puede retirar los
dos archivos: comprobarlos/reinstalarlos antes de migrar otro perfil.

`prepare-profiles` guarda `chrome/userChrome.css.bwm-before-live` y retira únicamente
el CSS antiguo identificado como el de BWM. Un `userChrome.css` personal se conserva.
El instalador normal mantiene el CSS antiguo cuando no está instalado el cargador.

## Funcionamiento y límites

* `bwm_firefox.py` publica `~/.local/state/bwm/firefox/theme.json`. Los hooks de paleta
  vuelven a consultar la skin activa antes de invocar Pywalfox; Breeze no recibe
  actualizaciones atrasadas ni el CSS de las plantillas.
* `bwm-firefox.cfg` carga `bwm-firefox-runtime.js` desde los scripts locales de BWM.
  AutoConfig usa `general.config.sandbox_enabled=false` para poder cambiar estilos y
  activar/desactivar el complemento firmado ya instalado. No cambia la exigencia de
  firmas, abre depuradores ni escucha puertos. Esta integración ejecuta código de BWM
  dentro del proceso principal de Firefox, con los permisos del usuario.
* Una comprobación por segundo de un único archivo compartido por todas las ventanas;
  sólo se lee su contenido al cambiar su fecha/tamaño. No hay un proceso auxiliar ni
  vigilancia por ventana. No se consultan URL, historial, pestañas ni títulos.
* Se registra el CSS como `USER_SHEET` con `nsIStyleSheetService`, limitado al documento
  `chrome://browser/content/browser.xhtml` para no cambiar páginas web. Al entrar en Breeze
  se retira, se desactiva Pywalfox y se reactiva el tema original por `AddonManager`.
  `theme.reset()` no basta: [Mozilla documenta que vuelve al tema predeterminado](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/API/theme/reset).
  La elección de Breeze se guarda como `bwm.firefox.nativeTheme` en cada perfil.
* Pywalfox sólo se reactiva si BWM lo había desactivado; no se activa un complemento
  que el usuario ya tenía deshabilitado. Los temas eliminados caen al tema predeterminado.
* Recibo por perfil: `bwm-firefox.json`, con generación, PID y modo aplicado. Un archivo
  instalado no acredita que el Firefox abierto lo haya cargado: comprobar ese recibo y PID.
* Las rutas de estado siguen las convenciones actuales de BWM (`~/.config` y
  `~/.local/state`); no es un servicio para otros navegadores o Firefox Flatpak.

## Verificación

`python3 -m unittest discover -s tests -p test_firefox_theme.py -v` verifica la política,
los hooks atrasados y la migración conservadora. El ensayo real de AutoConfig usa una
copia aislada de Firefox y un perfil desechable: complemento Pywalfox firmado,
Breeze → BWM → Breeze, CSS registrado/retirado y selección de un tema nativo.
La prueba no representa una inspección visual de un tema de la tienda concreto.

Para retirar la integración, elimina sólo los dos archivos instalados
`/opt/firefox/bwm-firefox.cfg` y `/opt/firefox/defaults/pref/bwm-autoconfig.js`, restaura
el respaldo del CSS de los perfiles migrados y reactiva Pywalfox si quedó deshabilitado.
Cierra y abre Firefox para retirar el cargador del proceso existente.
