# SPDX-License-Identifier: GPL-3.0-or-later
"""Chercher dans la memoire du jeu (vodka.exe) les nombres qui reglent les zones d'ombre du soleil.

Facon Cheat Engine, par script (14/12/2026). Le jeu est lance par vodka-bench (camera et heure
figees) ; quand le banc arrive sur le plan voulu, il est suspendu : la camera reste figee, et l'on
peut photographier la memoire, ecrire des valeurs et capturer l'image du jeu en direct.

  python tools/memoire_ombres.py etat
  python tools/memoire_ombres.py attendre [--fov 67 --apres 16]    (plan swamp-village-wide, puis suspend le banc)
  python tools/memoire_ombres.py photo S1 [--tas]                   (image du titre ; --tas : valeurs du tas)
  python tools/memoire_ombres.py candidats S1 X1 [--stable S1b] [--sortie fichier.json]
  python tools/memoire_ombres.py ecrire candidats.json --facteur 2 [--de 0 --a 100]
  python tools/memoire_ombres.py restaurer
  python tools/memoire_ombres.py capture nom
  python tools/memoire_ombres.py banc suspendre|reprendre
  python tools/memoire_ombres.py fermer                              (ferme le jeu et le banc)
  python tools/memoire_ombres.py loin --echelle 4 [--repartition 0.99]  (ombres plus loin, tant que le jeu tourne)

Trouve le 14/12/2026 (jeu 1.0.2.1, image du titre +0x84dddf4 = 0x1484dddf4 a la base preferee) :
le bloc des reglages des cascades du soleil, 8 flottants [0.96, 0.86, 1.2, 4.0, 0.9, 1.5, 1.2, 7.0].
Le 5e (0,9) multiplie toutes les distances de coupure (3,5 / 11,3 / 40 / 159 m sur swamp-village-wide) ;
le 1er (0,96) est la repartition entre cascades (plus pres de 1 : cascades proches plus serrees,
au-dela de 1 tout casse). Ecrits en direct, le jeu recalcule les cascades en ~1 s et garde la valeur.

Donnees : D:\\vodka-bench\\ombres\\ (variable OMBRES_DIR). Rien n'est ecrit dans le dossier du jeu.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

DATA = Path(os.environ.get("OMBRES_DIR", r"D:\vodka-bench\ombres"))
RESULTATS = Path(os.environ.get("OMBRES_RESULTATS", r"D:\vodka-bench\resultats"))
GAME_EXE = "vodka.exe"
BENCH_EXE = "vodka-bench.exe"

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
ntdll = ctypes.WinDLL("ntdll")
u32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
u32.SetProcessDPIAware()  # coordonnees d'ecran vraies (trois ecrans, mise a l'echelle)

PROCESS_ALL = 0x0010 | 0x0020 | 0x0008 | 0x0400 | 0x0800  # VM_READ VM_WRITE VM_OPERATION QUERY SUSPEND_RESUME
MEM_COMMIT = 0x1000
MEM_IMAGE = 0x1000000
MEM_MAPPED = 0x40000
MEM_PRIVATE = 0x20000
PAGE_NOACCESS = 0x01
PAGE_GUARD = 0x100
WRITABLE = {0x04, 0x08, 0x40, 0x80}  # RW, WRITECOPY, EXECUTE_RW, EXECUTE_WRITECOPY
READABLE = WRITABLE | {0x02, 0x20}


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_uint64), ("AllocationBase", ctypes.c_uint64), ("AllocationProtect", wt.DWORD),
                ("PartitionId", wt.WORD), ("RegionSize", ctypes.c_uint64), ("State", wt.DWORD), ("Protect", wt.DWORD),
                ("Type", wt.DWORD)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", wt.LONG),
                ("dwFlags", wt.DWORD), ("szExeFile", wt.WCHAR * 260)]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD), ("th32ProcessID", wt.DWORD), ("GlblcntUsage", wt.DWORD),
                ("ProccntUsage", wt.DWORD), ("modBaseAddr", ctypes.c_void_p), ("modBaseSize", wt.DWORD), ("hModule", wt.HMODULE),
                ("szModule", wt.WCHAR * 256), ("szExePath", wt.WCHAR * 260)]


k32.OpenProcess.restype = wt.HANDLE
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_uint64, ctypes.POINTER(MBI), ctypes.c_size_t]
k32.VirtualQueryEx.restype = ctypes.c_size_t
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.VirtualProtectEx.argtypes = [wt.HANDLE, ctypes.c_uint64, ctypes.c_size_t, wt.DWORD, ctypes.POINTER(wt.DWORD)]


def pids(name: str) -> list[int]:
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    e = PROCESSENTRY32W()
    e.dwSize = ctypes.sizeof(e)
    out = []
    ok = k32.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        if e.szExeFile.lower() == name.lower():
            out.append(e.th32ProcessID)
        ok = k32.Process32NextW(snap, ctypes.byref(e))
    k32.CloseHandle(snap)
    return out


class Proc:
    def __init__(self, pid: int):
        self.pid = pid
        self.h = k32.OpenProcess(PROCESS_ALL, False, pid)
        if not self.h:
            raise SystemExit(f"OpenProcess {pid}: erreur {ctypes.get_last_error()}")

    def read(self, addr: int, n: int) -> bytes | None:
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, addr, buf, n, ctypes.byref(got)) or got.value != n:
            return None
        return buf.raw

    def write(self, addr: int, data: bytes) -> bool:
        got = ctypes.c_size_t()
        ok = k32.WriteProcessMemory(self.h, addr, data, len(data), ctypes.byref(got))
        if ok and got.value == len(data):
            return True
        old = wt.DWORD()
        if k32.VirtualProtectEx(self.h, addr, len(data), 0x04, ctypes.byref(old)):
            ok = k32.WriteProcessMemory(self.h, addr, data, len(data), ctypes.byref(got))
            k32.VirtualProtectEx(self.h, addr, len(data), old.value, ctypes.byref(old))
            return bool(ok) and got.value == len(data)
        return False

    def regions(self):
        addr = 0
        m = MBI()
        while addr < 0x7FFFFFFFFFFF:
            if not k32.VirtualQueryEx(self.h, addr, ctypes.byref(m), ctypes.sizeof(m)):
                break
            yield m.BaseAddress, m.RegionSize, m.State, m.Protect, m.Type, m.AllocationBase
            addr = m.BaseAddress + m.RegionSize

    def modules(self):
        snap = k32.CreateToolhelp32Snapshot(0x8 | 0x10, self.pid)
        e = MODULEENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        out = []
        ok = k32.Module32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append((e.szModule, e.modBaseAddr or 0, e.modBaseSize))
            ok = k32.Module32NextW(snap, ctypes.byref(e))
        k32.CloseHandle(snap)
        return out


def game() -> Proc:
    p = pids(GAME_EXE)
    if not p:
        raise SystemExit("vodka.exe ne tourne pas")
    return Proc(p[0])


def title_image(pr: Proc) -> tuple[int, int, str]:
    """(base, taille, nom) de l'image du titre (larp-image-*.dll), sinon le plus gros module hors systeme."""
    mods = pr.modules()
    for name, base, size in mods:
        if name.lower().startswith("larp-image"):
            return base, size, name
    for name, base, size in sorted(mods, key=lambda m: -m[2]):
        if "game" in name.lower() and size > 50_000_000:
            return base, size, name
    raise SystemExit("image du titre introuvable : " + ", ".join(f"{n} {s>>20} Mo" for n, _, s in mods if s > 20_000_000))


