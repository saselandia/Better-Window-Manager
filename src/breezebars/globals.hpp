#pragma once

#include <hyprland/src/plugins/PluginAPI.hpp>
#include <hyprland/src/render/Texture.hpp>
#include <hyprland/src/config/values/types/BoolValue.hpp>
#include <hyprland/src/config/values/types/IntValue.hpp>
#include <hyprland/src/config/values/types/StringValue.hpp>
#include <hyprland/src/config/values/types/ColorValue.hpp>

#include <hyprland/src/helpers/signal/Signal.hpp>

#include <unordered_map>

inline HANDLE PHANDLE = nullptr;

struct SHyprButton {
    std::string          cmd     = "";
    bool                 userfg  = false;
    CHyprColor           fgcol   = CHyprColor(0, 0, 0, 0);
    CHyprColor           bgcol   = CHyprColor(0, 0, 0, 0);
    float                size    = 10;
    std::string          icon    = "";
    SP<Render::ITexture> iconTex;

    // icon = "breeze:close|maximize|minimize": se dibuja como la decoración Breeze
    // de KDE (icono vectorial, círculo solo al pasar el ratón) en vez de con texto.
    std::string                                           breezeKind;
    std::unordered_map<std::string, SP<Render::ITexture>> breezeTex;
};

class CHyprBar;

struct SGlobalState {
    std::vector<SHyprButton>  buttons;
    std::vector<WP<CHyprBar>> bars;
    // Bottom corner radius of the current decoration theme (declared, or drawn when it declares
    // none), learnt from any window's Geometry; -1 until known. Used for X11 windows that draw
    // their own frame and get no remote decoration.
    double                    themeCornerRadius = -1;
    uint32_t                  nobarRuleIdx      = 0;
    uint32_t                  barColorRuleIdx   = 0;
    uint32_t                  titleColorRuleIdx = 0;

    CHyprSignalListener       pOpenListener;
    CHyprSignalListener       pUpdateRulesListener;
    CHyprSignalListener       pMouseButtonListener;
    CHyprSignalListener       pMouseMoveListener;
    CHyprSignalListener       pRenderListener;
    CHyprSignalListener       pPreReloadListener;
    CHyprSignalListener       pReloadedListener;
    CHyprSignalListener       pActiveListener;
    CHyprSignalListener       pKeyboardFocusListener;
    CHyprSignalListener       pTitleListener;
    SP<SHyprCtlCommand>       csdCommand;
    SP<SHyprCtlCommand>       breezeCsdCommand;
    SP<SHyprCtlCommand>       interactiveCommand;

    struct {
        SP<Config::Values::CColorValue>  barColor, textColor, inactiveButtonColor, inactiveBarColor, inactiveTextColor;
        SP<Config::Values::CIntValue>    barHeight;
        SP<Config::Values::CIntValue>    barTextSize;
        SP<Config::Values::CIntValue>    barPadding;
        SP<Config::Values::CIntValue>    barButtonPadding;
        SP<Config::Values::CIntValue>    resizeBand; // universal resize band around the visible frame (§457)
        SP<Config::Values::CBoolValue>   barBlur, barTitleEnabled, barPartOfWindow, barPrecedenceOverBorder, enabled, iconOnHover;
        SP<Config::Values::CStringValue> barTextFont, barTextAlign, barButtonsAlignment, onDoubleClick, onWheel;
    } config;
};

#define g_pGlobalState g_pHyprbarsState
inline UP<SGlobalState> g_pHyprbarsState;
