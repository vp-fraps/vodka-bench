# SPDX-License-Identifier: GPL-3.0-or-later
r"""vodka-bench: a series of benchmark passes over several configurations, with nobody at the PC.

    python tools/vodka_series.py <series.json> [--dry-run] [--resume-paused] [--fresh]
    python tools/vodka_series.py <series.json> --recalcul    # picture gaps and summary again, no game
    python tools/vodka_series.py <series.json> --rapport     # <series folder>/rapport.html, no game
    python tools/vodka_series.py --dossier-donnees D:\vodka-bench   # the data folder, set once

The data folder (results with the shader cache, series) is set once, for the series and the bench
alike: VODKA_BENCH_DATA, else %LOCALAPPDATA%\vodka-bench\donnees.json ({"dossier": "D:\\vodka-bench"}).
Without it, the series asks for it (at a console) or stops with a message; never a synced folder
(Documents, OneDrive, Synology, Drive). "output" and "bench_output" in the series file still win.

Run again after a crash: passes already finished (passes-json/<n>-<config>.json) are reused, the
series goes on from the first missing one (--fresh runs them all again).

Each configuration is the base (the player's launcher settings, read from Run-Pascal.cmd, or a
"base_env" table) plus its own LARP_* switches. Passes alternate (A B C ... then ... C B A, so a
slow drift - heat, memory - weighs the same on every configuration). The first pass is a warm-up
that is not counted (shaders, card temperature). Every pass is `vodka-bench launch ... --run
--keep-raw` in its own process; a pass that fails is run once more. Results: one JSON per pass,
one per configuration, and series.json (all of it, with a verdict per configuration: a real
difference or noise).

"Quiet mode" (on by default, "quiet": false turns it off): the programs of tools/calme.json are
suspended (never killed) for the series and resumed at the end, whatever happens; the services it
names are stopped only when Windows allows it without administrator rights (else noted); the high
performance power plan is set and the previous one put back. What was paused and what still ran is
written into series.json. If this script itself is killed, `--resume-paused` resumes what the last
series paused (from paused.json in the series folder).

Python 3.11+ standard library only.
"""
from __future__ import annotations

import csv
import ctypes
import datetime as dt
import io
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DEFAULT_EXE = REPO / "target" / "release" / "vodka-bench.exe"
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW

# switches of Run-Pascal.cmd that a benchmark pass does not take from it
BASE_SKIP = {
    "LARP_RESOLUTION",       # the preset's output resolution
    "LARP_FSR_PATH", "LARP_DLSS_PATH", "LARP_STREAMLINE_DIR", "LARP_AMBIENT_LIVE",  # folders/files: Bench sets or refuses them
    "LARP_HITCH_MS",         # vodka-bench sets 1: one line per frame (the per-frame log)
    "LARP_PERF_OVERLAY",     # the overlay would be in the stills (picture comparison) and costs a little
    "LARP_DISPLAY_MODE",     # the preset's window mode
}


def log(msg: str) -> None:
    line = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    if LOG_FILE:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")


LOG_FILE: Path | None = None


# ------------------------------------------------------------------ base settings

def read_run_pascal(path: Path) -> dict[str, str]:
    """The LARP_* switches Run-Pascal.cmd sets unconditionally (`set "LARP_X=V"` lines)."""
    out = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r'\s*set\s+"(LARP_[A-Z0-9_]+)=([^"]*)"\s*$', line, re.I)
        if not m or m.group(1).upper() in BASE_SKIP:
            continue
        v = m.group(2)
        # a percentage is written 80%% in a .cmd file (cmd's escape); any other % is a %VARIABLE%
        pct = re.fullmatch(r"\s*([\d.]+)%%\s*", v)
        if pct:
            v = pct.group(1) + "%"
        elif "%" in v:
            continue
        out[m.group(1).upper()] = v
    return out


# ------------------------------------------------------------------ the data folder

DATA_ENV = "VODKA_BENCH_DATA"
CACHE_BYTES = 3 * 1024 ** 3        # the port's shader cache: 2 to 3 GB, about 100,000 files
PASS_BYTES = 25 * 1024 ** 2        # a pass: 15 to 25 MB (full-size stills included)
SPACE_NOTE = ("environ 3 Go pour le cache de shaders (quelque 100 000 fichiers) et 15 a 25 Mo par passage "
              "(une serie de 30 passages : environ 4 Go en tout)")


def data_setting_file() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or ".") / "vodka-bench" / "donnees.json"


def synced_folder(p: Path | str) -> str | None:
    """Why `p` is refused (a synced folder: 100,000 cache files over the network), or None."""
    s = str(p).replace("/", "\\").lower()
    if any(c in ("documents", "mes documents") for c in s.split("\\")):
        return "Documents"
    for word, name in (("onedrive", "OneDrive"), ("synology", "Synology"), ("drive", "Drive")):
        if word in s:
            return name
    return None


def data_folder() -> tuple[Path | None, str]:
    """(the data folder, "") or (None, why there is none)."""
    v = os.environ.get(DATA_ENV, "").strip()
    src = DATA_ENV
    if not v:
        f = data_setting_file()
        src = str(f)
        if not f.is_file():
            return None, f"le dossier des donnees n'est pas regle ({f} absent, {DATA_ENV} vide)"
        try:
            v = (json.loads(f.read_text(encoding="utf-8-sig")).get("dossier") or "").strip()
        except Exception as e:
            return None, f"{f} illisible ({e})"
        if not v:
            return None, f"{f} : pas de \"dossier\""
    why = synced_folder(v)
    if why:
        return None, f"{v} ({src}) est un dossier synchronise ({why}) : refuse"
    return Path(v), ""


def set_data_folder(p: Path) -> Path:
    if not p.is_absolute():
        raise ValueError(f"{p} : donner un chemin complet, comme D:\\vodka-bench")
    why = synced_folder(p)
    if why:
        raise ValueError(f"{p} est un dossier synchronise ({why}) : choisir un dossier d'un disque local non synchronise")
    p.mkdir(parents=True, exist_ok=True)
    f = data_setting_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"dossier": str(p)}, indent=1), encoding="utf-8")
    return f


def free_bytes(p: Path) -> int | None:
    import shutil
    for q in [p, *p.parents]:
        if q.exists():
            try:
                return shutil.disk_usage(q).free
            except OSError:
                return None
    return None


