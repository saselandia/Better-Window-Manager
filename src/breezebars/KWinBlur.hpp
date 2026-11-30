// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <hyprland/src/render/pass/SurfacePassElement.hpp>
void initKWinBlur();
void finishKWinBlur();
// KWin draws the blur before the requesting window's own shadow and SVG.
bool renderKWinBlurBeforeShadow(const CSurfacePassElement::SRenderData &data,const CBox &logicalBox);