def sections(pr: Proc, base: int) -> list[dict]:
    hdr = pr.read(base, 0x1000)
    e_lfanew = struct.unpack_from("<I", hdr, 0x3C)[0]
    nsec = struct.unpack_from("<H", hdr, e_lfanew + 6)[0]
    opt = struct.unpack_from("<H", hdr, e_lfanew + 20)[0]
    off = e_lfanew + 24 + opt
    out = []
    for i in range(nsec):
        name, vsize, va, rawsize, _, _, _, _, _, ch = struct.unpack_from("<8sIIIIIIHHI", hdr, off + 40 * i)
        out.append({"name": name.rstrip(b"\0").decode(errors="replace"), "va": va, "vsize": vsize, "ch": ch})
    return out


def jlog(line: str) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "journal-outil.txt", "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + line + "\n")
    print(line, flush=True)


# ------------------------------------------------------------------ etat


def cmd_etat(a):
    g = pids(GAME_EXE)
    b = pids(BENCH_EXE)
    print(f"vodka.exe: {g}  vodka-bench.exe: {b}  larp.exe: {pids('larp.exe')}")
    if not g:
        return
    pr = Proc(g[0])
    base, size, name = title_image(pr)
    print(f"image {name} base {base:#x} taille {size:#x}")
    for s in sections(pr, base):
        print(f"  {s['name']:8s} va {s['va']:#010x} taille {s['vsize']:#010x} ch {s['ch']:#x}")
    tot = {}
    for rb, rs, st, prot, typ, ab in pr.regions():
        if st != MEM_COMMIT or prot & PAGE_GUARD or (prot & 0xFF) not in WRITABLE:
            continue
        k = {MEM_PRIVATE: "prive", MEM_MAPPED: "projete", MEM_IMAGE: "image"}.get(typ, hex(typ))
        tot[k] = tot.get(k, 0) + rs
    print("memoire ecrivable : " + ", ".join(f"{k} {v / 2**30:.2f} Go" for k, v in tot.items()))


