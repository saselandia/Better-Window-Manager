"""Microbenchmark de solo lectura. Ejecutar con python3 tests/benchmark_skin_loading.py."""
import importlib.util
import statistics
import sys
import timeit
from pathlib import Path

scripts = Path(__file__).resolve().parents[1] / "config/hypr/scripts"
sys.path.insert(0, str(scripts))
import bwm_skins

if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("requirements", scripts / "bwm-requirements.py")
    requirements = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(requirements)
    for name, action, iterations in (
        ("theme_table", lambda: bwm_skins.theme_table(Path("/tmp")), 100),
        ("report", lambda: requirements.report(None, False, None), 1),
    ):
        timings = timeit.repeat(action, number=iterations, repeat=5)
        print(f"{name}: {statistics.median(timings) * 1000 / iterations:.2f} ms (mediana, 5 × {iterations})", flush=True)
