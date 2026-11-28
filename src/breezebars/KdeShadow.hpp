// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
void initKdeShadows();
void finishKdeShadows();
void insertKdeShadows();
// The client publishes its own org_kde_kwin_shadow for this surface (and it is applied).
class CWLSurfaceResource;
bool hasKdeShadow(CWLSurfaceResource* surface);