# ------------------------------------------------------------------ banc


def suspend(pid: int, on: bool) -> None:
    pr = Proc(pid)
    r = (ntdll.NtSuspendProcess if on else ntdll.NtResumeProcess)(wt.HANDLE(pr.h))
    jlog(f"banc {pid} {'suspendu' if on else 'repris'} (NTSTATUS {r:#x})")


def cmd_banc(a):
    for pid in pids(BENCH_EXE):
        suspend(pid, a.action == "suspendre")


def newest_run() -> Path | None:
    runs = [p for p in RESULTATS.iterdir() if p.is_dir() and p.name[:2] == "20"]
    return max(runs, key=lambda p: p.stat().st_mtime) if runs else None


FOV_OFF = 0x14A02CF90 - 0x140000000  # angle de vue de la camera (carte camera-map-1.0.2.1), depuis la base de l'image


def cmd_attendre(a):
    """Attend que la camera du banc soit sur le plan voulu (reconnu a son angle de vue, 67 deg pour
    swamp-village-wide, seul plan a 67), laisse passer `apres` secondes, puis suspend le banc.
    (markers.jsonl n'est ecrit qu'a la fin du parcours : inutilisable en direct.)"""
    t0 = time.time()
    while time.time() - t0 < a.timeout:
        g = pids(GAME_EXE)
        if g:
            try:
                pr = Proc(g[0])
                base, _, _ = title_image(pr)
                b = pr.read(base + FOV_OFF, 4)
            except SystemExit:
                b = None
            if b and abs(struct.unpack("<f", b)[0] - a.fov) < 0.01:
                jlog(f"angle de vue {a.fov} vu : plan atteint, suspension dans {a.apres:.0f} s")
                time.sleep(a.apres)
                for pid in pids(BENCH_EXE):
                    suspend(pid, True)
                return
        elif time.time() - t0 > 600:
            raise SystemExit("le jeu n'est pas lance")
        time.sleep(0.5)
    raise SystemExit("delai depasse")


# ------------------------------------------------------------------ photo


def is_float_like(arr: np.ndarray) -> np.ndarray:
    a = np.abs(arr)
    return np.isfinite(arr) & (a >= 0.5) & (a <= 20000.0)