def ask_data_folder() -> Path | None:
    """At a console: asks the data folder once, shows the free space, writes the setting."""
    if not sys.stdin or not sys.stdin.isatty():
        return None
    print(f"Dossier des donnees de vodka-bench (resultats, cache de shaders, series) : il faut {SPACE_NOTE}.")
    print("Jamais un dossier synchronise (Documents, OneDrive, Synology, Drive). Exemple : D:\\vodka-bench")
    while True:
        try:
            a = input("Dossier (vide : abandon) : ").strip().strip('"')
        except (EOFError, KeyboardInterrupt):   # no one at the console (NUL is a "console" for isatty)
            print()
            return None
        if not a:
            return None
        p = Path(a)
        try:
            f = set_data_folder(p)
        except (ValueError, OSError) as e:
            print(f"  refuse : {e}")
            continue
        fb = free_bytes(p)
        print(f"  regle dans {f}" + (f" ; place libre : {fb / 1024 ** 3:.1f} Go" if fb is not None else ""))
        return p


def resolve_folders(S: dict, interactive: bool) -> tuple[Path | None, Path | None, str]:
    """(series root, bench results folder, why not) from the spec, else the data folder."""
    out, bench = S.get("output"), S.get("bench_output")
    if not (out and bench):
        d, why = data_folder()
        if d is None and interactive:
            d = ask_data_folder()
        if d is None:
            return None, None, (f"{why}. Le regler une fois : python tools\\vodka_series.py --dossier-donnees D:\\vodka-bench "
                                f"(ou {DATA_ENV}, ou \"output\" et \"bench_output\" dans la serie). Il faut {SPACE_NOTE}.")
        out = out or str(d / "series")
        bench = bench or str(d / "resultats")
    for p in (out, bench):
        why = synced_folder(p)
        if why:
            return None, None, f"{p} : dossier synchronise ({why}), refuse"
    return Path(out), Path(bench), ""


def settings_with(src: Path, changes: dict[str, str], dst: Path) -> Path:
    """vodka-bench v2: a copy of the game settings file `src` with `changes` (key -> value) made: a key
    already in the file is changed where it is (whatever its section), the others are added at the end
    of the file's first section (the port reads a key by its name, whatever the section). Written to
    `dst` at each pass, so a configuration follows the player's file as it is that night."""
    lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
    left = dict(changes)
    out = []
    for line in lines:
        t = line.strip()
        if "=" in t and not t.startswith((";", "#", "[")):
            k = t.split("=", 1)[0].strip()
            if k in left:
                line = f"{k} = {left.pop(k)}"
        out.append(line)
    if left:
        first = next((i for i, l in enumerate(out) if l.strip().startswith("[")), len(out))
        add = ["; vodka-bench : reglages de la configuration, absents du fichier du joueur"] + [f"{k} = {v}" for k, v in left.items()]
        out[first:first] = add + [""]
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(out) + "\n", encoding="ascii", errors="replace")
    return dst


def read_settings_ini(path: Path) -> dict[str, str]:
    """The lines of a port settings.ini that set something (key = value, not default), by section."""
    out, section = {}, ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        elif "=" in line and not line.startswith((";", "#")):
            k, v = (x.strip() for x in line.split("=", 1))
            if k and v.lower() != "default":
                out[f"{section}.{k}" if section else k] = v
    return out


# ------------------------------------------------------------------ processes (quiet mode)

def tasklist() -> list[tuple[str, int]]:
    r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    out = []
    for row in csv.reader(io.StringIO(r.stdout)):
        if len(row) >= 2 and row[1].isdigit():
            out.append((row[0], int(row[1])))
    return out


def base_name(image: str) -> str:
    return image[:-4] if image.lower().endswith(".exe") else image


PROCESS_SUSPEND_RESUME = 0x0800


def _suspend(pid: int, resume: bool) -> bool:
    k32, nt = ctypes.windll.kernel32, ctypes.windll.ntdll
    h = k32.OpenProcess(PROCESS_SUSPEND_RESUME, False, pid)
    if not h:
        return False
    try:
        fn = nt.NtResumeProcess if resume else nt.NtSuspendProcess
        return fn(ctypes.c_void_p(h)) == 0
    finally:
        k32.CloseHandle(h)


