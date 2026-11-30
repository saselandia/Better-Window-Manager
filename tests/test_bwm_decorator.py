"""Fase 6a de docs/BREEZE_PLAN.md: bwm-decorator, el auxiliar que dibuja las decoraciones de KDE.

Arranca el auxiliar compilado con una configuración aislada (XDG_CONFIG_HOME/XDG_DATA_HOME
temporales, socket en un directorio temporal de XDG_RUNTIME_DIR) y le habla con
tests/bwm_decorator_client.py: Breeze oscuro y claro, cambio de esquema en vivo, disposición de
botones, hover, clic → petición, escala 1,5, varias ventanas, sombra y un tema Aurorae de terceros.
No necesita Hyprland ni toca la configuración del usuario.

Con BWM_TEST_PNG_DIR=<carpeta> guarda las imágenes de las decoraciones. El tema Aurorae se busca en
BWM_TEST_AURORAE_DIR (carpeta de datos con aurorae/themes/<tema>) y en las carpetas de datos.
"""
import math
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "bwm-decorator"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bwm_decorator_client as dc  # noqa: E402

KWINRC = "[org.kde.kdecoration2]\nlibrary={library}\ntheme={theme}\nButtonsOnLeft={left}\nButtonsOnRight={right}\n"


def scheme(name: str) -> str:
    for base in ("/usr/share/color-schemes",):
        path = Path(base) / f"{name}.colors"
        if path.is_file():
            return path.read_text()
    raise unittest.SkipTest(f"falta el esquema {name}")


def find_aurorae():
    roots = [os.environ.get("BWM_TEST_AURORAE_DIR", "")] + (os.environ.get("XDG_DATA_DIRS") or "/usr/share").split(":")
    roots.append(str(Path.home() / ".local/share"))
    for root in filter(None, roots):
        themes = Path(root) / "aurorae" / "themes"
        if themes.is_dir():
            for theme in sorted(themes.iterdir()):
                if (theme / "decoration.svg").exists() or (theme / "decoration.svgz").exists():
                    return root, theme.name
    return None