def cmd_photo(a):
    pr = game()
    base, size, name = title_image(pr)
    out = DATA / "photos" / a.nom
    out.mkdir(parents=True, exist_ok=True)
    secs = sections(pr, base)
    meta = {"nom": a.nom, "t": time.time(), "pid": pr.pid, "image": name, "base": base, "taille": size, "sections": secs}
    # l'image entiere, page par page (une page illisible reste a zero)
    img = bytearray(size)
    bad = 0
    step = 1 << 20
    for off in range(0, size, step):
        n = min(step, size - off)
        b = pr.read(base + off, n)
        if b is None:
            for p in range(off, off + n, 4096):
                bb = pr.read(base + p, min(4096, off + n - p))
                if bb is None:
                    bad += 1
                else:
                    img[p:p + len(bb)] = bb
        else:
            img[off:off + n] = b
    (out / "image.bin").write_bytes(img)
    meta["pages_illisibles"] = bad
    if a.tas:
        # le tas : adresses des float32 entiers ou demi-entiers, de 0,5 a 20 000 (taille des fichiers raisonnable)
        regs = []
        addrs = []
        vals = []
        for rb, rs, st, prot, typ, ab in pr.regions():
            if st != MEM_COMMIT or prot & PAGE_GUARD or (prot & 0xFF) not in WRITABLE or typ == MEM_IMAGE:
                continue
            if rs > a.max_region << 20:
                regs.append([rb, rs, typ, "trop gros, saute"])
                continue
            regs.append([rb, rs, typ, ""])
            for off in range(0, rs, 64 << 20):
                n = min(64 << 20, rs - off)
                b = pr.read(rb + off, n)
                if b is None:
                    continue
                f = np.frombuffer(b, dtype=np.float32)
                m = is_float_like(f)
                if a.ronds:
                    m &= (f * 2 == np.round(f * 2))
                idx = np.nonzero(m)[0]
                addrs.append((rb + off + idx.astype(np.uint64) * 4).astype(np.uint64))
                vals.append(f[idx].copy())
        A = np.concatenate(addrs) if addrs else np.zeros(0, np.uint64)
        V = np.concatenate(vals) if vals else np.zeros(0, np.float32)
        np.savez(out / "tas.npz", a=A, v=V)
        meta["tas_regions"] = regs
        meta["tas_valeurs"] = int(len(A))
    (out / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    jlog(f"photo {a.nom}: image {size >> 20} Mo ({bad} pages illisibles)" + (f", tas {meta['tas_valeurs']} valeurs" if a.tas else ""))


# ------------------------------------------------------------------ candidats


def load_img(nom: str):
    d = DATA / "photos" / nom
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    return meta, np.fromfile(d / "image.bin", dtype=np.uint8)


def data_ranges(meta) -> list[tuple[int, int, str]]:
    out = []
    for s in meta["sections"]:
        exe = s["ch"] & 0x20000000
        if exe or s["name"] in (".reloc", ".pdata"):
            continue
        out.append((s["va"], s["va"] + s["vsize"], s["name"]))
    return out


def cmd_candidats(a):
    mS, iS = load_img(a.s)
    mX, iX = load_img(a.x)
    n = min(len(iS), len(iX)) // 4 * 4
    fS = iS[:n].view(np.float32)
    fX = iX[:n].view(np.float32)
    keep = np.zeros(len(fS), bool)
    for lo, hi, nm in data_ranges(mS):
        keep[lo // 4:hi // 4] = True
    diff = (iS[:n].view(np.uint32) != iX[:n].view(np.uint32))
    like = is_float_like(fS) & is_float_like(fX)
    m = keep & diff & like
    # pas la moitie basse d'un pointeur (mot haut de 0x1 a 0x7fff dans S ou X, a l'alignement de 8)
    def ptr_low(img):
        u = img[:n // 8 * 8].view(np.uint32)
        hi = u[1::2]
        isp = (hi >= 1) & (hi <= 0x7FFF)
        out = np.zeros(n // 4, bool)
        out[0:len(isp) * 2:2] = isp
        out[1:len(isp) * 2:2] = isp
        return out
    m &= ~ptr_low(iS) & ~ptr_low(iX)
    stats = {"differents_S_X_dans_donnees": int((keep & diff).sum()), "dont_distances": int(m.sum())}
    if a.stable:
        for nom in a.stable:
            _, iS2 = load_img(nom)
            same = iS[:n].view(np.uint32) == iS2[:n].view(np.uint32)
            m &= same
        stats["stables_entre_photos_S"] = int(m.sum())
    # ratio entre S et X : les deux positifs et un rapport < 100 (pas un compteur ni un pointeur)
    r = np.where(m)[0]
    vs = fS[r]
    vx = fX[r]
    ok = (np.sign(vs) == np.sign(vx)) & (np.abs(vs / vx) < 50) & (np.abs(vx / vs) < 50)
    r = r[ok]
    stats["meme_signe_rapport_lt_50"] = int(len(r))
    secs = data_ranges(mS)
    cands = []
    for i in r:
        off = int(i) * 4
        sec = next((nm for lo, hi, nm in secs if lo <= off < hi), "?")
        cands.append({"off": off, "sec": sec, "S": float(fS[i]), "X": float(fX[i])})
    out = Path(a.sortie) if a.sortie else DATA / f"candidats-{a.s}-{a.x}.json"
    out.write_text(json.dumps({"famille": "A: differents S/X, image du titre", "stats": stats, "candidats": cands}, indent=0), encoding="utf-8")
    jlog(f"candidats {a.s}/{a.x}: {stats} -> {out}")
    for c in cands[: a.montrer]:
        print(f"  {c['sec']:6s} +{c['off']:#010x}  S {c['S']:.4f}  X {c['X']:.4f}")


def cmd_valeurs(a):
    """Famille B : offsets de l'image (sections de donnees) qui valent une des valeurs donnees (a 1e-3 pres)."""
    meta, img = load_img(a.s)
    n = len(img) // 4 * 4
    f = img[:n].view(np.float32)
    keep = np.zeros(len(f), bool)
    secs = data_ranges(meta)
    for lo, hi, nm in secs:
        if a.sections and nm not in a.sections:
            continue
        keep[lo // 4:hi // 4] = True
    m = np.zeros(len(f), bool)
    for v in a.valeurs:
        m |= np.abs(f - v) <= max(1e-3, abs(v) * a.tol)
    m &= keep
    if a.stable:
        for nom in a.stable:
            _, i2 = load_img(nom)
            m &= img[:n].view(np.uint32) == i2[:n].view(np.uint32)
    r = np.where(m)[0]
    cands = []
    for i in r:
        off = int(i) * 4
        sec = next((nm for lo, hi, nm in secs if lo <= off < hi), "?")
        cands.append({"off": off, "sec": sec, "S": float(f[i])})
    out = Path(a.sortie)
    out.write_text(json.dumps({"famille": "B: valeurs " + ",".join(map(str, a.valeurs)), "candidats": cands}, indent=0), encoding="utf-8")
    from collections import Counter
    jlog(f"valeurs {a.valeurs} dans {a.s}: {len(cands)} -> {out} ; par section {dict(Counter(c['sec'] for c in cands))}")


# ------------------------------------------------------------------ ecrire / restaurer

ETAT = "ecrit-en-cours.json"


def cmd_ecrire(a):
    pr = game()
    base, size, _ = title_image(pr)
    cl = json.loads(Path(a.fichier).read_text(encoding="utf-8"))["candidats"]
    if a.indices:
        sel = [cl[int(i)] for i in a.indices.split(",")]
    else:
        sel = cl[a.de:a.a if a.a is not None else len(cl)]
    etat_p = DATA / ETAT
    deja = json.loads(etat_p.read_text(encoding="utf-8")) if etat_p.is_file() else []
    faits = 0
    changes = 0
    for c in sel:
        addr = c["addr"] if "addr" in c else base + c["off"]
        cur = pr.read(addr, 4)
        if cur is None:
            continue
        v = struct.unpack("<f", cur)[0]
        ref = c.get("S")
        if a.verifier and ref is not None and abs(v - ref) > max(1e-4, abs(ref) * 1e-5):
            changes += 1
            continue
        nv = v * a.facteur if a.mode == "facteur" else a.facteur
        if pr.write(addr, struct.pack("<f", nv)):
            deja.append({"addr": addr, "orig": cur.hex(), "off": c.get("off")})
            faits += 1
    etat_p.write_text(json.dumps(deja), encoding="utf-8")
    jlog(f"ecrire {Path(a.fichier).name} [{a.de}:{a.a}] {a.indices or ''} x{a.facteur}: {faits} ecrits, {changes} sautes (valeur changee depuis la photo), {len(deja)} en cours")


def cmd_restaurer(a):
    etat_p = DATA / ETAT
    if not etat_p.is_file():
        print("rien a restaurer")
        return
    deja = json.loads(etat_p.read_text(encoding="utf-8"))
    pids_ = pids(GAME_EXE)
    if not pids_:
        etat_p.unlink()
        print("jeu ferme : etat efface")
        return
    pr = Proc(pids_[0])
    ok = 0
    for e in reversed(deja):
        if pr.write(e["addr"], bytes.fromhex(e["orig"])):
            ok += 1
    etat_p.unlink()
    jlog(f"restaurer: {ok}/{len(deja)}")


# ------------------------------------------------------------------ capture


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


def game_window(pid: int) -> int | None:
    found = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(h, l):
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(h):
            r = RECT()
            u32.GetClientRect(h, ctypes.byref(r))
            t = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(h, t, 256)
            # la fenetre du jeu a un titre ; vodka.exe ouvre aussi un fond noir sans titre, plein ecran
            found.append((bool(t.value), r.right * r.bottom, h))
        return True

    u32.EnumWindows(WNDENUMPROC(cb), 0)
    return max(found)[2] if found else None


def grab(pid: int):
    from PIL import Image, ImageGrab
    h = game_window(pid)
    if not h:
        raise SystemExit("fenetre du jeu introuvable")
    r = RECT()
    u32.GetClientRect(h, ctypes.byref(r))
    w, hh = r.right, r.bottom
    # PrintWindow (PW_RENDERFULLCONTENT) d'abord : marche fenetre couverte
    hdc = u32.GetDC(h)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, hh)
    gdi32.SelectObject(mdc, bmp)
    ok = u32.PrintWindow(h, mdc, 3)
    img = None
    if ok:
        class BMIH(ctypes.Structure):
            _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD), ("biBitCount", wt.WORD),
                        ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD), ("a", wt.LONG), ("b", wt.LONG), ("c", wt.DWORD), ("d", wt.DWORD)]
        bi = BMIH(ctypes.sizeof(BMIH), w, -hh, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * hh * 4)
        gdi32.GetDIBits(mdc, bmp, 0, hh, buf, ctypes.byref(bi), 0)
        img = Image.frombuffer("RGBA", (w, hh), buf.raw, "raw", "BGRA", 0, 1).convert("RGB")
        if np.asarray(img).mean() < 2:
            img = None
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    u32.ReleaseDC(h, hdc)
    how = "PrintWindow"
    if img is None:
        u32.ShowWindow(h, 9)
        u32.SetForegroundWindow(h)
        time.sleep(0.5)
        pt = wt.POINT(0, 0)
        u32.ClientToScreen(h, ctypes.byref(pt))
        img = ImageGrab.grab(bbox=(pt.x, pt.y, pt.x + w, pt.y + hh), all_screens=True)
        how = "ecran"
    return img, how


def cmd_capture(a):
    g = pids(GAME_EXE)
    if not g:
        raise SystemExit("vodka.exe ne tourne pas")
    time.sleep(a.attente)
    img, how = grab(g[0])
    out = DATA / "captures" / f"{time.strftime('%H%M%S')}-{a.nom}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    jlog(f"capture {out} ({img.size[0]}x{img.size[1]}, {how})")


# ------------------------------------------------------------------ fermer


def cmd_fermer(a):
    for pid in pids(BENCH_EXE):
        suspend(pid, False)
    for name in (BENCH_EXE, GAME_EXE):
        for pid in pids(name):
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    time.sleep(2)
    p = DATA / ETAT
    if p.is_file():
        p.unlink()
    jlog(f"fermer: vodka.exe {pids(GAME_EXE)} vodka-bench.exe {pids(BENCH_EXE)}")


# ------------------------------------------------------------------ loin

# Les 8 flottants du bloc des reglages des cascades (jeu 1.0.2.1), reperes par leur valeur : rien
# n'est ecrit si le motif n'est pas trouve une seule fois dans .data.
MOTIF_CASCADES = struct.pack("<8f", 0.96, 0.86, 1.2, 4.0, 0.9, 1.5, 1.2, 7.0)
ECHELLE_OFF = 16      # 0,9 : facteur de toutes les distances de coupure
REPARTITION_OFF = 0   # 0,96 : repartition (log/lineaire) entre cascades


def find_motif(pr: Proc, base: int, motif: bytes) -> list[int]:
    hits = []
    for s in sections(pr, base):
        if s["name"] != ".data":
            continue
        step = 16 << 20
        for off in range(0, s["vsize"], step):
            n = min(step + len(motif), s["vsize"] - off)
            b = pr.read(base + s["va"] + off, n)
            if b is None:
                continue
            i = b.find(motif)
            while i >= 0:
                if i < step:
                    hits.append(base + s["va"] + off + i)
                i = b.find(motif, i + 4)
    return hits


def cmd_loin(a):
    """Attend le jeu, trouve le bloc des reglages des cascades et l'ecrit ; le reecrit s'il est remis."""
    k = 0.9 * a.echelle
    jlog(f"loin : echelle des cascades 0,9 x {a.echelle} = {k:.3f}" + (f", repartition {a.repartition}" if a.repartition else ""))
    addr = None
    pid = None
    while True:
        g = pids(GAME_EXE)
        if not g:
            if pid is not None:
                jlog("loin : jeu ferme, fin")
                return
            time.sleep(2)
            continue
        if g[0] != pid:
            pid, addr = g[0], None
        try:
            pr = Proc(pid)
            if addr is None:
                base, _, _ = title_image(pr)
                hits = find_motif(pr, base, MOTIF_CASCADES)
                if len(hits) == 1:
                    addr = hits[0]
                    jlog(f"loin : bloc trouve a l'image +{addr - base:#x}")
                elif len(hits) > 1:
                    jlog(f"loin : motif trouve {len(hits)} fois, rien ecrit")
                    return
            if addr is not None:
                cur = struct.unpack("<f", pr.read(addr + ECHELLE_OFF, 4))[0]
                if abs(cur - k) > 1e-4:
                    pr.write(addr + ECHELLE_OFF, struct.pack("<f", k))
                    if a.repartition:
                        pr.write(addr + REPARTITION_OFF, struct.pack("<f", a.repartition))
                    jlog(f"loin : ecrit (valeur trouvee {cur:.3f})")
                if a.une_fois:
                    return
        except SystemExit:
            pass
        time.sleep(a.periode)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("etat").set_defaults(f=cmd_etat)
    p = sp.add_parser("banc"); p.add_argument("action", choices=["suspendre", "reprendre"]); p.set_defaults(f=cmd_banc)
    p = sp.add_parser("attendre"); p.add_argument("--fov", type=float, default=67.0); p.add_argument("--apres", type=float, default=16.0)
    p.add_argument("--timeout", type=float, default=3600); p.set_defaults(f=cmd_attendre)
    p = sp.add_parser("photo"); p.add_argument("nom"); p.add_argument("--tas", action="store_true")
    p.add_argument("--ronds", action="store_true", help="tas : seulement les multiples de 0,5")
    p.add_argument("--max-region", type=int, default=2048, help="Mo"); p.set_defaults(f=cmd_photo)
    p = sp.add_parser("candidats"); p.add_argument("s"); p.add_argument("x"); p.add_argument("--stable", nargs="*")
    p.add_argument("--sortie"); p.add_argument("--montrer", type=int, default=40); p.set_defaults(f=cmd_candidats)
    p = sp.add_parser("valeurs"); p.add_argument("s"); p.add_argument("valeurs", type=float, nargs="+"); p.add_argument("--sortie", required=True)
    p.add_argument("--tol", type=float, default=0.0); p.add_argument("--sections", nargs="*"); p.add_argument("--stable", nargs="*")
    p.set_defaults(f=cmd_valeurs)
    p = sp.add_parser("ecrire"); p.add_argument("fichier"); p.add_argument("--facteur", type=float, default=2.0)
    p.add_argument("--mode", choices=["facteur", "valeur"], default="facteur")
    p.add_argument("--de", type=int, default=0); p.add_argument("--a", type=int); p.add_argument("--indices")
    p.add_argument("--verifier", action="store_true", default=True); p.set_defaults(f=cmd_ecrire)
    sp.add_parser("restaurer").set_defaults(f=cmd_restaurer)
    p = sp.add_parser("capture"); p.add_argument("nom"); p.add_argument("--attente", type=float, default=0.0); p.set_defaults(f=cmd_capture)
    sp.add_parser("fermer").set_defaults(f=cmd_fermer)
    p = sp.add_parser("loin"); p.add_argument("--echelle", type=float, default=2.0); p.add_argument("--repartition", type=float)
    p.add_argument("--periode", type=float, default=5.0); p.add_argument("--une-fois", action="store_true"); p.set_defaults(f=cmd_loin)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