def service_state(name: str) -> str:
    r = subprocess.run(["sc", "query", name], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    m = re.search(r"(?:STATE|ÉTAT|ETAT)\s*:\s*\d+\s+(\w+)", r.stdout, re.I)
    return m.group(1).upper() if m else ("ABSENT" if r.returncode else "?")


class Quiet:
    """Suspends the listed programs, stops what services it can, sets the power plan; undo() puts
    everything back. State in <series>/paused.json so a killed series can be undone later."""

    def __init__(self, cfg: dict, state_file: Path):
        self.cfg, self.state_file = cfg, state_file
        self.paused: list[dict] = []
        self.services: list[dict] = []
        self.power_before: str | None = None
        self.power_set: str | None = None

    def save(self):
        self.state_file.write_text(json.dumps({"paused": self.paused, "services": self.services, "power_before": self.power_before}, indent=1), encoding="utf-8")

    def apply(self) -> dict:
        never = {n.lower() for n in self.cfg.get("never", [])}
        want = {n.lower() for n in self.cfg.get("pause", [])} - never
        me = os.getpid()
        for image, pid in tasklist():
            n = base_name(image).lower()
            if n in want and pid != me:
                ok = _suspend(pid, resume=False)
                self.paused.append({"name": image, "pid": pid, "suspended": ok})
        self.save()
        for s in self.cfg.get("services", []):
            st = service_state(s)
            rec = {"name": s, "state_before": st, "stopped": False}
            if st == "RUNNING":
                r = subprocess.run(["sc", "stop", s], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
                rec["stopped"] = r.returncode == 0
                if r.returncode:
                    rec["why"] = "refused (administrator rights needed)" if "5" in re.findall(r"\b(\d+)\b", r.stdout)[:3] or "refus" in r.stdout.lower() else r.stdout.strip()[-120:]
            self.services.append(rec)
        self.save()
        want_plan = self.cfg.get("power_plan")
        r = subprocess.run(["powercfg", "-getactivescheme"], capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
        m = re.search(r"([0-9a-f]{8}-[0-9a-f-]{27})", r.stdout)
        self.power_before = m.group(1) if m else None
        if want_plan and self.power_before and want_plan != self.power_before:
            subprocess.run(["powercfg", "-setactive", want_plan], creationflags=NO_WINDOW)
            self.power_set = want_plan
        self.save()
        return self.record()

    def undo(self):
        for p in self.paused:
            if p.get("suspended") and not p.get("resumed"):
                p["resumed"] = _suspend(p["pid"], resume=True)
        for s in self.services:
            if s.get("stopped") and not s.get("restarted"):
                r = subprocess.run(["sc", "start", s["name"]], capture_output=True, text=True, creationflags=NO_WINDOW)
                s["restarted"] = r.returncode == 0
        if self.power_set and self.power_before:
            subprocess.run(["powercfg", "-setactive", self.power_before], creationflags=NO_WINDOW)
        self.save()

    def record(self) -> dict:
        return {"paused": self.paused, "services": self.services, "power_plan_before": self.power_before, "power_plan_set": self.power_set}


def resume_from(state_file: Path):
    st = json.loads(state_file.read_text(encoding="utf-8"))
    q = Quiet({}, state_file)
    q.paused, q.services, q.power_before = st.get("paused", []), st.get("services", []), st.get("power_before")
    q.power_set = q.power_before and "?"
    q.undo()
    log(f"resumed {sum(1 for p in q.paused if p.get('resumed'))} programs, restarted {sum(1 for s in q.services if s.get('restarted'))} services")


# ------------------------------------------------------------------ GPU sampling

class GpuSampler(threading.Thread):
    """nvidia-smi every 2 s during a pass: temperature, graphics clock, power."""

    def __init__(self):
        super().__init__(daemon=True)
        self.rows: list[tuple[float, float, float, float]] = []
        self.stop_ev = threading.Event()

    def run(self):
        while not self.stop_ev.is_set():
            r = gpu_now()
            if r:
                self.rows.append((time.time(), *r))
            self.stop_ev.wait(2.0)

    def summary(self, t0: float | None = None, t1: float | None = None) -> dict:
        rows = [r for r in self.rows if (t0 is None or r[0] >= t0) and (t1 is None or r[0] <= t1)]
        if not rows:
            return {}
        col = lambda i: [r[i] for r in rows]
        return {"samples": len(rows), "temp_c_mean": round(statistics.mean(col(1)), 1), "temp_c_max": max(col(1)),
                "clock_mhz_mean": round(statistics.mean(col(2))), "clock_mhz_min": min(col(2)), "power_w_mean": round(statistics.mean(col(3)), 1)}


def gpu_now():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,clocks.gr,power.draw", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW)
        t, c, p = [float(x) for x in r.stdout.strip().splitlines()[0].split(",")]
        return t, c, p
    except Exception:
        return None


# ------------------------------------------------------------------ one pass

GAME_NAMES = {"vodka.exe", "vodka-relief.exe", "vodka-banc.exe", "larp.exe", "game_scarlett_master.exe"}


def game_running() -> list[str]:
    return [f"{n} ({p})" for n, p in tasklist() if n.lower() in GAME_NAMES or n.lower() in {"vodka-bench.exe", "gtavi-bench.exe"}]


def wait_for_free_pc(max_wait_s: float) -> bool:
    t = time.time()
    while True:
        busy = game_running()
        if not busy:
            return True
        if time.time() - t > max_wait_s:
            log(f"the game is still running after {max_wait_s:.0f} s ({', '.join(busy)}): series stopped")
            return False
        log(f"a game or bench is running ({', '.join(busy)}): waiting")
        time.sleep(30)


def run_pass(S: dict, cfg: dict, env: dict[str, str], out_root: Path, label: str) -> dict:
    exe = Path(S.get("exe") or DEFAULT_EXE)
    # one results folder for every series: the port's shader cache lives in its cache\ and stays warm
    passes = Path(S["bench_output"])
    passes.mkdir(parents=True, exist_ok=True)
    argv = [str(exe), "launch", "--layer", S["layer"], "--game", S["game"], "--preset", S["preset"], "--output", str(passes),
            "--keep-raw", "--no-overlay", "--run"]
    argv.append("--warm-then-run" if S.get("warmup", "warm-then-run") == "warm-then-run" else "--no-warmup")
    if S.get("short", True):
        argv.append("--short")
    # vodka-bench v2: another scenario and its path ("scenario": "vodka-lieux"); default: standard
    if S.get("scenario"):
        argv += ["--scenario", str(S["scenario"])]
    # the static shots' stills at the game's output size (data/stills-full/, JPEG 0.95 4:4:4, about
    # 1 MB each): the picture comparison sees an upscaler's blur ("full_stills": false: off)
    if S.get("full_stills", True):
        argv.append("--full-stills")
    # the player's own game settings (F10, settings.ini), copied into the run's data folder
    # a configuration may bring its own settings file ("settings_from" in the configuration wins)
    settings = cfg.get("settings_from") or S.get("settings_from")
    # vodka-bench v2: "settings_set" (key -> value), the configuration's game settings on top of that file
    if settings and cfg.get("settings_set"):
        settings = str(settings_with(Path(settings), {k: str(v) for k, v in cfg["settings_set"].items()},
                                     out_root / "reglages" / f"{cfg['name']}.ini"))
    if settings:
        argv += ["--settings-from", str(settings)]
    for k, v in env.items():
        argv += ["--port-env", f"{k}={v}"]
    before = {p.name for p in passes.iterdir() if p.is_dir()}
    rec = {"label": label, "config": cfg["name"], "env": env, "argv": argv, "started": dt.datetime.now().isoformat(timespec="seconds"),
           "gpu_before": dict(zip(["temp_c", "clock_mhz", "power_w"], gpu_now() or []))}
    sampler = GpuSampler()
    sampler.start()
    t0 = time.time()
    log_path = out_root / "logs" / f"{label}.txt"
    log_path.parent.mkdir(exist_ok=True)
    with open(log_path, "w", encoding="utf-8", errors="replace") as lf:
        p = subprocess.Popen(argv, stdout=lf, stderr=subprocess.STDOUT, creationflags=NO_WINDOW, cwd=str(out_root))
        try:
            code = p.wait(timeout=float(S.get("pass_timeout_s", 2400)))
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=NO_WINDOW)
            code = -999
    sampler.stop_ev.set()
    rec["exit_code"] = code
    rec["seconds"] = round(time.time() - t0)
    new = sorted(p for p in passes.iterdir() if p.is_dir() and p.name not in before and p.name != "cache")
    rec["run_folder"] = str(new[-1]) if new else None
    rec["gpu_whole_pass"] = sampler.summary()
    if rec["run_folder"]:
        rec.update(read_run(Path(rec["run_folder"]), sampler))
    else:
        rec["valid"] = False
        rec["error"] = "no run folder"
    rec["log"] = str(log_path)
    return rec


def find(run: Path, name: str) -> Path | None:
    for c in (run / "data" / name, run / name):
        if c.is_file():
            return c
    return None


HITCH = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z.*?hitch: ([\d.]+) ms between presents")


def hitch_frames(stdout: Path) -> list[tuple[float, float]]:
    out = []
    with open(stdout, encoding="utf-8", errors="replace") as f:
        for line in f:
            if "hitch: " not in line:
                continue
            m = HITCH.search(line)
            if m:
                t = dt.datetime.fromisoformat(m.group(1)).replace(tzinfo=dt.timezone.utc).timestamp()
                out.append((t, float(m.group(2))))
    return out


# the port's 5 s line: "<t>Z INFO larp_gpu::host: 18.4 fps, 54.3 ms/frame (...), 5321 draws/frame; ..."
HOST_LINE = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z.*?larp_gpu::host: [\d.]+ fps, .*?\b(\d+) draws/frame")
# scene footprint (as PascalVodka 0.8.2's scripts/bench.ps1): a shot whose draws differ from the
# base's by more than this does not draw the same scene (a setting that culls, streaming not done)
DRAWS_ALERT_PCT = 10.0


def host_draws(stdout: Path) -> list[tuple[float, int]]:
    """(time, draws a frame) of each 5 s line of the port's log."""
    out = []
    with open(stdout, encoding="utf-8", errors="replace") as f:
        for line in f:
            if "draws/frame" not in line:
                continue
            m = HOST_LINE.search(line)
            if m:
                out.append((dt.datetime.fromisoformat(m.group(1)).replace(tzinfo=dt.timezone.utc).timestamp(), int(m.group(2))))
    return out


def add_draws(rec: dict) -> bool:
    """Each measured shot's draws a frame (mean of the 5 s lines in its window), read from the run
    folder; for pass files written before the scene footprint. True when something was added."""
    run = Path(rec.get("run_folder") or "")
    rp, rj, so = find(run, "report.json"), find(run, "run.json"), find(run, "stdout.txt")
    if not (rp and rj and so):
        return False
    t0 = (json.loads(rj.read_text(encoding="utf-8")).get("clock") or {}).get("t0_s")
    if t0 is None:
        return False
    win = {seg.get("shot"): (t0 + seg["start_s"], t0 + seg["end_s"]) for seg in json.loads(rp.read_text(encoding="utf-8")).get("segments", [])
           if seg.get("measured") and seg.get("role") == "measure" and seg.get("start_s") is not None and seg.get("end_s") is not None}
    lines = host_draws(so)
    done = False
    for sh in rec.get("shots", []):
        w = win.get(sh.get("shot"))
        d = [n for t, n in lines if w and w[0] <= t < w[1]]
        if d:
            sh["draws_per_frame"] = round(statistics.mean(d))
            done = True
    return done


def scene_footprint(base: list[dict], cand: list[dict]) -> dict:
    """Per shot, the draws a frame of `cand` against the base's; an alert beyond DRAWS_ALERT_PCT."""
    def per_shot(ps):
        out: dict[str, list[int]] = {}
        for p in ps:
            if p.get("valid"):
                for sh in p.get("shots", []):
                    if sh.get("draws_per_frame"):
                        out.setdefault(sh["shot"], []).append(sh["draws_per_frame"])
        return out
    b, c = per_shot(base), per_shot(cand)
    shots, alerts = {}, []
    for k in b:
        if k in c:
            mb, mc = statistics.mean(b[k]), statistics.mean(c[k])
            d = round(100 * (mc - mb) / mb, 1)
            shots[k] = {"base": round(mb), "config": round(mc), "ecart_pct": d}
            if abs(d) > DRAWS_ALERT_PCT:
                alerts.append(f"{k} : {d:+.1f} % d'objets dessines ({round(mc)} contre {round(mb)} par image)")
    return {"per_shot": shots, "alertes": alerts,
            "regle": f"objets dessines par image (lignes de 5 s du port), plan par plan ; alerte au-dela de {DRAWS_ALERT_PCT:.0f} % "
                     "d'ecart : la scene dessinee n'est pas la meme (reglage qui elimine des objets, chargement du decor pas fini)"} if shots else {}


def frame_stats(ms: list[float]) -> dict:
    if not ms:
        return {"frames": 0}
    s = sorted(ms)
    n = len(s)
    pct = lambda q: s[min(n - 1, int(q * (n - 1) + 0.5))]
    total = sum(s)
    # 1 % low: the frame rate of the slowest 1 % of frames (mean of their times)
    worst = s[-max(1, n // 100):]
    return {"frames": n, "seconds": round(total / 1000, 2), "fps_mean": round(n / (total / 1000), 2),
            "fps_median": round(1000 / pct(0.5), 2), "ms_median": round(pct(0.5), 2), "ms_p95": round(pct(0.95), 2), "ms_p99": round(pct(0.99), 2),
            "ms_max": round(s[-1], 1), "low_1pct_fps": round(1000 / statistics.mean(worst), 2),
            "stutters_over_2x_median": sum(1 for x in s if x > 2 * pct(0.5)),
            "hitches_over_50ms": sum(1 for x in s if x > 50), "hitches_over_100ms": sum(1 for x in s if x > 100),
            "stutter_ratio_p99_median": round(pct(0.99) / pct(0.5), 3)}


def read_run(run: Path, sampler: GpuSampler) -> dict:
    out: dict = {}
    rp = find(run, "report.json")
    rj = find(run, "run.json")
    if not rp:
        return {"valid": False, "error": "no report.json (the run did not finish)"}
    rep = json.loads(rp.read_text(encoding="utf-8"))
    val = rep.get("validity", {})
    out["valid"] = bool(val.get("valid"))
    out["flags"] = sorted({f.get("code") for f in val.get("flags", []) if isinstance(f, dict)} | {f for f in val.get("flags", []) if isinstance(f, str)})
    out["frame_time_source"] = rep.get("frame_time_source")
    rs = rep.get("run_summary", {})
    out["bench_summary"] = {k: rs.get("frame_time", {}).get(k) for k in ("frames", "mean_fps", "median_ms", "p99_ms", "low_1pct_fps", "method")}
    out["shots_valid"], out["shots_total"] = rs.get("shots_valid"), rs.get("shots_total")
    # per shot: our own stats from the hitch lines (one per frame), on the shot's measured window
    t0 = None
    if rj:
        meta = json.loads(rj.read_text(encoding="utf-8"))
        t0 = (meta.get("clock") or {}).get("t0_s")
    so = find(run, "stdout.txt")
    frames = hitch_frames(so) if so else []
    draws = host_draws(so) if so else []
    out["hitch_lines"] = len(frames)
    shots, pooled = [], []
    for seg in rep.get("segments", []):
        if not seg.get("measured") or seg.get("role") != "measure":
            continue
        rec = {"shot": seg.get("shot"), "flags": seg.get("flags", []), "bench": {k: (seg.get("frame_time") or {}).get(k) for k in ("mean_fps", "median_ms", "low_1pct_fps", "method")}}
        g = seg.get("gpu") or {}
        rec["gpu"] = {k: (g.get(k) or {}).get("median") if isinstance(g.get(k), dict) else g.get(k) for k in ("temperature_c", "clock_mhz", "utilization_pct")}
        if t0 is not None and seg.get("start_s") is not None and seg.get("end_s") is not None:
            a, b = t0 + seg["start_s"], t0 + seg["end_s"]
            ms = [f[1] for f in frames if a <= f[0] < b]
            rec["frames"] = frame_stats(ms)
            if not ms and rec["bench"].get("mean_fps"):   # no per-frame lines (LARP_HITCH_MS=0): Bench's 5 s averages
                rec["frames"] = {"fps_mean": rec["bench"]["mean_fps"], "source": "bench (5 s averages)"}
            rec["gpu_sampled"] = sampler.summary(a, b)
            dr = [n for t, n in draws if a <= t < b]
            if dr:
                rec["draws_per_frame"] = round(statistics.mean(dr))
            pooled += ms
        shots.append(rec)
    out["shots"] = shots
    # the static-camera shots alone: the moving and streaming ones vary most from pass to pass
    # (14/12/2026: 7 % between two identical passes on all 4 short shots, 0.6-2.5 % on the static ones)
    static = static_shots()
    st = [s["frames"]["fps_mean"] for s in shots if s["shot"] in static and (s.get("frames") or {}).get("fps_mean")]
    out["fps_static_shots"] = round(statistics.mean(st), 3) if st else None
    out["frames"] = frame_stats(pooled)
    if not pooled and out["bench_summary"].get("mean_fps"):
        out["frames"] = {"fps_mean": out["bench_summary"]["mean_fps"], "source": "bench (5 s averages: no per-frame lines)"}
    else:
        out["frames"]["source"] = "hitch lines (one per frame)"
    return out


# ------------------------------------------------------------------ picture gap to the base

# The SSIM of a pass against the reference pass of the base is a distance, not a quality: a better
# picture is far from the base too (14/12/2026: far shadows every 3rd frame gave SSIM 0.65 on the
# house yard, with shadows the base lacked). Hence "ecart d'image a la base" (key ECART), and a
# side-by-side sheet per configuration to judge by eye.
ECART = "ecart_image_base"
ECART_NOTE = ("ecart d'image a la base = 1 - SSIM contre le premier passage compte de la base (0 = meme image). "
              "Ce n'est pas une perte de qualite : une image meilleure (des ombres que la base n'a pas) s'ecarte autant "
              "qu'une moins bonne. Le plancher est l'ecart entre deux passages de la base (memes reglages : personnage, "
              "invites du jeu, meteo). Juger a l'oeil sur la planche (base a gauche, configuration a droite).")


def ecart_image(S: dict, run: str, ref: str, out_file: Path, sheet: Path | None = None, label: str = "") -> dict:
    """The picture gap of `run` to the reference pass `ref` (vodka-bench quality), on the static
    shots without traffic; with `sheet`, also the side-by-side sheet of the static shots."""
    exe = Path(S.get("exe") or DEFAULT_EXE)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    argv = [str(exe), "quality", run, "--reference", ref, "--output", str(out_file)]
    if sheet:
        sheet.parent.mkdir(parents=True, exist_ok=True)
        argv += ["--sheet", str(sheet), "--sheet-shots", ",".join(sorted(static_shots())),
                 "--reference-label", "base (reference)", "--label", label or "configuration"]
    r = subprocess.run(argv, capture_output=True, text=True, creationflags=NO_WINDOW, errors="replace")
    if r.returncode or not out_file.is_file():
        return {"error": (r.stderr or r.stdout).strip()[-300:]}
    q = json.loads(out_file.read_text(encoding="utf-8"))
    return summarize_ecart(q, out_file)


def summarize_ecart(q: dict, out_file: Path | None = None) -> dict:
    clean = clean_shots()
    cs = [x for x in q.get("shots", []) if x["shot"] in clean and x.get("ssim") is not None]
    cm = [x for x in q.get("shots", []) if x["shot"] in clean and x.get("mad") is not None]
    ssim = round(statistics.mean(x["ssim"] for x in cs), 4) if cs else None
    out = {"ecart": round(1 - ssim, 4) if ssim is not None else None, "ssim": ssim,
           "mad": round(statistics.mean(x["mad"] for x in cm), 2) if cm else None,
           "clean_shots": sorted(x["shot"] for x in cs),
           "ssim_all_shots": q.get("ssim_mean"), "mad_all_shots": q.get("mad_mean"), "stills": q.get("stills_compared"),
           "full_size_stills": q.get("full_size_stills_compared", 0),
           "per_shot_ssim": {x["shot"]: x.get("ssim") for x in q.get("shots", [])}, "file": str(out_file) if out_file else None}
    sh = q.get("sheet") or {}
    if sh.get("file"):
        out["sheet"] = sh["file"]
    elif sh.get("error"):
        out["sheet_error"] = sh["error"]
    return out


def pass_ecart(p: dict) -> dict:
    """A pass's picture gap record, also from a pass file written before the rename ("quality")."""
    e = p.get(ECART)
    if e is not None:
        return e
    old = p.get("quality") or {}
    if old.get("reference"):
        return {"reference": True}
    if old.get("ssim_mean") is not None:
        return {"ecart": round(1 - old["ssim_mean"], 4), "ssim": old["ssim_mean"], "mad": old.get("mad_mean"), "old_format": True}
    return {}


def sheet_for(out_root: Path, config: str, results: dict) -> tuple[Path | None, str]:
    """The side-by-side sheet of a configuration: made from its first pass with a picture gap."""
    if any(pass_ecart(p).get("sheet") for p in results.get(config, [])):
        return None, config
    return out_root / "planches" / f"{config}.jpg", config


# vodka-bench v2: the path of the series' scenario (set by main from "scenario"; its path has the same id)
PATH_ID = "standard"


def static_shots() -> set[str]:
    try:
        d = json.loads((REPO / "paths" / f"{PATH_ID}.json").read_text(encoding="utf-8"))
        return {x["id"] for x in d["shots"] if x.get("camera") == "static"}
    except Exception:
        return {"house-yard-wide", "swamp-village-wide"}


def clean_shots() -> set[str]:
    """Shots whose stills compare: a static camera and no traffic (paths/standard.json). The moving
    and streaming shots, and those with traffic, change from pass to pass whatever the settings."""
    try:
        d = json.loads((REPO / "paths" / f"{PATH_ID}.json").read_text(encoding="utf-8"))
        return {x["id"] for x in d["shots"] if x.get("camera") == "static" and not x.get("dynamic_content")}
    except Exception:
        return {"house-yard-wide", "swamp-aerial", "swamp-village-wide"}


# ------------------------------------------------------------------ verdict

def verdict(base: list[dict], cand: list[dict]) -> dict:
    """Difference of the candidate against the base: real or noise. Uses the passes' pooled frame
    rates (our per-frame stats) and, for robustness, the per-shot ratios paired by shot."""
    def fps(p):
        return (p.get("frames") or {}).get("fps_mean")
    bf = [fps(p) for p in base if p.get("valid") and fps(p)]
    cf = [fps(p) for p in cand if p.get("valid") and fps(p)]
    if not bf or not cf:
        return {"verdict": "pas assez de passages valides", "base_fps": bf, "fps": cf}
    mb, mc = statistics.mean(bf), statistics.mean(cf)
    spread = max((max(bf) - min(bf)) if len(bf) > 1 else 0, (max(cf) - min(cf)) if len(cf) > 1 else 0)
    floor = max(spread, 0.01 * mb)          # never below 1 %: two passes alone under-state the noise
    # per shot, the candidate / base ratio of each pass pair
    ratios = []
    for sb in {s["shot"] for p in base for s in p.get("shots", [])}:
        b = [s["frames"]["fps_mean"] for p in base for s in p.get("shots", []) if s["shot"] == sb and s.get("frames", {}).get("fps_mean")]
        c = [s["frames"]["fps_mean"] for p in cand for s in p.get("shots", []) if s["shot"] == sb and s.get("frames", {}).get("fps_mean")]
        if b and c:
            ratios.append(statistics.mean(c) / statistics.mean(b))
    same_sign = ratios and (all(r > 1 for r in ratios) or all(r < 1 for r in ratios))
    delta = mc - mb
    real = abs(delta) > floor and (len(bf) + len(cf) >= 3) and (same_sign or abs(delta) > 2 * floor)
    sb = [p["fps_static_shots"] for p in base if p.get("valid") and p.get("fps_static_shots")]
    sc = [p["fps_static_shots"] for p in cand if p.get("valid") and p.get("fps_static_shots")]
    static = None
    if sb and sc:
        d2 = statistics.mean(sc) - statistics.mean(sb)
        f2 = max((max(sb) - min(sb)) if len(sb) > 1 else 0, (max(sc) - min(sc)) if len(sc) > 1 else 0, 0.01 * statistics.mean(sb))
        static = {"verdict": "ecart reel" if abs(d2) > f2 and len(sb) + len(sc) >= 3 else "bruit", "delta_fps": round(d2, 2),
                  "delta_pct": round(100 * d2 / statistics.mean(sb), 2), "noise_floor_fps": round(f2, 2), "base": sb, "fps": sc}
    return {"verdict": "ecart reel" if real else "bruit", "static_shots": static, "delta_fps": round(delta, 2), "delta_pct": round(100 * delta / mb, 2),
            "base_fps": [round(x, 2) for x in bf], "fps": [round(x, 2) for x in cf], "noise_floor_fps": round(floor, 2),
            "per_shot_ratio": [round(r, 3) for r in ratios], "all_shots_same_direction": bool(same_sign),
            "rule": "reel si |ecart| > plancher de bruit (le plus grand ecart entre passages identiques, au moins 1 %), avec au moins 3 passages, et tous les plans dans le meme sens (ou |ecart| > 2 x plancher)"}


def summarize_config(name: str, passes: list[dict], base: list[dict], is_base: bool) -> dict:
    ok = [p for p in passes if p.get("valid")]
    def m(k):
        v = [p["frames"][k] for p in ok if (p.get("frames") or {}).get(k) is not None]
        return round(statistics.mean(v), 2) if v else None
    q = [pass_ecart(p)["ssim"] for p in ok if pass_ecart(p).get("ssim") is not None]
    qm = [pass_ecart(p)["mad"] for p in ok if pass_ecart(p).get("mad") is not None]
    st = [p["fps_static_shots"] for p in ok if p.get("fps_static_shots")]
    out = {"config": name, "passes": len(passes), "valid_passes": len(ok),
           "fps_static_shots": round(statistics.mean(st), 2) if st else None,
           "fps_mean": m("fps_mean"), "fps_median": m("fps_median"), "low_1pct_fps": m("low_1pct_fps"), "ms_p99": m("ms_p99"),
           "stutters_over_2x_median": m("stutters_over_2x_median"), "hitches_over_100ms": m("hitches_over_100ms"),
           ECART: round(1 - statistics.mean(q), 4) if q else None,
           "ecart_image_ssim": round(statistics.mean(q), 4) if q else None, "ecart_image_mad": round(statistics.mean(qm), 2) if qm else None,
           "planche": next((pass_ecart(p).get("sheet") for p in passes if pass_ecart(p).get("sheet")), None),
           "gpu_temp_c": [p.get("gpu_whole_pass", {}).get("temp_c_max") for p in passes],
           "gpu_clock_mhz": [p.get("gpu_whole_pass", {}).get("clock_mhz_mean") for p in passes],
           "pass_files": [p.get("file") for p in passes]}
    out["vs_base"] = {"verdict": "reference"} if is_base else verdict(base, passes)
    if not is_base:
        sc = scene_footprint(base, passes)
        if sc:
            out["vs_base"]["empreinte_scene"] = sc
    # the picture: the base's own passes against the reference give the floor (same settings)
    bq = [pass_ecart(p)["ssim"] for p in base if p.get("valid") and pass_ecart(p).get("ssim") is not None]
    if bq:
        out["ecart_image_plancher"] = round(1 - statistics.mean(bq), 4)
    if not is_base and q:
        floor = 1 - statistics.mean(bq) if bq else None
        v = out["vs_base"]
        v[ECART] = out[ECART]
        v["ecart_image_plancher"] = round(floor, 4) if floor is not None else None
        v["ecart_image_au_dela_du_plancher"] = round(out[ECART] - floor, 4) if floor is not None else None
        v["ecart_image_planche"] = out["planche"]
        v["ecart_image_note"] = ECART_NOTE
    return out


# ------------------------------------------------------------------ the series

def series_plan(S: dict, spec_path: Path):
    base_env = dict(S.get("base_env") or {})
    if S.get("base_from"):
        base_env = {**read_run_pascal(Path(S["base_from"])), **base_env}
    configs = S["configs"]
    base_name_ = S.get("base", "base")
    if not any(c["name"] == base_name_ for c in configs):
        configs = [{"name": base_name_, "env": {}}] + configs
    cands = [c for c in configs if c["name"] != base_name_]
    base_cfg = next(c for c in configs if c["name"] == base_name_)
    order: list[dict] = []
    for rep in range(int(S.get("repeats", 2))):
        rnd = [base_cfg] + cands
        order += rnd if rep % 2 == 0 else rnd[::-1]
    if S.get("warmup_pass", True):
        order = [{**base_cfg, "name": base_name_, "_warmup": True}] + order
    return base_env, configs, base_name_, order


def main(argv: list[str]) -> int:
    global LOG_FILE
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--dossier-donnees":
        if len(argv) < 2:
            d, why = data_folder()
            print(f"dossier des donnees : {d}" if d else why)
            return 0 if d else 1
        try:
            f = set_data_folder(Path(argv[1]))
        except (ValueError, OSError) as e:
            print(f"refuse : {e}")
            return 2
        fb = free_bytes(Path(argv[1]))
        print(f"dossier des donnees : {argv[1]} (ecrit dans {f}) ; il faut {SPACE_NOTE}"
              + (f" ; place libre : {fb / 1024 ** 3:.1f} Go" if fb is not None else ""))
        return 0
    spec_path = Path(argv[0])
    S = json.loads(spec_path.read_text(encoding="utf-8"))
    global PATH_ID
    PATH_ID = str(S.get("scenario") or "standard")
    dry = "--dry-run" in argv
    offline = dry or "--recalcul" in argv or "--rapport" in argv or "--resume-paused" in argv
    series_root, bench_out, why = resolve_folders(S, interactive=not offline)
    if series_root is None:
        print(f"pas de passage : {why}")
        if not dry:
            return 2
        series_root = bench_out = None
    name = S.get("name") or spec_path.stem
    out_root = series_root / name if series_root else None
    if bench_out:
        S["bench_output"] = str(bench_out)
    if out_root:
        # results never go into a synced folder: Documents, OneDrive, Synology, Drive, and the spec's "forbidden_output"
        up = str(out_root).replace("/", "\\").upper()
        for bad in [b.upper() for b in S.get("forbidden_output", [])]:
            if bad.replace("/", "\\") in up:
                print(f"refused: results never go into a synced folder ({bad})")
                return 2
        if not dry:
            out_root.mkdir(parents=True, exist_ok=True)
            LOG_FILE = out_root / "series-log.txt"
    if "--resume-paused" in argv:
        resume_from(out_root / "paused.json")
        return 0
    base_env, configs, base_name_, order = series_plan(S, spec_path)
    env_of = lambda c: {**base_env, **c.get("env", {})}
    if "--recalcul" in argv:
        recompute(S, out_root, base_name_)
        if "--rapport" not in argv:
            return 0
    if "--rapport" in argv:
        sys.path.insert(0, str(Path(__file__).resolve().parent))  # aussi avec python -I
        import vodka_rapport
        log(f"rapport : {vodka_rapport.write_report(out_root, REPO)}")
        return 0
    log(f"series {name}: {len(order)} passes: " + " ".join(("(chauffe)" if c.get("_warmup") else c["name"]) for c in order))
    log(f"base switches: {base_env}")
    log(f"results: {out_root or '(dossier des donnees non regle)'} ; passes: {S.get('bench_output') or '(dossier des donnees non regle)'}")
    settings = None
    if S.get("settings_from"):
        sf = Path(S["settings_from"])
        if not sf.is_file():
            print(f"pas de passage : \"settings_from\" {sf} introuvable")
            return 2
        settings = {"file": str(sf), "set": read_settings_ini(sf),
                    "note": "copie dans le dossier de donnees de chaque passage avant le lancement (l'original n'est que lu) ; "
                            "les variables (base, configuration, preréglage) passent avant lui"}
        log(f"game settings from {sf}: {settings['set']}")
    if dry:
        for c in order:
            print(c["name"], env_of(c))
        return 0
    # the space it takes: the cache once, then each pass
    need = len(order) * PASS_BYTES + (0 if (bench_out / "cache").is_dir() else CACHE_BYTES)
    fb = free_bytes(bench_out)
    if fb is not None and fb < need:
        log(f"pas de passage : {fb / 1024 ** 3:.1f} Go libres sur {bench_out}, il en faut environ {need / 1024 ** 3:.1f} ({SPACE_NOTE})")
        return 2
    quiet_rec = None
    q = None
    if S.get("quiet", True):
        qcfg = json.loads((Path(S["quiet_file"]) if S.get("quiet_file") else HERE / "calme.json").read_text(encoding="utf-8"))
        q = Quiet(qcfg, out_root / "paused.json")
    results: dict[str, list[dict]] = {c["name"]: [] for c in configs}
    series = {"name": name, "started": dt.datetime.now().isoformat(timespec="seconds"), "spec": S, "base_env": base_env,
              "settings_from": settings, "order": [c["name"] + (" (chauffe)" if c.get("_warmup") else "") for c in order]}
    reference_run = S.get("reference_run")
    # vodka-bench v2: "fin_avant": "09:00" : no pass starts that would not end by then (the player takes
    # the PC back); its length is the mean of the passes run so far, else "minutes_par_passage"
    deadline = None
    if S.get("fin_avant"):
        h, m = (int(x) for x in str(S["fin_avant"]).split(":"))
        start = dt.datetime.now()
        deadline = start.replace(hour=h, minute=m, second=0, microsecond=0)
        if deadline <= start:
            deadline += dt.timedelta(days=1)
        series["fin_avant"] = deadline.isoformat(timespec="minutes")
    pass_secs: list[float] = []
    try:
        if not wait_for_free_pc(float(S.get("wait_for_game_s", 1800))):
            series["stopped"] = "the game was running"
            return 3
        if q:
            quiet_rec = q.apply()
            log(f"quiet mode: paused {sum(1 for p in q.paused if p['suspended'])} processes, services: "
                + ", ".join(f"{s['name']} {s['state_before']}{' stopped' if s['stopped'] else ''}" for s in q.services))
        series["still_running"] = sorted({base_name(n) for n, _ in tasklist()})
        for i, c in enumerate(order):
            label = f"{i:02d}-{c['name']}" + ("-chauffe" if c.get("_warmup") else "")
            if deadline:
                est = statistics.mean(pass_secs) if pass_secs else 60.0 * float(S.get("minutes_par_passage", 7))
                if dt.datetime.now() + dt.timedelta(seconds=est) > deadline:
                    log(f"stopped before pass {label}: a pass of about {est / 60:.0f} min would end after {deadline:%H:%M} (fin_avant)")
                    series["stopped"] = f"fin_avant {deadline:%H:%M}: {len(order) - i} passes not run"
                    break
            if not wait_for_free_pc(float(S.get("wait_for_game_s", 1800))):
                series["stopped"] = "the game was running"
                break
            rec = None
            done_file = out_root / "passes-json" / f"{label}.json"
            if done_file.is_file() and "--fresh" not in argv:
                old_rec = json.loads(done_file.read_text(encoding="utf-8"))
                if old_rec.get("run_folder") and old_rec.get("exit_code") == 0:
                    log(f"pass {label}: already done ({old_rec['run_folder']}), reused")
                    if pass_ecart(old_rec).get("reference"):
                        reference_run = old_rec["run_folder"]
                        old_rec.pop("quality", None)
                        old_rec[ECART] = {"reference": True}
                        done_file.write_text(json.dumps(old_rec, indent=1), encoding="utf-8")
                    elif reference_run and not c.get("_warmup") and (not old_rec.get(ECART) or "error" in old_rec[ECART]):
                        # computed again (and in the new form, with its sheet, for a pass file older than the rename)
                        old_rec.pop("quality", None)
                        old_rec[ECART] = ecart_image(S, old_rec["run_folder"], reference_run, out_root / "quality" / f"{label}.json",
                                                     *sheet_for(out_root, c["name"], results))
                        done_file.write_text(json.dumps(old_rec, indent=1), encoding="utf-8")
                    if not c.get("_warmup"):
                        results[c["name"]].append(old_rec)
                    continue
            for attempt in range(1 + int(S.get("retries", 1))):
                log(f"pass {label} (attempt {attempt + 1}): {env_of(c)}")
                rec = run_pass(S, c, env_of(c), out_root, label)
                rec["attempt"] = attempt + 1
                if rec.get("seconds"):
                    pass_secs.append(float(rec["seconds"]))
                log(f"  -> exit {rec['exit_code']}, valid {rec.get('valid')}, {rec.get('frames', {}).get('fps_mean')} fps (per frame), "
                    f"{rec.get('hitch_lines')} frame lines, GPU {rec.get('gpu_whole_pass', {}).get('temp_c_max')} C")
                if rec.get("valid") or rec.get("run_folder") and rec.get("frames", {}).get("frames"):
                    break
            if c.get("_warmup"):
                rec["warmup"] = True
            if rec.get("run_folder") and not c.get("_warmup") and rec.get("valid") is not False:
                if reference_run is None and c["name"] == base_name_:
                    reference_run = rec["run_folder"]
                    rec[ECART] = {"reference": True}
                elif reference_run:
                    rec[ECART] = ecart_image(S, rec["run_folder"], reference_run, out_root / "quality" / f"{label}.json",
                                             *sheet_for(out_root, c["name"], results))
            (out_root / "passes-json").mkdir(exist_ok=True)
            pf = out_root / "passes-json" / f"{label}.json"
            rec["file"] = str(pf)
            pf.write_text(json.dumps(rec, indent=1), encoding="utf-8")
            if not c.get("_warmup"):
                results[c["name"]].append(rec)
            write_summary(out_root, series, results, base_name_, quiet_rec, reference_run)
    finally:
        if q:
            q.undo()
            quiet_rec = q.record()
            log("quiet mode undone: programs resumed, services restarted, power plan put back")
        series["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        write_summary(out_root, series, results, base_name_, quiet_rec, reference_run)
    log(f"done: {out_root / 'series.json'}")
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))  # aussi avec python -I
        import vodka_rapport
        log(f"rapport : {vodka_rapport.write_report(out_root, REPO)}")
    except Exception as e:  # the report never fails the series
        log(f"rapport non ecrit : {e!r}")
    return 0


def recompute(S: dict, out_root: Path, base_name_: str) -> None:
    """--recalcul: every pass's picture gap to the reference again (new form, sheets) and the
    summary, from the pass files; no game, nothing paused."""
    files = sorted((out_root / "passes-json").glob("*.json"))
    recs = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    ref = S.get("reference_run") or next((r["run_folder"] for r in recs if pass_ecart(r).get("reference")), None)
    if ref is None:
        ref = next((r["run_folder"] for r in recs if r.get("config") == base_name_ and not r.get("warmup") and r.get("run_folder")
                    and r.get("valid") is not False), None)
    old = {}
    if (out_root / "series.json").is_file():
        old = json.loads((out_root / "series.json").read_text(encoding="utf-8"))
    results: dict[str, list[dict]] = {}
    for f, r in zip(files, recs):
        if r.get("warmup"):
            continue
        name = r.get("config") or f.stem.split("-", 1)[-1]
        results.setdefault(name, [])
        if r.get("run_folder") and not any(sh.get("draws_per_frame") for sh in r.get("shots", [])):
            add_draws(r)
        if r.get("run_folder") == ref:
            r.pop("quality", None)
            r[ECART] = {"reference": True}
        elif ref and r.get("run_folder") and r.get("valid") is not False:
            r.pop("quality", None)
            r[ECART] = ecart_image(S, r["run_folder"], ref, out_root / "quality" / f"{f.stem}.json", *sheet_for(out_root, name, results))
            log(f"{f.stem}: ecart d'image a la base {r[ECART].get('ecart')} ({r[ECART].get('full_size_stills')} captures pleine taille)")
        f.write_text(json.dumps(r, indent=1), encoding="utf-8")
        results[name].append(r)
    series = {k: v for k, v in old.items() if k not in ("configs", "reference_run", "quiet", "ecart_image_note")}
    series.setdefault("name", out_root.name)
    series["recomputed"] = dt.datetime.now().isoformat(timespec="seconds")
    _write_summary(out_root, series, results, base_name_, old.get("quiet"), ref)
    log(f"recalcul fait : {out_root / 'series.json'}")


def write_summary(out_root: Path, series: dict, results: dict, base_name_: str, quiet_rec, reference_run):
    try:
        _write_summary(out_root, series, results, base_name_, quiet_rec, reference_run)
    except Exception as e:  # a summary bug never stops the series: the pass files are already written
        log(f"summary not written: {e!r}")


def _write_summary(out_root: Path, series: dict, results: dict, base_name_: str, quiet_rec, reference_run):
    base = results.get(base_name_, [])
    configs = {}
    for name, passes in results.items():
        s = summarize_config(name, passes, base, name == base_name_)
        configs[name] = s
        (out_root / f"config-{name}.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    # base against itself: the floor of the picture measure (same settings, different passes)
    series = {**series, "reference_run": reference_run, "quiet": quiet_rec, "ecart_image_note": ECART_NOTE, "configs": configs}
    (out_root / "series.json").write_text(json.dumps(series, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
