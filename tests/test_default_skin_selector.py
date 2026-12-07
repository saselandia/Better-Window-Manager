#!/usr/bin/env python3
"""Tests for the default (end-4) Material 3 skin selector (Alt+T)."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LIST_SCRIPT = REPO / "config/hypr/scripts/bwm-skin-list.py"
THEME_PICKER = REPO / "config/hypr/scripts/theme-picker.sh"
QML_DIR = REPO / "config/quickshell/ii/modules/ii/skinSelector"


class DefaultSkinSelectorTest(unittest.TestCase):
    def test_skin_list_script_returns_valid_json(self) -> None:
        r = subprocess.run(
            [sys.executable, str(LIST_SCRIPT), "list"],
            capture_output=True, text=True, check=True,
        )
        data = json.loads(r.stdout)
        self.assertIn("active", data)
        items = data.get("items") or []
        ids = {item["id"] for item in items}
        self.assertTrue({"default", "retro", "plasma"}.issubset(ids))
        active_items = [item for item in items if item.get("active")]
        self.assertEqual(len(active_items), 1)
        self.assertEqual(active_items[0]["id"], data["active"])
        for item in items:
            self.assertTrue(item.get("name"))
            if item["id"] in ("default", "plasma"):
                self.assertTrue(Path(item["preview"]).is_file(), f"missing preview for {item['id']}")

    def test_qml_module_and_wiring(self) -> None:
        for fname in ("SkinSelector.qml", "SkinSelectorContent.qml", "SkinSelectorItem.qml"):
            self.assertTrue((QML_DIR / fname).is_file(), f"missing {fname}")

        selector = (QML_DIR / "SkinSelector.qml").read_text(encoding="utf-8")
        self.assertIn('target: "skinSelector"', selector)
        self.assertIn('WlrLayershell.namespace: "quickshell:skinSelector"', selector)
        self.assertIn("GlobalStates.skinSelectorOpen", selector)

        content = (QML_DIR / "SkinSelectorContent.qml").read_text(encoding="utf-8")
        self.assertIn("bwm-skin-list.py", content)
        self.assertIn("bwm-theme-manager.py", content)
        self.assertIn("ToolbarPairedFab", content)

        gs = (REPO / "config/quickshell/ii/GlobalStates.qml").read_text(encoding="utf-8")
        self.assertIn("property bool skinSelectorOpen: false", gs)

        fam = (REPO / "config/quickshell/ii/panelFamilies/IllogicalImpulseFamily.qml").read_text(encoding="utf-8")
        self.assertIn("import qs.modules.ii.skinSelector", fam)
        self.assertIn("component: SkinSelector {}", fam)

        rules = (REPO / "config/hypr/modules/rules.lua").read_text(encoding="utf-8")
        self.assertIn("bwm-ii-skin-selector", rules)
        self.assertIn("quickshell:skinSelector", rules)

        picker = THEME_PICKER.read_text(encoding="utf-8")
        self.assertIn("ipc call skinSelector toggle", picker)
        self.assertIn("ipc call plasmaThemePicker toggle", picker)
        self.assertIn("skin-switcher.sh", picker)

        skin_json = json.loads((REPO / "config/hypr/skins/default/skin.json").read_text(encoding="utf-8"))
        self.assertIn("config/quickshell/ii/modules/ii/skinSelector", skin_json["parts"]["quickshell"])
        self.assertIn("config/hypr/scripts/bwm-skin-list.py", skin_json["parts"]["scripts"])


if __name__ == "__main__":
    unittest.main()
