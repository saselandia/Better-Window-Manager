// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <memory>
namespace BwmX11 { struct Image; }
void initKdeShadows();
void finishKdeShadows();
void insertKdeShadows();
// The client publishes its own org_kde_kwin_shadow for this surface (and it is applied).
class CWLSurfaceResource;
bool hasKdeShadow(CWLSurfaceResource* surface);
// X11 pixmaps use the same validated atlas/geometry/render path as Wayland tiles.
void setX11KdeShadow(CWLSurfaceResource* surface, std::shared_ptr<BwmX11::Image> image);
