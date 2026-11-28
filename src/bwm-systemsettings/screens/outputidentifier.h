// SPDX-License-Identifier: GPL-2.0-or-later
// BWM: sustituto del efecto OutputLocator de KWin («Identificar pantallas»).
#pragma once
#include <kscreen/config.h>
namespace BwmScreens
{
void identifyOutputs(const KScreen::ConfigPtr &config);
}
