// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <hyprland/src/desktop/DesktopTypes.hpp>
#include <hyprland/src/helpers/math/Math.hpp>
#include <optional>
void initClientFrames();
void finishClientFrames();
void addClientFrame(PHLWINDOW window);
void refreshClientFrame(PHLWINDOW window);
// The client's real surface outside its xdg window geometry; never an invented shadow.
std::optional<CBox> clientFrameBox(PHLWINDOW window);
