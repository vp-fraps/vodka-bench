# SPDX-License-Identifier: GPL-3.0-or-later
"""vodka-bench: the HTML report of a series, always in the same form.

    python tools/vodka_series.py <series.json> --rapport

Writes <series folder>/rapport.html and its pictures in <series folder>/img/ (relative paths: the
folder can be moved or zipped whole). Read from series.json and passes-json/; nothing is measured.

1. Introduction: date, passes, the base (switches, game settings), then one table of everything
   tested: name, switch, what it does (docs/reglages-a-essayer.md, or "description" in the series
   file), the result in a word and the gap in %.
2. One section per notable setting: a table per shot, the base being every pass of the base and of
   the controls (configurations with no switch of their own), with its min-max range.
3. Pictures: the page is text only. In each section a button opens a full-screen viewer (the
   model report of 14/12/2026): the picture fills the screen; shot tabs top left; a two-position
   switch in the middle for the version shown, with a badge of the same colour on the picture
   (space bar or a click swaps them in the same place); tools on the right (x2.5 magnifier that
   follows the mouse, full screen, close); a help line with the keys. Pictures are preloaded.
4. Limits: stills, noise, traffic and weather not held, the game settings used.

Python 3.11+ standard library only.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import shutil
import statistics
from pathlib import Path

SHOT_NAMES = {
    "kitchen-dolly": "Cuisine (la caméra avance)",
    "house-yard-wide": "Cour, vue large fixe",
    "busy-road-overhead": "Route vue d'en haut (fixe)",
    "busy-road-streaming": "Route en roulant",
    "flyover-m1-m10": "Survol de nuit vers la ville",
    "city-road-streaming": "Rue en ville en roulant",
    "city-centre-intersection": "Carrefour du centre (fixe)",
    "city-night-aerial": "Centre de nuit vu d'en haut (fixe)",
    "swamp-aerial": "Marais vu d'en haut (fixe)",
    "swamp-village-wide": "Marais, vue large fixe",
    # vodka-bench v2 : les lieux (paths/vodka-lieux.json, vodka-complet.json)
    "maison-pres": "Dessous de la maison, de près",
    "aeroport": "Aéroport",
    "route": "Route (lieu du trainer)",
    "lac": "Lac",
    "lac-rive-pres": "Rive du lac, de près",
    "lac-survol": "Survol du lac (caméra qui file)",
    "foret": "Forêt",
    "foret-sol-pres": "Sol de la forêt, de près",
    "foret-traversee": "Traversée de la forêt (caméra qui file)",
    "montagne": "Montagne",
    "mer": "Mer",
    "cote-survol": "Survol de la côte (caméra qui file)",
    "boite": "Boîte de nuit, dehors",
    "boite-dedans": "Boîte de nuit, dedans",
    "ville": "Ville de jour",
    "ville-nuit": "Ville de nuit",
}
SHORT_NAMES = {
    "kitchen-dolly": "Cuisine", "house-yard-wide": "Cour", "busy-road-overhead": "Route d'en haut",
    "busy-road-streaming": "Route", "flyover-m1-m10": "Survol", "city-road-streaming": "Rue en ville",
    "city-centre-intersection": "Carrefour", "city-night-aerial": "Centre de nuit", "swamp-aerial": "Marais d'en haut",
    "swamp-village-wide": "Marais",
    "maison-pres": "Maison de près", "aeroport": "Aéroport", "route": "Route (lieu)", "lac": "Lac", "lac-rive-pres": "Rive",
    "lac-survol": "Survol du lac", "foret": "Forêt", "foret-sol-pres": "Sol de forêt", "foret-traversee": "Traversée forêt",
    "montagne": "Montagne", "mer": "Mer", "cote-survol": "Survol côte", "boite": "Boîte", "boite-dedans": "Boîte dedans",
    "ville": "Ville", "ville-nuit": "Ville de nuit",
}
THRESHOLD_PCT = 3.0   # README: only gaps over 3 % on two passes or more are believed


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def fr(x: float | None, nd: int = 1) -> str:
    if x is None:
        return "—"
    return f"{x:.{nd}f}".replace(".", ",").replace("-", "−")


def pct(x: float | None, nd: int = 1) -> str:
    if x is None:
        return "—"
    s = f"{x:+.{nd}f}".replace(".", ",").replace("-", "−")
    return f"{s} %"


# ------------------------------------------------------------------ inputs

def doc_effects(repo: Path) -> dict[str, str]:
    """`LARP_X` -> the first sentence of its effect in docs/reglages-a-essayer.md."""
    out = {}
    p = repo / "docs" / "reglages-a-essayer.md"
    if not p.is_file():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `LARP_"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        names = re.findall(r"`(LARP_[A-Z0-9_]+)`", cells[0])
        eff = re.sub(r"[`*]", "", cells[-1])
        eff = re.split(r"(?<=[.!?])\s", eff, maxsplit=1)[0].strip()
        for n in names:
            out.setdefault(n, eff)
    return out


def shot_meta(repo: Path, path_id: str = "standard") -> dict[str, dict]:
    """The shots of the series' path (paths/<scenario>.json; the standard one by default)."""
    for pid in (path_id, "standard"):
        try:
            d = json.loads((repo / "paths" / f"{pid}.json").read_text(encoding="utf-8"))
            return {x["id"]: x for x in d["shots"]}
        except Exception:
            continue
    return {}


