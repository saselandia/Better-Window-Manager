"""Tests for unified Breeze-style Alt+Tab switcher, multi-workspace tiling support, and click submap."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "config/quickshell/ii"
KEYBINDS_SCRIPT = ROOT / "config/hypr/scripts/keybinds-manager.py"
ALTTAB_QML = SHELL / "modules/ii/altTab/AltTab.qml"
THEMED_GRID_QML = SHELL / "modules/ii/altTab/ThemedThumbnailGrid.qml"
PLASMA_GRID_QML = SHELL / "modules/plasma/switcher/ThumbnailGrid.qml"

spec = importlib.util.spec_from_file_location("keybinds_manager", KEYBINDS_SCRIPT)
keybinds_manager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(keybinds_manager)


class AltTabSubmapTest(unittest.TestCase):
    def test_generated_lua_defines_bwm_alttab_submap_without_mouse_binds(self):
        lua = keybinds_manager.generate_lua([])
        self.assertIn('hl.define_submap("bwm-alttab", function()', lua)
        submap_start = lua.index('hl.define_submap("bwm-alttab", function()')
        submap_end = lua.index("\nend)", submap_start) + 5
        submap_block = lua[submap_start:submap_end]

        self.assertIn('hl.dsp.submap("reset")', submap_block)
        self.assertIn('hl.bind("ALT + TAB"', submap_block)
        self.assertIn('hl.bind("ALT + SHIFT + TAB"', submap_block)
        self.assertIn('hl.bind("ALT + Escape"', submap_block)
        self.assertIn('hl.bind("Alt_L"', submap_block)
        self.assertIn('hl.bind("Alt_R"', submap_block)
        # Mouse bindings must NOT exist inside bwm-alttab so clicks and wheel reach Quickshell
        self.assertNotIn("mouse:272", submap_block)
        self.assertNotIn("mouse:273", submap_block)
        self.assertNotIn("mouse_down", submap_block)
        self.assertNotIn("mouse_up", submap_block)

    def test_alttab_controller_wires_submap_and_both_views(self):
        text = ALTTAB_QML.read_text(encoding="utf-8")
        self.assertIn('hl.dsp.submap("bwm-alttab")', text)
        self.assertIn('hl.dsp.submap("reset")', text)
        self.assertIn('Qt.resolvedUrl("ThemedThumbnailGrid.qml")', text)
        self.assertIn('Qt.resolvedUrl("../../plasma/switcher/Switcher.qml")', text)
        # Only Breeze restricts to active workspaces; tiling skins include all workspaces
        self.assertIn("if (Appearance.isPlasma && !minimizedClient && !activeWorkspaceIds.includes(c.workspace.id)) continue;", text)

    def test_plasma_and_themed_grids_support_click_selection(self):
        for qml in (PLASMA_GRID_QML, THEMED_GRID_QML):
            text = qml.read_text(encoding="utf-8")
            self.assertIn("Qt.PointingHandCursor", text)
            self.assertIn("selectWindow(index)", text)
            self.assertIn("closeWindow(modelData.address)", text)


@unittest.skipUnless(os.environ.get("BWM_RUN_QML_TESTS") == "1", "optional isolated QML checks")
class ThemedThumbnailGridQmlTest(unittest.TestCase):
    def run_qml(self, text: str):
        for forbidden in ("Hyprland.dispatch(", "Quickshell.execDetached("):
            self.assertNotIn(forbidden, text)
        with tempfile.NamedTemporaryFile(dir=SHELL, prefix="zz_alttab_", suffix=".qml", mode="w", delete=False) as f:
            f.write(text)
            probe = Path(f.name)
        self.addCleanup(probe.unlink, missing_ok=True)
        result = subprocess.run(["qs", "-p", str(probe)], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_themed_grid_loads_and_selects_multi_workspace_windows(self):
        self.run_qml(
            """
            import QtQuick
            import Quickshell
            import qs.modules.ii.altTab

            Scope {
                id: root
                QtObject {
                    id: mockController
                    property bool isOpen: false
                    property int selectedIndex: 1
                    property var focusedScreen: Quickshell.screens[0]
                    property var windowList: [
                        { address: "0x1", pid: 101, title: "Editor", class: "code", workspace: { id: 1, name: "1" }, toplevel: null },
                        { address: "0x2", pid: 102, title: "Browser", class: "firefox", workspace: { id: 2, name: "2" }, toplevel: null },
                        { address: "0x3", pid: 103, title: "Terminal", class: "kitty", workspace: { id: 3, name: "3" }, toplevel: null },
                        { address: "0x4", pid: 104, title: "Minimized App", class: "spotify", workspace: { id: -99, name: "special:minimized" }, toplevel: null }
                    ]
                    property int clickedIndex: -1
                    property string closedAddr: ""
                    function selectWindow(idx) { clickedIndex = idx; }
                    function closeWindow(addr) { closedAddr = addr; }
                    function selectAndClose() {}
                    function cancel() {}
                }

                ThemedThumbnailGrid {
                    id: grid
                    controller: mockController
                }

                Timer {
                    interval: 200
                    running: true
                    onTriggered: {
                        mockController.selectWindow(2);
                        mockController.closeWindow("0x3");
                        if (mockController.clickedIndex !== 2 || mockController.closedAddr !== "0x3") {
                            console.error("Unexpected controller state");
                            Qt.exit(1);
                        }
                        Qt.quit();
                    }
                }
            }
            """
        )


if __name__ == "__main__":
    unittest.main()
