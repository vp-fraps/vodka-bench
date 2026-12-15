"""vodka-bench v2 : enregistrer un lieu depuis le jeu en marche (lecture seule de la mémoire).

    python tools/vodka_lieu.py enregistrer <nom> [--heure HH:MM] [--fichier lieux.json]
    python tools/vodka_lieu.py lire                       (affiche la caméra, n'écrit rien)
    python tools/vodka_lieu.py liste [--fichier lieux.json]

Lit la caméra rendue du jeu (64 octets : droite / avant / haut / position, mots de secteur dans le w de
la position) à l'adresse de la carte caméra (maps/camera-map-1.0.2.1-worldfocus.json), et l'angle de vue.
Rien n'est écrit dans le jeu. Le lieu est ajouté à <dossier des données>\\lieux\\lieux.json (D:\\vodka-bench\\
lieux\\lieux.json), le fichier que tools/vodka_lieux.py transforme en plans, et que la future page F10
« Benchmark » de l'émulateur écrira de la même façon (format : docs/vodka-lieux-format.md).
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import datetime as dt
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MAP = REPO / "maps" / "camera-map-1.0.2.1-worldfocus.json"
GAME_NAMES = ("vodka.exe", "vodka-relief.exe", "vodka-banc.exe", "larp.exe")
SECTOR_M = 32.0
SCHEMA = "vodka-bench/lieux/1"

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
k32.OpenProcess.restype = wt.HANDLE
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.CloseHandle.argtypes = [wt.HANDLE]
psapi.EnumProcessModulesEx.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p), wt.DWORD, ctypes.POINTER(wt.DWORD), wt.DWORD]
psapi.GetModuleBaseNameW.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.LPWSTR, wt.DWORD]


def game_pid() -> tuple[int, str]:
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace").stdout
    for line in out.splitlines():
        p = [x.strip('"') for x in line.split('","')]
        if len(p) > 1 and p[0].lower() in GAME_NAMES:
            return int(p[1]), p[0]
    raise SystemExit("aucun jeu en marche (vodka.exe, vodka-relief.exe, larp.exe)")


class Proc:
    def __init__(self, pid: int):
        self.h = k32.OpenProcess(0x0410, False, pid)  # QUERY_INFORMATION | VM_READ : lecture seule
        if not self.h:
            raise SystemExit(f"ouverture du processus {pid} refusée ({ctypes.get_last_error()})")

    def read(self, addr: int, n: int) -> bytes | None:
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t(0)
        ok = k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got))
        return buf.raw[: got.value] if ok and got.value == n else None

    def modules(self) -> list[tuple[int, str]]:
        arr = (ctypes.c_void_p * 4096)()
        need = wt.DWORD(0)
        if not psapi.EnumProcessModulesEx(self.h, arr, ctypes.sizeof(arr), ctypes.byref(need), 3):
            return []
        out = []
        for i in range(min(need.value // ctypes.sizeof(ctypes.c_void_p), 4096)):
            name = ctypes.create_unicode_buffer(260)
            psapi.GetModuleBaseNameW(self.h, arr[i], name, 260)
            out.append((int(arr[i] or 0), name.value))
        return out

    def close(self) -> None:
        k32.CloseHandle(self.h)


def read_camera() -> dict:
    m = json.loads(MAP.read_text(encoding="utf-8"))
    pref = int(m["preferred_base"], 16)
    pid, exe = game_pid()
    p = Proc(pid)
    try:
        # l'image du jeu : le module dont les sites d'adresse portent les octets d'origine (ou le correctif
        # du banc, si une mesure tourne)
        probes = [(int(s["va"], 16) - pref, {bytes.fromhex(s["original"]), bytes.fromhex(s["patch"])}) for s in m["sites"] if s.get("va")]
        mods = sorted(p.modules(), key=lambda x: "-image-" not in x[1].lower())
        base = None
        for b, name in mods:
            if all(p.read(b + off, len(next(iter(ok)))) in ok for off, ok in probes):
                base = b
                break
        if base is None:
            raise SystemExit("image du jeu introuvable (pas encore chargée, ou autre version du jeu)")
        frame = p.read(base + int(m["frame"]["va"], 16) - pref, 64)
        fov_raw = p.read(base + int(m["fov_va"], 16) - pref, 4) if m.get("fov_va") else None
    finally:
        p.close()
    if not frame:
        raise SystemExit("caméra illisible")
    f = struct.unpack("<15f", frame[:60])
    sx, sy = struct.unpack("<hh", frame[60:64])
    fwd = f[4:7]
    world = [f[12] + sx * SECTOR_M, f[13] + sy * SECTOR_M, f[14]]
    cap = math.degrees(math.atan2(fwd[1], fwd[0])) % 360.0           # depuis +X, sens trigonométrique (parcours)
    tangage = math.degrees(math.asin(max(-1.0, min(1.0, fwd[2]))))
    fov = struct.unpack("<f", fov_raw)[0] if fov_raw else None
    return {"jeu": exe, "monde_m": [round(x, 3) for x in world], "cap_deg": round(cap, 2), "tangage_deg": round(tangage, 2),
            "fov_deg": round(fov, 2) if fov and 5 < fov < 150 else None, "secteur": [sx, sy],
            "cap_jeu_deg": round(((cap - 90.0 + 180.0) % 360.0) - 180.0, 2)}


def data_file(argv: list[str]) -> Path:
    if "--fichier" in argv:
        return Path(argv[argv.index("--fichier") + 1])
    return Path("D:/vodka-bench/lieux/lieux.json")


def load(f: Path) -> dict:
    if f.is_file():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"schema": SCHEMA, "lieux": []}


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "lire":
        print(json.dumps(read_camera(), ensure_ascii=False, indent=1))
        return 0
    if cmd == "liste":
        for l in load(data_file(argv))["lieux"]:
            print(f"{l['nom']:20s} {l['monde_m']} cap {l['cap_deg']} tangage {l['tangage_deg']} heure {l.get('heure')} meteo {l.get('meteo')}")
        return 0
    if cmd == "enregistrer" and len(argv) > 1:
        nom = argv[1]
        if not nom.replace("-", "").replace("_", "").isalnum():
            print("nom : lettres, chiffres, - et _ seulement")
            return 2
        cam = read_camera()
        heure = argv[argv.index("--heure") + 1] if "--heure" in argv else None
        lieu = {"nom": nom, "monde_m": cam["monde_m"], "cap_deg": cam["cap_deg"], "tangage_deg": cam["tangage_deg"],
                "fov_deg": cam["fov_deg"], "heure": heure, "meteo": None, "de_pres": False,
                "enregistre": dt.datetime.now().isoformat(timespec="seconds"), "par": "tools/vodka_lieu.py"}
        f = data_file(argv)
        d = load(f)
        d["lieux"] = [l for l in d["lieux"] if l["nom"] != nom] + [lieu]
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"lieu « {nom} » enregistré dans {f} : {cam['monde_m']} cap {cam['cap_deg']} tangage {cam['tangage_deg']}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