def load(out_root: Path) -> tuple[dict, dict[str, list[dict]]]:
    series = json.loads((out_root / "series.json").read_text(encoding="utf-8"))
    passes: dict[str, list[dict]] = {}
    for f in sorted((out_root / "passes-json").glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("warmup"):
            continue
        r["_label"] = f.stem
        passes.setdefault(r.get("config") or f.stem.split("-", 1)[-1], []).append(r)
    return series, passes


def shot_fps(p: dict) -> dict[str, float]:
    return {s["shot"]: s["frames"]["fps_mean"] for s in p.get("shots", []) if (s.get("frames") or {}).get("fps_mean")}


def pass_fps(p: dict) -> float | None:
    return (p.get("frames") or {}).get("fps_mean")


def ecart_of(p: dict) -> dict:
    e = p.get("ecart_image_base")
    if e is not None:
        return e
    q = p.get("quality") or {}
    if q.get("reference"):
        return {"reference": True}
    return {"ssim": q.get("ssim_mean"), "ecart": round(1 - q["ssim_mean"], 4) if q.get("ssim_mean") is not None else None}


# ------------------------------------------------------------------ judgement

def judge(base: list[dict], cand: list[dict], control: bool) -> tuple[str, float | None, dict]:
    """(word, gap in % of the mean fps, details) of `cand` against `base` (valid passes)."""
    bf = [pass_fps(p) for p in base if p.get("valid") and pass_fps(p)]
    cf = [pass_fps(p) for p in cand if p.get("valid") and pass_fps(p)]
    if not bf or not cf:
        return "Non mesuré", None, {}
    mb, mc = statistics.mean(bf), statistics.mean(cf)
    d = 100 * (mc - mb) / mb
    spread = max((max(bf) - min(bf)) if len(bf) > 1 else 0, (max(cf) - min(cf)) if len(cf) > 1 else 0)
    floor = max(spread, 0.01 * mb)
    # per shot, all in the same direction?
    bs, cs = per_shot(base), per_shot(cand)
    ratios = [statistics.mean(cs[k]) / statistics.mean(bs[k]) for k in bs if k in cs and bs[k] and cs[k]]
    same = bool(ratios) and (all(r > 1 for r in ratios) or all(r < 1 for r in ratios))
    above = [k for k in bs if k in cs and cs[k] and min(cs[k]) > max(bs[k])]
    below = [k for k in bs if k in cs and cs[k] and max(cs[k]) < min(bs[k])]
    real = abs(mc - mb) > floor and len(bf) + len(cf) >= 3 and (same or abs(mc - mb) > 2 * floor)
    if control:
        word = "Pareil que la base" if not real or abs(d) < THRESHOLD_PCT else "Dérive"
    elif real and d >= THRESHOLD_PCT:
        word = "Gain réel"
    elif real and d < 0 or (d <= -1 and len(below) >= max(1, len(ratios) // 2)):
        word = "Perte"
    elif (real and d > 0) or (d >= 1 and len(above) >= max(1, len(ratios) // 2)):
        word = "Petit gain"
    else:
        word = "Rien"
    return word, d, {"base_fps": mb, "fps": mc, "noise_floor_pct": 100 * floor / mb, "same_direction": same,
                     "shots_above": above, "shots_below": below}


def per_shot(passes: list[dict]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for p in passes:
        if not p.get("valid"):
            continue
        for k, v in shot_fps(p).items():
            out.setdefault(k, []).append(v)
    return out


# ------------------------------------------------------------------ pictures

def still_pair(ref_run: Path, run: Path, shot: str) -> tuple[Path, Path, bool] | None:
    """The first still of `shot` in both runs: full size when both have it, else the reduced ones."""
    for sub, full in (("stills-full", True), ("stills", False)):
        a, b = ref_run / "data" / sub / f"{shot}-0.jpg", run / "data" / sub / f"{shot}-0.jpg"
        if a.is_file() and b.is_file():
            return a, b, full
    return None


DRAWS_ALERT_PCT = 10.0


def thousands(n: float) -> str:
    return f"{round(n):,}".replace(",", "\u202f")


def scene_alerts(scene: dict) -> list[str]:
    """The shots whose draws a frame differ from the base's by more than DRAWS_ALERT_PCT, in words."""
    out = []
    for k, v in (scene.get("per_shot") or {}).items():
        if abs(v.get("ecart_pct") or 0) > DRAWS_ALERT_PCT:
            out.append(f"{SHOT_NAMES.get(k, k)} : {pct(v['ecart_pct'])} d'objets dessinés ({thousands(v['config'])} contre {thousands(v['base'])} par image)")
    return out


def safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", s)


# ------------------------------------------------------------------ the page

CSS = r"""
  body { font: 16px/1.5 system-ui, "Segoe UI", sans-serif; max-width: 1320px; margin: 24px auto; padding: 0 16px; color: #222; background: #fafafa; }
  h1 { font-size: 26px; margin-bottom: 4px; }
  h2 { font-size: 21px; margin-top: 40px; border-bottom: 2px solid #ddd; padding-bottom: 4px; }
  h3 { font-size: 17px; margin: 22px 0 6px; }
  .sous { color: #666; margin-top: 0; }
  table { border-collapse: collapse; margin: 8px 0 4px; font-size: 15px; }
  th, td { border: 1px solid #ccc; padding: 4px 10px; text-align: right; vertical-align: top; }
  th:first-child, td:first-child, td.g { text-align: left; }
  th { background: #eee; }
  code { font-size: 13px; background: #eee; padding: 0 3px; border-radius: 3px; }
  .plus { color: #0a6b2a; font-weight: 600; }
  .petit { color: #3d7a4f; }
  .rien { color: #888; }
  .moins { color: #a32020; font-weight: 600; }
  .note { background: #fff6dc; border-left: 4px solid #e0b040; padding: 8px 12px; margin: 12px 0; }
  .bilan { background: #e9f4ec; border-left: 4px solid #2e8b57; padding: 8px 12px; margin: 12px 0; }
  /* bouton « images » dans le texte */
  .voir { font: inherit; font-size: 15px; padding: 6px 14px; margin: 6px 0 4px; border: 1px solid #2b5fa8; border-radius: 5px; background: #fff; color: #2b5fa8; cursor: pointer; }
  .voir:hover { background: #2b5fa8; color: #fff; }
  /* visionneuse plein écran */
  #vis { display: none; position: fixed; inset: 0; background: #0c0c0c; color: #eee; z-index: 10; flex-direction: column; font-size: 15px; }
  #vis.ouvert { display: flex; }
  #vis .haut { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 16px; padding: 8px 16px; background: #1b1b1b; border-bottom: 1px solid #333; }
  #vis .gauche { display: flex; align-items: center; gap: 14px; min-width: 0; }
  #vis .droite { display: flex; justify-content: flex-end; gap: 8px; }
  #vis .titre { font-weight: 700; font-size: 16px; white-space: nowrap; }
  /* plans : onglets soulignés */
  #vis .plans { display: flex; gap: 2px; }
  #vis .plans .lib { color: #999; margin-right: 6px; }
  #vis .plans button { font: inherit; background: none; border: none; color: #bbb; padding: 6px 10px; cursor: pointer; border-bottom: 3px solid transparent; }
  #vis .plans button:hover { color: #fff; }
  #vis .plans button.actif { color: #fff; border-bottom-color: #e0b040; font-weight: 600; }
  /* version affichée : interrupteur à deux positions, au centre */
  #vis .ab { display: flex; border: 2px solid #555; border-radius: 22px; overflow: hidden; }
  #vis .ab button { font: inherit; font-weight: 600; border: none; padding: 7px 18px; cursor: pointer; background: #262626; color: #aaa; }
  #vis .ab button.actif.a { background: #e8e8e8; color: #111; }
  #vis .ab button.actif.b { background: #2b7de9; color: #fff; }
  /* outils, à droite */
  #vis .outil { font: inherit; font-size: 14px; padding: 5px 12px; border: 1px solid #555; border-radius: 5px; background: #262626; color: #ddd; cursor: pointer; }
  #vis .outil.actif { background: #e0b040; color: #111; border-color: #e0b040; }
  #vis .fermer { background: #5a1f1f; border-color: #7a2a2a; }
  /* image : tout l'espace, loupe qui suit la souris */
  #vis .scene { flex: 1; position: relative; overflow: hidden; min-height: 0; }
  #vis .scene img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; cursor: pointer; transition: transform .08s; }
  #vis .scene.loupe img { transform: scale(2.5); cursor: crosshair; }
  #vis .badge { position: absolute; top: 14px; left: 50%; transform: translateX(-50%); font-weight: 700; font-size: 20px; padding: 4px 16px; border-radius: 20px; pointer-events: none; box-shadow: 0 2px 8px #0008; }
  #vis .badge.a { background: #e8e8e8; color: #111; }
  #vis .badge.b { background: #2b7de9; color: #fff; }
  #vis .note { position: absolute; bottom: 12px; left: 50%; transform: translateX(-50%); font-size: 13px; background: #000a; padding: 2px 10px; border-radius: 4px; pointer-events: none; }
  #vis .bas { padding: 5px 16px; font-size: 13px; color: #999; background: #1b1b1b; border-top: 1px solid #333; text-align: center; }
  #vis kbd { background: #333; border: 1px solid #555; border-radius: 3px; padding: 0 5px; font-size: 12px; color: #eee; }
"""

# the full-screen viewer, copied from the model report of 14/12/2026 (second version, tested in
# Chrome): markup and script; only the comparisons are generated
VIEWER = r"""<div id="vis">
  <div class="haut">
    <div class="gauche"><span class="titre"></span><div class="plans"><span class="lib">Plan :</span></div></div>
    <div class="ab"><button class="a"></button><button class="b"></button></div>
    <div class="droite">
      <button class="outil loupebtn" title="Loupe qui suit la souris">🔍 Loupe</button>
      <button class="outil pleinbtn" title="Cacher le navigateur">⛶ Plein écran</button>
      <button class="outil fermer">✕ Fermer</button>
    </div>
  </div>
  <div class="scene"><img alt=""><span class="badge"></span><span class="note"></span></div>
  <div class="bas"><kbd>Espace</kbd> ou clic sur l'image : changer de version, au même endroit &nbsp;·&nbsp; <kbd>←</kbd> <kbd>→</kbd> : plan &nbsp;·&nbsp; <kbd>L</kbd> : loupe (bouger la souris pour regarder) &nbsp;·&nbsp; <kbd>F</kbd> : plein écran &nbsp;·&nbsp; <kbd>Échap</kbd> : fermer</div>
</div>"""

JS = r"""
// Le texte reste seul ; chaque bouton « Voir les images » ouvre cette visionneuse :
// l'image occupe tout l'écran ; en haut à gauche le plan (onglets), au centre la version affichée
// (interrupteur A/B, aussi par la barre d'espace), à droite les outils (loupe, plein écran, fermer).
const comparaisons = __COMPARAISONS__;
const vis = document.getElementById("vis"), scene = vis.querySelector(".scene"), img = scene.querySelector("img");
const badge = scene.querySelector(".badge"), note = scene.querySelector(".note"), plansEl = vis.querySelector(".plans");
const btnA = vis.querySelector(".ab .a"), btnB = vis.querySelector(".ab .b"), loupeBtn = vis.querySelector(".loupebtn");
let comp = null, plan = 0, cote = "a";
function montrer() {
  const p = comp.plans[plan];
  img.src = p[cote];
  badge.textContent = comp[cote]; badge.className = "badge " + cote;
  btnA.classList.toggle("actif", cote === "a"); btnB.classList.toggle("actif", cote === "b");
  note.textContent = p.note || ""; note.style.display = p.note ? "" : "none";
  plansEl.querySelectorAll("button").forEach((b, i) => b.classList.toggle("actif", i === plan));
}
function ouvrir(id) {
  comp = comparaisons[id]; plan = 0; cote = "a";
  vis.querySelector(".titre").textContent = comp.titre;
  btnA.textContent = comp.a; btnB.textContent = comp.b;
  plansEl.querySelectorAll("button").forEach(b => b.remove());
  comp.plans.forEach((p, i) => {
    const b = document.createElement("button"); b.textContent = p.nom;
    b.onclick = () => { plan = i; montrer(); };
    plansEl.appendChild(b);
    new Image().src = p.a; new Image().src = p.b; // préchargées : la bascule est instantanée
  });
  vis.classList.add("ouvert"); document.body.style.overflow = "hidden"; montrer();
}
function fermer() {
  if (document.fullscreenElement) document.exitFullscreen();
  vis.classList.remove("ouvert"); scene.classList.remove("loupe"); loupeBtn.classList.remove("actif");
  document.body.style.overflow = ""; comp = null;
}
function basculer() { cote = cote === "a" ? "b" : "a"; montrer(); }
function loupe() { const on = scene.classList.toggle("loupe"); loupeBtn.classList.toggle("actif", on); if (!on) img.style.transformOrigin = ""; }
function pleinEcran() { if (document.fullscreenElement) document.exitFullscreen(); else vis.requestFullscreen(); }
// la loupe grossit l'endroit sous la souris
scene.addEventListener("mousemove", (e) => {
  if (!scene.classList.contains("loupe")) return;
  const r = scene.getBoundingClientRect();
  img.style.transformOrigin = `${(100 * (e.clientX - r.left) / r.width).toFixed(1)}% ${(100 * (e.clientY - r.top) / r.height).toFixed(1)}%`;
});
document.querySelectorAll(".voir").forEach(b => b.onclick = () => ouvrir(b.dataset.comp));
btnA.onclick = () => { cote = "a"; montrer(); };
btnB.onclick = () => { cote = "b"; montrer(); };
img.onclick = basculer;
loupeBtn.onclick = loupe;
vis.querySelector(".pleinbtn").onclick = pleinEcran;
vis.querySelector(".fermer").onclick = fermer;
document.addEventListener("keydown", (e) => {
  if (!comp) return;
  if (e.code === "Space") { e.preventDefault(); basculer(); }
  else if (e.key === "Escape" && !document.fullscreenElement) fermer();
  else if (e.key === "ArrowRight") { plan = (plan + 1) % comp.plans.length; montrer(); }
  else if (e.key === "ArrowLeft") { plan = (plan - 1 + comp.plans.length) % comp.plans.length; montrer(); }
  else if (e.key === "l" || e.key === "L") loupe();
  else if (e.key === "f" || e.key === "F") pleinEcran();
});
"""


def shot_stat(passes: list[dict], key: str) -> dict[str, list[float]]:
    """Per shot, `frames[key]` of each valid pass."""
    out: dict[str, list[float]] = {}
    for p in passes:
        if not p.get("valid"):
            continue
        for s in p.get("shots", []):
            v = (s.get("frames") or {}).get(key)
            if v is not None:
                out.setdefault(s["shot"], []).append(v)
    return out


def group_fps(passes: list[dict], shots: list[str]) -> list[float]:
    """Each valid pass's mean of the per-shot img/s over `shots` (the passes that have them all)."""
    out = []
    for p in passes:
        if not p.get("valid"):
            continue
        f = shot_fps(p)
        if shots and all(s in f for s in shots):
            out.append(statistics.mean(f[s] for s in shots))
    return out


def gap_cell(ref: list[float], cand: list[float]) -> str:
    """A cell of the per-view table: the gap of the candidate's mean to the reference mean, and the
    candidate's passes (min-max); green above every reference pass, red below every one."""
    if not ref or not cand:
        return "<td class='rien'>—</td>"
    mr, mc = statistics.mean(ref), statistics.mean(cand)
    d = 100 * (mc - mr) / mr
    cls = "plus" if min(cand) > max(ref) else "moins" if max(cand) < min(ref) else "rien"
    rng = f"{fr(min(cand))}–{fr(max(cand))}" if len(cand) > 1 else fr(cand[0])
    return f"<td class='{cls}' title='{esc(' / '.join(fr(x, 2) for x in cand))} img/s'>{pct(d)}<br><small>{rng}</small></td>"


def views_section(rows: list[dict], shots: list[str], pooled: list[dict], meta: dict, controls: list[str]) -> list[str]:
    """Section « Vue par vue » : every configuration against the mean of the base and control passes, view by
    view, with the min and max of the passes (15/12/2026 : in the kitchen, the base and the control, same settings,
    went from 21.1 to 24.1 img/s : only a view-by-view comparison against several reference passes is honest)."""
    H: list[str] = []
    a = H.append
    cols = [r for r in rows if not r["base"]]
    ref = per_shot(pooled)
    n_ref = len([p for p in pooled if p.get("valid")])
    who = "la base et le témoin" if controls else "la base"
    fixed = [s for s in shots if (meta.get(s) or {}).get("camera", "static") == "static"]
    moving = [s for s in shots if s not in fixed]
    a("<h2>Vue par vue : chaque réglage contre la base</h2>")
    a(f"<p>La référence de chaque vue est la moyenne de tous les passages réglés comme la base ({who}, {n_ref} passages), "
      "avec leur mini et leur maxi. Chaque case donne l'écart de la configuration à cette moyenne, et en dessous le mini et "
      "le maxi de ses propres passages (img/s). <span class='plus'>Vert</span> : tous ses passages au-dessus de tous ceux de la "
      "référence ; <span class='moins'>rouge</span> : tous au-dessous ; gris : dans la fourchette de la référence, donc pas "
      "distinguable du bruit sur cette vue. Le survol d'une case donne chaque passage.</p>")
    head = "".join(f"<th>{esc(r['title'])}</th>" for r in cols)
    for titre, group, note in (
            ("Vues fixes", fixed, "caméra et horloge figées : ce que coûte un réglage dans cette situation"),
            ("Caméras qui bougent", moving, "travelling, routes et survols : des tests de chargement du décor, qui varient plus d'un passage à l'autre")):
        if not group:
            continue
        a(f"<h3>{esc(titre)} ({len(group)}) : {esc(note)}</h3>")
        a(f"<table><tr><th>Vue</th><th>Référence<br>img/s (mini–maxi)</th>{head}</tr>")
        for s in group:
            b = ref.get(s) or []
            spread = f"<br><small>écart entre passages {fr(100 * (max(b) - min(b)) / statistics.mean(b))} %</small>" if len(b) > 1 else ""
            a(f"<tr><td>{esc(SHOT_NAMES.get(s) or (meta.get(s) or {}).get('title') or s)}</td>"
              + (f"<td>{fr(statistics.mean(b))} ({fr(min(b))}–{fr(max(b))}){spread}</td>" if b else "<td>—</td>")
              + "".join(gap_cell(b, per_shot(r["passes"]).get(s) or []) for r in cols) + "</tr>")
        gr = group_fps(pooled, group)
        a(f"<tr><td><b>Ces {len(group)} vues ensemble</b></td>"
          + (f"<td><b>{fr(statistics.mean(gr))}</b> ({fr(min(gr))}–{fr(max(gr))})</td>" if gr else "<td>—</td>")
          + "".join(gap_cell(gr, group_fps(r["passes"], group)) for r in cols) + "</tr></table>")
    if moving:
        # the moving views are streaming tests: their hitches, view by view
        # at 15-25 img/s nearly every frame takes over 50 ms: an à-coup is a frame over twice the shot's median
        hr, lr = shot_stat(pooled, "stutters_over_2x_median"), shot_stat(pooled, "low_1pct_fps")
        a("<h3>Caméras qui bougent : à-coups</h3>")
        a("<p>À-coups : images de plus de deux fois l'image médiane de la vue, par passage (moyenne de ses passages) ; et "
          "« 1 % bas » : img/s des 1 % d'images les plus lentes. Une caméra qui file charge le décor : un réglage qui charge "
          "plus lourd s'y voit d'abord ici.</p>")
        a(f"<table><tr><th>Vue</th><th>Référence<br>à-coups ; 1 % bas</th>{head}</tr>")
        for s in moving:
            def cell(passes):
                h, l = shot_stat(passes, "stutters_over_2x_median").get(s), shot_stat(passes, "low_1pct_fps").get(s)
                return (f"{fr(statistics.mean(h))} ; {fr(statistics.mean(l))}" if h and l else "—")
            a(f"<tr><td>{esc(SHOT_NAMES.get(s) or (meta.get(s) or {}).get('title') or s)}</td><td>"
              + (f"{fr(statistics.mean(hr[s]))} ; {fr(statistics.mean(lr[s]))}" if hr.get(s) and lr.get(s) else "—")
              + "</td>" + "".join(f"<td>{cell(r['passes'])}</td>" for r in cols) + "</tr>")
        a("</table>")
    return H


def write_views_csv(out_root: Path, passes: dict[str, list[dict]], meta: dict) -> Path:
    """vues.csv : one line per pass and view (to filter later in a spreadsheet)."""
    import csv
    f = out_root / "vues.csv"
    with open(f, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["configuration", "passage", "valide", "vue", "nom", "camera", "img_s_moyenne", "img_s_1pct_bas",
                    "ms_p99", "a_coups_2x_mediane", "images_plus_100ms", "objets_dessines"])
        for name, ps in passes.items():
            for p in ps:
                for s in p.get("shots", []):
                    fm = s.get("frames") or {}
                    w.writerow([name, p.get("_label"), p.get("valid"), s["shot"], SHOT_NAMES.get(s["shot"], s["shot"]),
                                (meta.get(s["shot"]) or {}).get("camera", ""),
                                *(str(fm.get(k, "")).replace(".", ",") for k in ("fps_mean", "low_1pct_fps", "ms_p99",
                                                                               "stutters_over_2x_median", "hitches_over_100ms")),
                                s.get("draws_per_frame", "")])
    return f


def write_report(out_root: Path, repo: Path) -> Path:
    series, passes = load(out_root)
    spec = series.get("spec") or {}
    base_name = spec.get("base", "base")
    configs = list(spec.get("configs") or [])
    if not any(c["name"] == base_name for c in configs):
        configs = [{"name": base_name, "env": {}}] + configs
    # a control (témoin): set as the base, no switch and no game settings of its own
    controls = [c["name"] for c in configs if c["name"] != base_name and not c.get("env")
                and not c.get("settings_from") and not c.get("settings_set")]
    base_only = passes.get(base_name, [])
    pooled = base_only + [p for n in controls for p in passes.get(n, [])]
    effects = doc_effects(repo)
    meta = shot_meta(repo, str(spec.get("scenario") or "standard"))
    ref_run = series.get("reference_run")
    img = out_root / "img"
    img.mkdir(exist_ok=True)
    # shot order: as the base's first pass measured them
    shots = [s["shot"] for s in (base_only or pooled or [{}])[0].get("shots", [])]
    bshots = per_shot(pooled)
    sconf = series.get("configs") or {}

    rows = []
    for c in configs:
        name = c["name"]
        ps = passes.get(name, [])
        env = c.get("env") or {}
        is_base, is_control = name == base_name, name in controls
        if is_base:
            word, d, det = "Référence", 0.0, {}
        else:
            word, d, det = judge(base_only if is_control else pooled, ps, is_control)
        desc = c.get("description") or "; ".join(effects.get(k, "") for k in env if effects.get(k)) or (
            "Contrôle de la dérive : réglé comme la base, repassé au milieu de la série" if is_control else
            "Les réglages de la base" if is_base else "Non décrit dans docs/reglages-a-essayer.md")
        vb = (sconf.get(name) or {}).get("vs_base") or {}
        rows.append({"name": name, "title": c.get("titre") or c.get("title") or name, "env": env, "desc": desc, "word": word, "pct": d,
                     "settings": ", ".join(f"{k}={v}" for k, v in (c.get("settings_set") or {}).items())
                                 or (Path(c["settings_from"]).name if c.get("settings_from") else None),
                     "det": det, "passes": ps, "control": is_control, "base": is_base,
                     "ecart": vb.get("ecart_image_base"), "plancher": vb.get("ecart_image_plancher"),
                     "ecart_net": vb.get("ecart_image_au_dela_du_plancher"), "scene": vb.get("empreinte_scene") or {}})

    # a picture gap counts when it is well over every same-settings pass's (base and controls)
    same = [ecart_of(p).get("ecart") for p in pooled if p.get("valid")]
    noise = max([x for x in same if x is not None] or [0.0])
    for r in rows:
        r["image_notable"] = r["ecart"] is not None and r["ecart"] > 1.5 * noise and r["ecart"] - noise > 0.05
        if r["image_notable"] and r["word"] == "Rien" and not r["control"]:
            r["word"] = "Même vitesse, image différente"
    started = series.get("started")
    t0 = dt.datetime.fromisoformat(started) if started else None
    t1 = dt.datetime.fromisoformat(series["finished"]) if series.get("finished") else None
    when = (f"le {t0:%d/%m/%Y}, de {t0:%Hh%M}" + (f" à {t1:%Hh%M}" if t1 else "")) if t0 else "date inconnue"
    all_p = [p for v in passes.values() for p in v]
    n_valid = sum(1 for p in all_p if p.get("valid"))
    order = series.get("order") or []
    H = []
    a = H.append
    comps: dict[str, dict] = {}
    a(f"<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><title>vodka-bench — {esc(series.get('name', out_root.name))}</title>"
      f"<meta name='viewport' content='width=device-width,initial-scale=1'><style>{CSS}</style></head><body>")
    a(f"<h1>Série « {esc(series.get('name', out_root.name))} » : réglages de PascalVodka</h1>")
    nw = sum(1 for o in order if "chauffe" in o)
    a(f"<p class='sous'>{len(order)} passages {esc(when)} (dont {nw} de chauffe, non compté{'s' if nw > 1 else ''}), "
      f"{n_valid} passages comptés valides sur {len(all_p)}.</p>")

    # ---- 1. introduction
    a("<h2>Introduction : ce qui a été testé</h2>")
    shot_list = " ; ".join(SHOT_NAMES.get(s, s).lower() for s in shots)
    a(f"<p><b>Méthode.</b> Chaque passage relance le jeu et mesure {len(shots)} plans du banc ({esc(shot_list)}), "
      f"caméra et heure figées. Chaque configuration est passée {spec.get('repeats', 2)} fois, dans un ordre alterné "
      f"(base, B, C… puis …C, B, base){', PC en mode calme' if spec.get('quiet', True) else ''}. "
      f"On ne croit qu'aux écarts de plus de {fr(THRESHOLD_PCT, 0)} %, ou à ceux qui se répètent plan par plan.</p>")
    benv = series.get("base_env") or {}
    a("<p><b>Base.</b> " + (", ".join(f"<code>{esc(k)}={esc(v)}</code>" for k, v in benv.items()) or "les réglages du préréglage")
      + (f" (lus dans <code>{esc(spec['base_from'])}</code>)" if spec.get("base_from") else "") + f", préréglage <code>{esc(spec.get('preset', '?'))}</code>.")
    sf = series.get("settings_from")
    if sf:
        a(f" Réglages du jeu (menu F10) : ceux du joueur, copiés de <code>{esc(sf.get('file'))}</code> avant chaque passage : "
          + ", ".join(f"<code>{esc(k)} = {esc(v)}</code>" for k, v in (sf.get("set") or {}).items()) + ".")
    else:
        a(" Réglages du jeu (menu F10) : ceux du banc, pas ceux du joueur (aucun <code>settings_from</code> dans la série).")
    if controls:
        a(f" Témoin : {', '.join(esc(c) for c in controls)}, réglé comme la base ; la base des tableaux compte ses passages et ceux du témoin.")
    a("</p>")
    a("<table><tr><th>Réglage</th><th>Variable</th><th>Ce qu'il fait</th><th>Résultat</th><th>Écart moyen</th></tr>")
    for r in rows:
        cls = {"Gain réel": "plus", "Petit gain": "petit", "Perte": "moins", "Même vitesse, image différente": "petit"}.get(r["word"], "rien")
        var = ", ".join([f"{k.removeprefix('LARP_')}={v}" for k, v in r["env"].items()]
                        + ([f"F10 : {r['settings']}"] if r.get("settings") else [])) or "—"
        a(f"<tr><td>{esc(r['title'])}</td><td class='g'><code>{esc(var)}</code></td><td class='g'>{esc(r['desc'])}</td>"
          f"<td class='g {cls}'>{esc(r['word'])}</td><td>{'—' if r['base'] else pct(r['pct'])}</td></tr>")
    a("</table>")
    bf = [pass_fps(p) for p in pooled if p.get("valid") and pass_fps(p)]
    if bf:
        a(f"<p>Base : {fr(statistics.mean(bf))} images/s en moyenne sur les {len(shots)} plans ({len(bf)} passages). "
          "Écart moyen : images/s de la configuration contre la base, tous plans ensemble. « Gain réel » : plus de "
          f"{fr(THRESHOLD_PCT, 0)} % et au-delà du bruit ; « petit gain » ou « perte » : sous ce seuil mais au-delà de la base sur la plupart des plans.</p>")

    # ---- vodka-bench v2 : every configuration, view by view, against the mean of the base and control passes
    H += views_section(rows, shots, pooled, meta, controls)
    try:
        csv_file = write_views_csv(out_root, passes, meta)
        a(f"<p class='sous'>Toutes les mesures, passage par passage et vue par vue : <code>{esc(csv_file.name)}</code> "
          "(à ouvrir dans un tableur, séparateur point-virgule).</p>")
    except OSError:
        pass

    # ---- 2 and 3. a section per notable setting
    notable = [r for r in rows if not r["base"] and not r["control"] and (r["word"] in ("Gain réel", "Petit gain", "Perte") or r["image_notable"])]
    full_any, reduced_any = False, False
    for i, r in enumerate(notable, 1):
        var = ", ".join(f"{k}={v}" for k, v in r["env"].items())
        a(f"<h2>{i}. {esc(r['title'])} <span class='note'><code>{esc(var)}</code></span></h2>")
        a(f"<p>{esc(r['desc'].rstrip('. '))}. Résultat : <b>{esc(r['word'].lower())}</b>, {pct(r['pct'])} en moyenne.</p>")
        cs = per_shot(r["passes"])
        n_b = len([p for p in pooled if p.get("valid")])
        n_c = len([p for p in r["passes"] if p.get("valid")])
        a(f"<table><tr><th>Plan</th><th>Base<br>{n_b} passages, fourchette</th>"
          f"<th>{esc(r['title'])}<br>{n_c} passage{'s' if n_c > 1 else ''}</th><th>Écart</th><th>Position</th></tr>")
        for s in shots:
            b, c = bshots.get(s) or [], cs.get(s) or []
            if not b or not c:
                continue
            mb, mc = statistics.mean(b), statistics.mean(c)
            pos = ("au-dessus de toute la base" if min(c) > max(b) else "au-dessous de toute la base" if max(c) < min(b)
                   else "dans l'écart de la base")
            a(f"<tr><td>{esc(SHOT_NAMES.get(s, s))}</td><td>{fr(mb)} ({fr(min(b))} à {fr(max(b))})</td>"
              f"<td>{fr(mc)} ({' / '.join(fr(x) for x in c)})</td><td>{pct(100 * (mc - mb) / mb)}</td><td class='g'>{pos}</td></tr>")
        a(f"</table><p>Images par seconde, moyenne de chaque plan. La base compte {n_b} passages"
          + (f" (base et témoin)" if controls else "") + ".</p>")
        als = scene_alerts(r["scene"])
        if als:
            a(f"<p class='note'>Empreinte de scène : {esc(' ; '.join(als))}. La scène dessinée n'est pas la même que dans la base "
              f"(plus de {fr(DRAWS_ALERT_PCT, 0)} % d'écart d'objets dessinés par image).</p>")
        if r["ecart"] is not None:
            a(f"<p class='note'>Écart d'image à la base : {fr(r['ecart'], 3)} (passages réglés comme la base : jusqu'à {fr(noise, 3)}). "
              "C'est une distance à l'image de la base, pas une qualité : une image meilleure (des ombres que la base n'a pas) "
              "s'écarte autant qu'une moins bonne. À juger à l'œil avec le bouton des images.</p>")
        # pictures: the reference pass of the base against this configuration's first valid pass
        run = next((p for p in r["passes"] if p.get("valid") and p.get("run_folder")), None)
        if not (ref_run and run):
            continue
        plans = []
        for s in shots:
            pair = still_pair(Path(ref_run), Path(run["run_folder"]), s)
            if not pair:
                continue
            src_a, src_b, full = pair
            full_any |= full
            reduced_any |= not full
            kind = "pleine" if full else "reduite"
            na, nb = f"base-{safe(s)}-{kind}.jpg", f"{safe(r['name'])}-{safe(s)}-{kind}.jpg"
            for src, dst in ((src_a, na), (src_b, nb)):
                if not (img / dst).is_file() or (img / dst).stat().st_size != src.stat().st_size:
                    shutil.copy2(src, img / dst)
            m = meta.get(s, {})
            nom = SHORT_NAMES.get(s, s)
            notes = (["les voitures changent d'un passage à l'autre (circulation non figée)"] if m.get("dynamic_content") else
                     ["la caméra bouge : l'image change aussi d'un passage à l'autre"] if m.get("camera") != "static" else [])
            if not full:
                notes.append("captures réduites 1280×720")
            p = {"nom": nom, "a": f"img/{na}", "b": f"img/{nb}"}
            if notes:
                p["note"] = f"{nom} : " + " ; ".join(notes)
            plans.append(p)
        if plans:
            cid = f"c-{safe(r['name'])}"
            comps[cid] = {"titre": r["title"], "a": "Base (référence)", "b": r["title"], "plans": plans}
            a(f"<button class='voir' data-comp='{esc(cid)}'>🖼 Voir les images : base / {esc(r['title'])} ({len(plans)} plan{'s' if len(plans) > 1 else ''})</button>")

    rest = [r for r in rows if not r["base"] and r not in notable]
    if rest:
        a(f"<h2>{len(notable) + 1}. Le reste</h2><ul>")
        for r in rest:
            a(f"<li>{esc(r['title'])} (<code>{esc(', '.join(f'{k}={v}' for k, v in r['env'].items()) or '—')}</code>) : "
              f"{esc(r['word'].lower())}, {pct(r['pct'])}.</li>")
        a("</ul>")

    # ---- 4. limits
    a("<h2>Limites</h2><ul>")
    if full_any and not reduced_any:
        a("<li><b>Captures</b> : comparées en pleine taille (taille de sortie du jeu, JPEG 0,95 sans sous-échantillonnage des couleurs).</li>")
    elif reduced_any:
        a("<li><b>Captures réduites</b> : une partie des images est en 1280×720 JPEG, ce qui cache une partie du flou d'un agrandissement "
          "(FSR). Les séries lancées avec <code>--full-stills</code> (par défaut) gardent la taille de sortie du jeu pour les plans fixes.</li>")
    spreads = [100 * (max(v) - min(v)) / statistics.mean(v) for v in bshots.values() if len(v) > 1]
    if spreads:
        a(f"<li><b>Bruit</b> : entre passages de la base, chaque plan varie de {fr(min(spreads))} à {fr(max(spreads))} % ; "
          f"d'où le seuil de {fr(THRESHOLD_PCT, 0)} % et la comparaison plan par plan avec toute la fourchette de la base. "
          "La carte chauffe (84-86 °C) et sa fréquence varie pendant un passage : l'ordre alterné répartit la dérive.</li>")
    fl = next((r["plancher"] for r in rows if r["plancher"] is not None), None)
    if fl is not None:
        a(f"<li><b>Écart d'image</b> : deux passages réglés comme la base s'écartent déjà de {fr(fl, 3)} à {fr(max(noise, fl), 3)} (le personnage, les invites du jeu, "
          "la météo). Seul un écart nettement au-dessus compte, et il ne dit pas si l'image est meilleure ou moins bonne.</li>")
    a("<li><b>Circulation et météo non figées</b> : sur les plans avec des voitures, elles changent d'un passage à l'autre ; "
      "les images de ces plans diffèrent aussi pour cette raison, et les pires moments (« 1 % bas ») y varient trop pour conclure.</li>")
    if not sf:
        a("<li><b>Réglages du banc ≠ jeu du joueur</b> : le banc jouait avec ses propres réglages F10 (indicateur SETTINGS_UNCONTROLLED). "
          "Mettre <code>\"settings_from\"</code> dans la série pour partir du fichier de réglages du joueur.</li>")
    else:
        a("<li><b>Réglages du jeu</b> : le fichier du joueur est copié avant chaque passage ; les variables (base, configuration, "
          "préréglage du banc) passent avant lui, par exemple l'agrandisseur et la génération d'images du préréglage.</li>")
    fps_ = [r for r in rows if r["scene"].get("per_shot")]
    als = [(r["title"], al) for r in rows for al in scene_alerts(r["scene"])]
    if als:
        a(f"<li><b>Empreinte de scène</b> (objets dessinés par image, plan par plan, alerte au-delà de {fr(DRAWS_ALERT_PCT, 0)} % d'écart avec la base, "
          "comme le banc de PascalVodka 0.8.2) : " + " ; ".join(f"{esc(t)}, {esc(al)}" for t, al in als)
          + ". Un réglage qui change ce qui est dessiné ne se compare pas seulement en images/s.</li>")
    elif fps_:
        a("<li><b>Empreinte de scène</b> : aucune configuration ne dessine plus de 10 % d'objets en plus ou en moins que la base, plan par plan.</li>")
    else:
        a("<li><b>Empreinte de scène</b> : non relevée (passages sans le nombre d'objets dessinés par plan ; <code>--recalcul</code> le relit dans les journaux).</li>")
    bad = [p["_label"] for p in all_p if not p.get("valid")]
    if bad:
        a(f"<li><b>Passages non valides</b>, laissés de côté : {esc(', '.join(bad))}.</li>")
    a("</ul>")
    a(f"<p class='sous'>Écrit par vodka-bench le {dt.datetime.now():%d/%m/%Y à %Hh%M} à partir de <code>series.json</code> et "
      "<code>passes-json\\</code>. vodka-bench est un dérivé de GTAVI-Bench (Kiloutre, GPL-3.0-or-later).</p>")
    a(VIEWER)
    a("<script>" + JS.replace("__COMPARAISONS__", json.dumps(comps, ensure_ascii=False, indent=1).replace("</", "<\\/")) + "</script></body></html>")
    out = out_root / "rapport.html"
    out.write_text("".join(H), encoding="utf-8")
    return out
