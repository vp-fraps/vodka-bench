# SPDX-License-Identifier: GPL-3.0-or-later
"""vodka-bench: tests of tools/vodka_series.py (standard library only: python -m unittest tests.test_vodka_series)."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("vodka_series", REPO / "tools" / "vodka_series.py")
vs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vs)


class RunPascal(unittest.TestCase):
    def test_percentages_are_read_and_variables_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "Run-Pascal.cmd"
            p.write_text('\n'.join([
                'set "LARP_UPSCALER_SCALE=0.9"',
                'set "LARP_DRAW_SCALE=80%%"',        # cmd's escape of a lone %
                'set "LARP_CROWD_DENSITY=62.5%%"',
                'set "LARP_FSR_PATH=%~dp0fsr"',      # skipped by name
                'set "LARP_X=%GAMEDIR%\\y"',         # a variable: left out
                'set "LARP_RESOLUTION=%~2"',
            ]), encoding="utf-8")
            got = vs.read_run_pascal(p)
        self.assertEqual(got, {"LARP_UPSCALER_SCALE": "0.9", "LARP_DRAW_SCALE": "80%", "LARP_CROWD_DENSITY": "62.5%"})


if __name__ == "__main__":
    unittest.main()
