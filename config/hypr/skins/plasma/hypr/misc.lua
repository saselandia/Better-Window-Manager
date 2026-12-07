-- -----------------------------------------------------
-- Opciones de Hyprland propias de Breeze (Kde plasma). Las carga modules/appearance.lua sólo en esta
-- skin; al cambiar de skin, modules/binds.lua vuelve a poner las comunes.
-- -----------------------------------------------------

-- Clic para enfocar al estilo de KDE Plasma («Pulsar para enfocar» / ClickToFocus): el foco de
-- puntero sigue al cursor al pasar por encima (permite usar rueda o resaltado en ventanas sin
-- foco), mientras que el foco de teclado y activación sólo cambian al pulsar.
-- «La aplicación no responde» más cerca de KWin 6.7.5: KWin sólo hace ping a una ventana al
-- activarla o cerrarla (killPingTimeout 5 s) y nunca avisa de un cliente ocupado que nadie toca.
-- Hyprland hace ping cada 1,5 s (ANRManager) y avisaba tras 5 sin respuesta (~7,5 s): una
-- instalación de «Obtener nuevos» con muchas dependencias lo disparaba sin estar colgada.
-- 20 pings ≈ 30 s; una app colgada de verdad sigue mostrando el aviso para cerrarla.
-- Redimensionar como KWin 6.7.5: por las secciones de la decoración de KDE (bordes del marco; el
-- plugin breezebars pone su cursor y sube/activa la ventana al pulsar) y, en ventanas con marco
-- propio, por las asas del cliente (su región de entrada). Hyprland añadía una franja de 15 px
-- (extend_border_grab_area) alrededor de cada ventana flotante: invadía la barra de título, la
-- sombra y la ventana de debajo (un clic en su borde redimensionaba la de encima sin subir la
-- pulsada) y mostraba el cursor de redimensionar donde no hay borde. modules/appearance.lua lo
-- vuelve a activar en las demás skins.
hl.config({
    general = {
        resize_on_border = false,
    },
    input = {
        follow_mouse = 2,
    },
    misc = {
        anr_missed_pings = 20,
    },
})