class Helper:
    def __init__(self, test, kdeglobals: str, library="org.kde.breeze", theme="", left="MS", right="HIAX", data=None):
        self.tmp = Path(tempfile.mkdtemp(prefix="bwm-deco-"))
        self.config = self.tmp / "config"
        self.config.mkdir()
        (self.config / "kdeglobals").write_text(kdeglobals)
        (self.config / "kwinrc").write_text(KWINRC.format(library=library, theme=theme, left=left, right=right))
        runtime = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
        self.sockdir = Path(tempfile.mkdtemp(prefix="bwmd-", dir=runtime))
        self.socket = self.sockdir / "s"
        env = dict(os.environ, XDG_CONFIG_HOME=str(self.config), QT_QPA_PLATFORM="offscreen")
        if data:
            env["XDG_DATA_HOME"] = data
        self.log = open(self.tmp / "log", "w")
        self.proc = subprocess.Popen([str(test.binary), "--socket", str(self.socket)], env=env,
                                     stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(100):
            if self.socket.exists():
                break
            time.sleep(0.05)
        self.client = dc.Client(str(self.socket))

    def close(self):
        self.client.close()
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()
        shutil.rmtree(self.tmp, ignore_errors=True)
        shutil.rmtree(self.sockdir, ignore_errors=True)


class BwmDecoratorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Path("/usr/include/KDecoration3").is_dir():
            raise unittest.SkipTest("falta KDecoration3 (kde-plasma/kdecoration)")
        out = subprocess.run(["make", "-C", str(SOURCE), "-j8"], capture_output=True, text=True)
        if out.returncode != 0:
            raise AssertionError("no compila bwm-decorator:\n" + out.stderr[-3000:])
        cls.binary = SOURCE / "bwm-decorator"
        cls.png_dir = os.environ.get("BWM_TEST_PNG_DIR")

    def helper(self, **kw):
        h = Helper(self, **kw)
        self.addCleanup(h.close)
        return h

    def save(self, image, name):
        if self.png_dir:
            Path(self.png_dir).mkdir(parents=True, exist_ok=True)
            image.save(Path(self.png_dir) / f"{name}.png")

    def title_pixel(self, window, frame=None):
        frame = frame or window.frames[-1]
        image = dc.frame_image(frame)
        tx, ty, tw, th = window.geometry["titleBar"]
        # Un punto de la barra lejos del título y de los botones
        return image, image.getpixel((int((tx + tw * 0.3) * frame.scale), int((ty + th / 2) * frame.scale)))

    def find_button(self, h, wid, from_right=True):
        """Clic a lo largo de la barra hasta que la decoración pida algo: el primer botón."""
        w = h.client.windows[wid]
        tx, ty, tw, th = w.geometry["titleBar"]
        xs = range(int(tx + tw) - 2, int(tx), -3) if from_right else range(int(tx) + 2, int(tx + tw), 3)
        for x in xs:
            h.client.click(wid, x, ty + th / 2)
            h.client.settle(0.06)
            # Al pasar por encima, la decoración pide su tooltip: eso no es pulsar un botón
            pressed = [r for r in w.requests if r["kind"] not in ("showToolTip", "hideToolTip")]
            if pressed:
                return x, pressed[0]
        return None, None

    def test_breeze_dark_and_light(self):
        lum = {}
        for name in ("BreezeDark", "BreezeLight"):
            h = self.helper(kdeglobals=scheme(name))
            self.assertEqual(h.client.ack[1], "org.kde.breeze")
            w = h.client.create(1, caption="kitty — ~/Projects", app_class="kitty")
            self.assertIsNotNone(h.client.wait_frame(1))
            h.client.settle()
            self.assertGreater(w.geometry["borders"][1], 20, w.geometry)
            image, pixel = self.title_pixel(w)
            self.save(image.crop((0, 0, image.width, 60)), name)
            lum[name] = dc.luminance(pixel)
            self.assertEqual(h.client.errors, [])
        self.assertLess(lum["BreezeDark"], 0.3)
        self.assertGreater(lum["BreezeLight"], 0.6)

    def test_live_scheme_change(self):
        h = self.helper(kdeglobals=scheme("BreezeDark"))
        w = h.client.create(1)
        h.client.wait_frame(1)
        h.client.settle()
        before = w.frames[-1].serial
        tmp = h.config / "kdeglobals.new"
        tmp.write_text(scheme("BreezeLight"))
        os.replace(tmp, h.config / "kdeglobals")  # reemplazo atómico, como KConfig
        frame = h.client.wait_frame(1, after=before, timeout=6)
        h.client.settle(0.5)
        self.assertIsNotNone(frame, "no repinta al cambiar el esquema")
        _, pixel = self.title_pixel(w)
        self.assertGreater(dc.luminance(pixel), 0.6)

    def test_default_buttons_click_and_hover(self):
        h = self.helper(kdeglobals=scheme("BreezeDark"))
        w = h.client.create(1)
        h.client.wait_frame(1)
        h.client.settle()
        before = dc.frame_image(w.frames[-1])
        x, request = self.find_button(h, 1, from_right=True)
        self.assertEqual(request and request["kind"], "close", w.requests)
        # El botón de cerrar bajo el puntero se dibuja distinto (hover de Breeze)
        h.client.pointer(1, dc.MOTION, x, w.geometry["titleBar"][1] + w.geometry["titleBar"][3] / 2)
        h.client.settle(0.4)
        after = dc.frame_image(w.frames[-1])
        self.save(after.crop((0, 0, after.width, 60)), "BreezeDark-hover")
        box = (int(x) - 8, 4, int(x) + 8, 24)
        self.assertNotEqual(list(before.crop(box).getdata()), list(after.crop(box).getdata()))
        # Maximizar es el siguiente botón hacia la izquierda: pide alternar con el botón izquierdo
        w.requests.clear()
        h.client.pointer(1, dc.LEAVE, -1, -1)
        pressed = []
        for dx in range(3, 90, 3):
            h.client.click(1, x - dx, w.geometry["titleBar"][1] + w.geometry["titleBar"][3] / 2)
            h.client.settle(0.06)
            # El de cerrar ocupa varios píxeles más a la izquierda: el siguiente botón distinto
            pressed = [r for r in w.requests if r["kind"] not in ("showToolTip", "hideToolTip", "close")]
            if pressed:
                break
        self.assertEqual(pressed[0]["kind"], "toggleMaximization")
        self.assertEqual(pressed[0]["arg"], dc.LEFT_BUTTON)
        self.assertTrue(any(r["kind"] == "showToolTip" and r["text"] for r in w.requests), "sin tooltip")

    def test_pointer_result_like_kwin(self):
        """Pulsar la barra (no un botón): sin aceptar y sección 9 → el compositor mueve; un botón la acepta."""
        h = self.helper(kdeglobals=scheme("BreezeDark"))
        w = h.client.create(1, width=800, height=500)
        h.client.wait_frame(1)
        h.client.settle()
        tx, ty, tw, th = w.geometry["titleBar"]
        h.client.click(1, tx + tw * 0.3, ty + th / 2)
        h.client.settle(0.2)
        press = [r for r in w.results if r[0] == dc.PRESS]
        self.assertEqual(press[-1][:3], (dc.PRESS, 0, 9), w.results)
        w.results.clear()
        x, request = self.find_button(h, 1, from_right=True)
        self.assertEqual(request and request["kind"], "close")
        self.assertIn((dc.PRESS, 1), [r[:2] for r in w.results])
        # Debajo del marco, en la franja sólo para redimensionar: sección inferior
        left, top, right, bottom = w.geometry["borders"]
        extra = w.geometry["resizeOnly"][3]
        self.assertGreater(extra + bottom, 0, w.geometry)
        w.results.clear()
        y = top + 500 + bottom + max(extra, 1) / 2
        h.client.pointer(1, dc.LEAVE, -1, -1)
        h.client.pointer(1, dc.MOTION, 400, y)
        h.client.pointer(1, dc.PRESS, 400, y, dc.LEFT_BUTTON, dc.LEFT_BUTTON)
        h.client.settle(0.2)
        self.assertEqual([r[2] for r in w.results if r[0] == dc.PRESS], [7], w.results)

    def test_button_layout_from_kwinrc(self):
        h = self.helper(kdeglobals=scheme("BreezeDark"), left="XIA", right="")
        w = h.client.create(1)
        h.client.wait_frame(1)
        h.client.settle()
        self.save(dc.frame_image(w.frames[-1]).crop((0, 0, 800, 60)), "BreezeDark-left-buttons")
        _, request = self.find_button(h, 1, from_right=False)
        self.assertEqual(request and request["kind"], "close", w.requests)
        _, request = self.find_button(h, 1, from_right=True)
        self.assertEqual(request and request["kind"], "close")  # sigue siendo el primero por la izquierda

    def test_scale(self):
        h = self.helper(kdeglobals=scheme("BreezeDark"))
        w = h.client.create(1, width=800, height=500, scale=1.5)
        frame = h.client.wait_frame(1)
        h.client.settle()
        frame = w.frames[-1]
        top = w.geometry["borders"][1]
        self.assertEqual(frame.scale, 1.5)
        self.assertEqual(frame.parts[0][0][2], math.ceil(800 * 1.5))
        self.assertEqual(frame.parts[0][0][3], math.ceil(top * 1.5))
        self.save(dc.frame_image(frame).crop((0, 0, 1200, 90)), "BreezeDark-scale-1.5")

    def test_windows_shadow_and_destroy(self):
        h = self.helper(kdeglobals=scheme("BreezeDark"))
        a = h.client.create(1, caption="uno")
        b = h.client.create(2, caption="dos", flags=dc.DEFAULT_FLAGS)  # inactiva
        h.client.wait_frame(1)
        h.client.wait_frame(2)
        h.client.settle()
        self.assertTrue(a.shadow and a.shadow["pixels"], "sin sombra")
        self.assertGreater(a.shadow["padding"][1], 0)
        _, active = self.title_pixel(a)
        _, inactive = self.title_pixel(b)
        self.assertNotEqual(active, inactive)
        h.client.destroy(1)
        h.client.send(dc.PING, 2)
        self.assertTrue(h.client.wait(lambda: False, 0.3) or True)
        h.client.update(2, caption="dos (cambiado)", flags=dc.DEFAULT_FLAGS | dc.ACTIVE)
        self.assertIsNotNone(h.client.wait_frame(2, after=b.frames[-1].serial))
        self.assertEqual(h.client.errors, [])
        self.assertEqual(h.proc.poll(), None, "el auxiliar no debe caer")

    def test_shadow_memfd_is_immutable(self):
        h = self.helper(kdeglobals=scheme("BreezeDark"))
        received = []
        original = h.client._handle

        def inspect(data, fds):
            if dc.HEADER.unpack_from(data)[2] == dc.SHADOW and fds:
                received.append(fcntl.fcntl(fds[0], fcntl.F_GET_SEALS))
            return original(data, fds)

        h.client._handle = inspect
        h.client.create(1)
        self.assertIsNotNone(h.client.wait_frame(1))
        required = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SEAL
        self.assertTrue(received)
        self.assertTrue(all(value & required == required for value in received))

    def test_native_shadow_preferences_remove_and_restore(self):
        h = self.helper(kdeglobals=scheme("BreezeDark"))
        w = h.client.create(1)
        self.assertIsNotNone(h.client.wait_frame(1))
        h.client.settle(.2)
        self.assertTrue(w.shadow and w.shadow["pixels"])
        previous = w.shadow["serial"]
        (h.config / "breezerc").write_text("[Common]\nShadowSize=0\n")
        self.assertTrue(h.client.wait(lambda: w.shadow["serial"] > previous and not w.shadow["pixels"], 5),
                        "La preferencia original de Breeze debe retirar la sombra")
        previous = w.shadow["serial"]
        (h.config / "breezerc").write_text("[Common]\nShadowSize=1\nShadowStrength=100\nShadowColor=80,40,10\n")
        self.assertTrue(h.client.wait(lambda: w.shadow["serial"] > previous and bool(w.shadow["pixels"]), 5))
        self.assertLess(w.shadow["size"][0], 273, "Debe usar el tamaño pequeño de Breeze")
        self.assertGreater(max(w.shadow["pixels"][2::4]), 0, "Debe conservar el color nativo configurado")
        # Reconnecting gets the complete current shadow, independent of the former client cache.
        h.client.close()
        h.client = dc.Client(str(h.socket))
        new = h.client.create(2)
        self.assertIsNotNone(h.client.wait_frame(2))
        self.assertTrue(new.shadow and new.shadow["pixels"])
        self.assertEqual(h.client.errors, [])

    def test_hicolor_icon_outside_bundled_breeze(self):
        """Offscreen Qt only searched ":/icons": an app icon installed in hicolor (or any
        Aurorae menu icon) was empty. The helper adds the XDG icon folders."""
        from PIL import Image
        data = Path(tempfile.mkdtemp(prefix="bwm-deco-icons-"))
        self.addCleanup(shutil.rmtree, data, True)
        folder = data / "icons/hicolor/48x48/apps"
        folder.mkdir(parents=True)
        Image.new("RGBA", (48, 48), (255, 0, 0, 255)).save(folder / "bwm-test-red.png")
        h = self.helper(kdeglobals=scheme("BreezeDark"), data=str(data))
        w = h.client.create(1, caption="icon", app_class="bwm-test", icon="bwm-test-red")
        self.assertIsNotNone(h.client.wait_frame(1))
        h.client.settle()
        image = dc.frame_image(w.frames[-1])
        top = image.crop((0, 0, image.width // 3, int(w.geometry["borders"][1])))
        red = sum(1 for p in top.getdata() if p[0] > 200 and p[1] < 60 and p[2] < 60 and p[3] > 200)
        self.assertGreater(red, 20, "hicolor icon not painted in the title bar")

    def test_aurorae_third_party(self):
        found = find_aurorae()
        if not found:
            self.skipTest("no hay temas Aurorae (BWM_TEST_AURORAE_DIR=<datos con aurorae/themes>)")
        data, theme = found
        h = self.helper(kdeglobals=scheme("BreezeDark"), library="org.kde.kwin.aurorae",
                        theme=f"__aurorae__svg__{theme}", data=data)
        self.assertTrue(h.client.ack[1].startswith("org.kde.kwin.aurorae"), h.client.ack)
        w = h.client.create(1, caption=f"Aurorae {theme}")
        self.assertIsNotNone(h.client.wait_frame(1, timeout=8))
        h.client.settle(0.5)
        image = dc.frame_image(w.frames[-1])
        self.save(image.crop((0, 0, image.width, 60)), f"Aurorae-{theme}")
        self.assertGreater(w.geometry["borders"][1], 10)
        top = image.crop((0, 0, image.width, int(w.geometry["borders"][1])))
        self.assertGreater(sum(1 for p in top.getdata() if p[3] > 0), top.width * 2, "barra vacía")

    def test_drawn_bottom_radius(self):
        """Radius the theme draws when it declares none: 0 for Breeze (declares 5) and for
        square Aurorae corners, about the arc for rounded ones (BWM_CONTEXT §419)."""
        h = self.helper(kdeglobals=scheme("BreezeDark"))
        w = h.client.create(1)
        h.client.wait_frame(1)
        h.client.settle(0.3)
        self.assertGreater(w.geometry["radius"][2], 0)
        self.assertEqual(w.geometry["drawnRadius"], (0.0, 0.0))
        h.close()
        data = Path(tempfile.mkdtemp(prefix="bwm-aurorae-"))
        self.addCleanup(shutil.rmtree, data, ignore_errors=True)
        piece = '<rect id="decoration-{0}" x="{1}" y="{2}" width="{3}" height="{4}" fill="#336699"/>'
        def corner(name, x, y, rounded):
            if not rounded:
                return piece.format(name, x, y, 8, 8)
            # quarter circle of radius 8 anchored at the outer bottom corner
            if name == "bottomleft":
                d = f"M {x} {y} H {x + 8} V {y + 8} A 8 8 0 0 1 {x} {y} Z"
            else:
                d = f"M {x} {y} H {x + 8} A 8 8 0 0 1 {x} {y + 8} Z"
            return f'<path id="decoration-{name}" d="{d}" fill="#336699"/>'
        for name, rounded in (("Square", False), ("Round", True)):
            theme = data / "aurorae" / "themes" / name
            theme.mkdir(parents=True)
            body = [piece.format("topleft", 0, 0, 8, 24), piece.format("top", 10, 0, 8, 24),
                    piece.format("topright", 20, 0, 8, 24), piece.format("left", 0, 30, 8, 8),
                    piece.format("center", 10, 30, 8, 8), piece.format("right", 20, 30, 8, 8),
                    corner("bottomleft", 0, 40, rounded), piece.format("bottom", 10, 40, 8, 8),
                    corner("bottomright", 20, 40, rounded)]
            (theme / "decoration.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="30" height="50">'
                                                  + "".join(body) + "</svg>")
            (theme / f"{name}rc").write_text("[General]\nShadow=false\n[Layout]\nBorderBottom=8\nBorderLeft=8\n"
                                             "BorderRight=8\nBorderTop=24\nTitleHeight=16\nPaddingBottom=0\n"
                                             "PaddingLeft=0\nPaddingRight=0\nPaddingTop=0\n")
            (theme / "metadata.desktop").write_text(f"[Desktop Entry]\nName={name}\nX-KDE-PluginInfo-Name={name}\n")
        measured = {}
        for name in ("Square", "Round"):
            h = self.helper(kdeglobals=scheme("BreezeDark"), library="org.kde.kwin.aurorae",
                            theme=f"__aurorae__svg__{name}", data=str(data))
            w = h.client.create(1)
            self.assertIsNotNone(h.client.wait_frame(1, timeout=8))
            h.client.settle(0.6)
            self.assertEqual(w.geometry["radius"][2:], (0.0, 0.0))
            measured[name] = w.geometry["drawnRadius"]
            h.close()
        self.assertEqual(measured["Square"], (0.0, 0.0), measured)
        for value in measured["Round"]:
            self.assertAlmostEqual(value, 8, delta=1.0, msg=measured)

    def test_aurorae_shadow_includes_borders_for_window_created_active(self):
        """Aurorae crea su sombra en init(), antes de los bordes, y sólo la rehace al cambiar de
        activa: como KWin, el auxiliar crea la decoración inactiva y la activa después."""
        found = find_aurorae()
        if not found:
            self.skipTest("no hay temas Aurorae (BWM_TEST_AURORAE_DIR=<datos con aurorae/themes>)")
        data, theme = found
        h = self.helper(kdeglobals=scheme("BreezeDark"), library="org.kde.kwin.aurorae",
                        theme=f"__aurorae__svg__{theme}", data=data)
        w = h.client.create(1, width=360, height=240, scale=1.5)
        self.assertIsNotNone(h.client.wait_frame(1, timeout=8))
        h.client.settle(0.5)
        if not w.shadow or not w.shadow["size"][0]:
            self.skipTest(f"el tema {theme} no tiene sombra")
        left, top, right, bottom = w.geometry["borders"]
        pl, pt, pr, pb = w.shadow["padding"]
        self.assertEqual(w.shadow["size"], (round(360 + left + right + pl + pr), round(240 + top + bottom + pt + pb)))


class SupervisorTest(unittest.TestCase):
    """skins/plasma/scripts/decorator.py run: relanza el auxiliar si cae y se detiene fuera de Breeze."""

    def load(self, tmp: Path, binary: Path):
        import importlib.util
        from unittest import mock
        env = mock.patch.dict(os.environ, {"BWM_DECORATOR_BIN": str(binary), "XDG_RUNTIME_DIR": str(tmp),
                                           "XDG_STATE_HOME": str(tmp / "state")})
        env.start()
        self.addCleanup(env.stop)
        spec = importlib.util.spec_from_file_location(
            "bwm_decorator_supervisor", ROOT / "config/hypr/skins/plasma/scripts/decorator.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_restarts_after_crash_and_stops_on_clean_exit(self):
        from unittest import mock
        tmp = Path(tempfile.mkdtemp(prefix="bwm-sup-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        runs = tmp / "runs"
        binary = tmp / "fake"
        # Primera vez cae (código 1), segunda sale bien
        binary.write_text(f"#!/bin/sh\necho x >> {runs}\n[ $(wc -l < {runs}) -ge 2 ] && exit 0\nexit 1\n")
        binary.chmod(0o755)
        sup = self.load(tmp, binary)
        with mock.patch.object(sup, "active_skin", return_value="plasma"), mock.patch.object(sup.time, "sleep"):
            self.assertEqual(sup.run(), 0)
        self.assertEqual(runs.read_text().count("x"), 2)

    def test_stop_handler_does_not_reenter_subprocess_wait(self):
        from unittest import mock
        tmp=Path(tempfile.mkdtemp(prefix="bwm-sup-stop-"));self.addCleanup(shutil.rmtree,tmp,True)
        binary=tmp/"fake";binary.write_text("")
        sup=self.load(tmp,binary)
        handlers={};child=mock.Mock()
        def wait(**kwargs):
            handlers[signal.SIGTERM]()
            return -15
        import signal
        child.wait.side_effect=wait
        with mock.patch.object(sup,'active_skin',return_value="plasma"), mock.patch.object(sup.subprocess,'Popen',return_value=child), mock.patch.object(sup.signal,'signal',side_effect=lambda signum,handler:handlers.update({signum:handler})):
            self.assertEqual(sup.run(),0)
        child.terminate.assert_called_once()
        child.wait.assert_called_once_with(timeout=0.2)
        child.poll.assert_not_called()

    def test_does_nothing_outside_breeze(self):
        from unittest import mock
        tmp = Path(tempfile.mkdtemp(prefix="bwm-sup-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        binary = tmp / "fake"
        binary.write_text(f"#!/bin/sh\ntouch {tmp}/ran\n")
        binary.chmod(0o755)
        sup = self.load(tmp, binary)
        with mock.patch.object(sup, "active_skin", return_value="retro"):
            self.assertEqual(sup.run(), 0)
            self.assertEqual(sup.start(), 0)
        self.assertFalse((tmp / "ran").exists())


if __name__ == "__main__":
    unittest.main()
