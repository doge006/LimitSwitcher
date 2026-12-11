"""The Windows build leaves out parts of Pillow and Python that the app never loads (AVIF and WebP
images, colour profiles, SQLite, bzip2, xz: scripts/build_windows.ps1). The app has to start,
draw its windows and its tray icon, and reach the network without them."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEFT_OUT = ("PIL._avif", "PIL._webp", "PIL._imagingcms", "_sqlite3", "_bz2", "_lzma")

APP = r"""
import io, sys, tempfile
for name in sys.argv[1:]:
    sys.modules[name] = None  # import fails, as when the file is not there
import shutil, urllib.request, http.client, ssl, json  # what the app's network code pulls in
from PIL import Image, ImageDraw, ImageFont
from account_switcher import flyout_render as fr, fullview, fullview_render as vr
from account_switcher.web import Controller

class Host:
    def invalidate(self): pass
    def set_timer(self, name, ms): pass
    def kill_timer(self, name): pass
    def has_timer(self, name): return False
    def set_cursor(self, kind): pass
    def clipboard(self): return ""

controller = Controller()
try:
    state = controller.snapshot()
    image, hits = fr.render(state, None, 1.5)
    assert image.size[0] > 0 and hits
    view = fullview.FullView(controller, Host(), state)
    view.resize(1100, 800, 1.5)
    assert view.frame().size == (1650, 1200)
    with Image.open(fr.ASSETS / "switcher.png") as source:
        mark = source.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    mark.save(out, format="ICO", sizes=[(16, 16), (32, 32), (64, 64)])  # as pystray hands it to Windows
    assert Image.open(io.BytesIO(out.getvalue())).format == "ICO"
    for name in sys.argv[1:]:
        assert sys.modules.get(name) is None, name
finally:
    controller.close()
print("ok")
"""


class LeftOutOfTheBuild(unittest.TestCase):
    def test_the_app_runs_without_what_the_windows_build_leaves_out(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow missing")
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""),
                       ACCOUNT_SWITCHER_HOME=home)
            out = subprocess.run([sys.executable, "-c", APP, *LEFT_OUT], capture_output=True, text=True,
                                 env=env, cwd=ROOT, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-3000:])
        self.assertEqual(out.stdout.strip().splitlines()[-1], "ok")

    def test_the_build_leaves_out_the_same_parts(self):
        script = (ROOT / "scripts" / "build_windows.ps1").read_text()
        for name in LEFT_OUT:
            file = name.replace("PIL.", "PIL\\") + (".*.pyd" if name.startswith("PIL.") else ".pyd")
            self.assertIn(file, script, name)
