// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <hyprland/src/desktop/DesktopTypes.hpp>
#include <hyprland/src/helpers/math/Math.hpp>
#include <optional>
void initClientFrames();
void finishClientFrames();
void addClientFrame(PHLWINDOW window);
void refreshClientFrame(PHLWINDOW window);
// The client's real visual shadow/frame surface outside its xdg window geometry;
// empty when the inset is only an interactive resize border without visual shadow.
std::optional<CBox> clientFrameBox(PHLWINDOW window);
// True when a Wayland CSD window draws its own outer visual shadow/shaped frame
// beyond xdg_geometry (as opposed to a resize-only inset around square content).
bool clientHasVisualShadow(PHLWINDOW window);
