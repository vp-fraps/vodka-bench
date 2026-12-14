# SPDX-License-Identifier: GPL-3.0-or-later
"""vodka-bench: tests of tools/vodka_series.py (standard library only: python -m unittest tests.test_vodka_series)."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("vodka_series", REPO / "tools" / "vodka_series.py")
vs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vs)
sys.path.insert(0, str(REPO / "tools"))
import vodka_rapport as vr  # noqa: E402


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


class DataFolder(unittest.TestCase):
    def setUp(self):
        self.env = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.env)

    def test_synced_folders_are_refused(self):
        for p in [r"C:\Users\X\Documents\b", r"F:\Documents", r"C:\Users\X\OneDrive\b", r"E:\SynologyDrive", r"G:\Google Drive\b"]:
            self.assertIsNotNone(vs.synced_folder(p), p)
        for p in [r"D:\vodka-bench", r"C:\PascalVodka\bancs", r"E:\docs"]:
            self.assertIsNone(vs.synced_folder(p), p)

    def test_the_setting_is_written_read_and_used_by_default(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["LOCALAPPDATA"] = d
            os.environ.pop(vs.DATA_ENV, None)
            self.assertIsNone(vs.data_folder()[0])
            # no setting, no console: no folder, a message that says how to set it
            out, bench, why = vs.resolve_folders({}, interactive=False)
            self.assertIsNone(out)
            self.assertIn("--dossier-donnees", why)
            self.assertIn("3 Go", why)
            target = Path(d) / "donnees-banc"
            vs.set_data_folder(target)
            self.assertEqual(vs.data_folder()[0], target)
            out, bench, why = vs.resolve_folders({}, interactive=False)
            self.assertEqual((out, bench), (target / "series", target / "resultats"))
            # the spec's own folders still win; a synced one is refused
            out, bench, _ = vs.resolve_folders({"output": r"E:\s", "bench_output": r"E:\r"}, interactive=False)
            self.assertEqual((str(out), str(bench)), (r"E:\s", r"E:\r"))
            self.assertIsNone(vs.resolve_folders({"output": r"E:\OneDrive\s"}, interactive=False)[0])
            # the variable wins over the file, and a synced one is refused
            os.environ[vs.DATA_ENV] = r"C:\Users\X\Documents\vb"
            self.assertIsNone(vs.data_folder()[0])
            self.assertRaises(ValueError, vs.set_data_folder, Path(r"C:\Users\X\OneDrive\vb"))
            self.assertRaises(ValueError, vs.set_data_folder, Path("relatif"))


class PictureGap(unittest.TestCase):
    def test_the_gap_is_one_minus_ssim_on_the_clean_shots(self):
        q = {"shots": [{"shot": "house-yard-wide", "ssim": 0.65, "mad": 9.0}, {"shot": "swamp-village-wide", "ssim": 0.85, "mad": 5.0},
                       {"shot": "kitchen-dolly", "ssim": 0.95, "mad": 1.0}], "ssim_mean": 0.82, "full_size_stills_compared": 2,
             "sheet": {"file": "planche.jpg"}}
        e = vs.summarize_ecart(q)
        self.assertEqual((e["ssim"], e["ecart"], e["full_size_stills"], e["sheet"]), (0.75, 0.25, 2, "planche.jpg"))
        self.assertNotIn("kitchen-dolly", e["clean_shots"])

    def test_old_pass_files_are_read(self):
        self.assertEqual(vs.pass_ecart({"quality": {"reference": True}}), {"reference": True})
        self.assertEqual(vs.pass_ecart({"quality": {"ssim_mean": 0.8, "mad_mean": 3}})["ecart"], 0.2)

    def test_the_summary_says_gap_not_quality_loss(self):
        def p(fps, ssim):
            return {"valid": True, "frames": {"fps_mean": fps}, "shots": [], vs.ECART: {"ssim": ssim, "mad": 1.0}}
        base = [p(18.0, None), p(18.1, 0.92)]
        s = vs.summarize_config("ombres", [p(18.0, 0.70), p(18.1, 0.72)], base, False)
        self.assertEqual(s[vs.ECART], 0.29)
        self.assertEqual(s["vs_base"]["ecart_image_plancher"], 0.08)
        self.assertEqual(s["vs_base"]["ecart_image_au_dela_du_plancher"], 0.21)
        self.assertIn("pas une perte de qualite", s["vs_base"]["ecart_image_note"])
        self.assertFalse(any("quality" in k for k in s) or any("quality" in k for k in s["vs_base"]))


class Report(unittest.TestCase):
    def test_a_series_report_is_text_with_a_viewer(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "serie"
            (root / "passes-json").mkdir(parents=True)
            runs = {}
            for name in ("ref", "cand"):
                st = Path(d) / name / "data" / "stills-full"
                st.mkdir(parents=True)
                (st / "house-yard-wide-0.jpg").write_bytes(b"jpg-" + name.encode())
                runs[name] = str(Path(d) / name)

            def ps(cfg, i, fps, run=None):
                shots = [{"shot": "house-yard-wide", "frames": {"fps_mean": fps}}, {"shot": "kitchen-dolly", "frames": {"fps_mean": fps + 8}}]
                return {"config": cfg, "valid": True, "frames": {"fps_mean": fps + 4}, "shots": shots, "run_folder": run}
            files = {"01-base": ps("base", 1, 15.0, runs["ref"]), "02-fsr": ps("fsr", 2, 16.5, runs["cand"]),
                     "03-fsr": ps("fsr", 3, 16.4), "04-base": ps("base", 4, 15.2), "05-temoin": ps("temoin", 5, 15.1)}
            for k, v in files.items():
                (root / "passes-json" / f"{k}.json").write_text(json.dumps(v), encoding="utf-8")
            series = {"name": "serie", "started": "2026-12-14T14:58:00", "finished": "2026-12-14T17:40:00",
                      "order": ["base (chauffe)", "base", "fsr", "fsr", "base", "temoin"], "reference_run": runs["ref"],
                      "base_env": {"LARP_UPSCALER_SCALE": "0.9"},
                      "settings_from": {"file": r"C:\PascalVodka\data\7952987A\settings.ini", "set": {"picture.far_shadows": "1 in 3"}},
                      "spec": {"base": "base", "repeats": 2, "preset": "p",
                               "configs": [{"name": "base", "env": {}}, {"name": "fsr", "env": {"LARP_UPSCALER_SCALE": "0.8"}},
                                           {"name": "temoin", "env": {}}]}, "configs": {}}
            (root / "series.json").write_text(json.dumps(series), encoding="utf-8")
            out = vr.write_report(root, REPO)
            t = out.read_text(encoding="utf-8")
            self.assertIn("Taille de rendu avant FSR", t)            # from docs/reglages-a-essayer.md
            self.assertIn("Gain réel", t)
            self.assertIn("au-dessus de toute la base", t)
            self.assertIn("far_shadows = 1 in 3", t)
            self.assertIn("Voir les images : base / fsr (1 plan)", t)
            self.assertNotIn("<img src", t, "text only: the pictures are in the viewer")
            self.assertIn('"img/fsr-house-yard-wide-pleine.jpg"', t)
            self.assertEqual((root / "img" / "base-house-yard-wide-pleine.jpg").read_bytes(), b"jpg-ref")
            self.assertIn("pareil que la base", t)                   # the control


if __name__ == "__main__":
    unittest.main()
