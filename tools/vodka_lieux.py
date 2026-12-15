"""vodka-bench v2 : fabrique le parcours des lieux (paths/vodka-lieux.json et scenarios/vodka-lieux.toml).

Les lieux viennent du trainer gta6master (%LOCALAPPDATA%\\gta6master\\locations.txt, recopiés plus bas pour
que le parcours ne dépende pas de ce fichier) : « nom@cap_camera » x y z cap_personnage.
- x y z : position du personnage, en mètres, repère du monde (le même que la caméra de vodka-bench une fois
  ses mots de secteur comptés : monde = position + secteur * 32 m).
- cap_camera : en degrés, convention du jeu (0 = +Y, sens inverse des aiguilles d'une montre). Le parcours
  compte le cap depuis +X : cap_parcours = cap_camera + 90.
Chaque lieu devient une caméra posée derrière le personnage, comme la caméra du jeu (3 m en arrière, 0,7 m
plus haut), dérivée de la pose « kitchen » de la carte caméra : aucune téléportation, le personnage reste
dans la maison de la sauvegarde.

Usage : python tools/vodka_lieux.py   (réécrit les deux fichiers)
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# la pose « kitchen » de la carte caméra (maps/camera-map-1.0.2.1-worldfocus.json), en monde :
# position (-15.3838, -26.4254, 7.6043) + mots de secteur (-73, -172) * 32 m
KITCHEN_WORLD = (-2351.383834838867, -5530.425428390503, 7.6042866706848145)

# locations.txt du trainer (13/12/2026), mêmes valeurs
LIEUX = {
    "boite": (139.15, -674.328613, 1235.28003, 2.78571844),
    "boite-dedans": (-12.37, -685.730652, 1221.07996, 3.28641605),
    "route": (51.85, -2182.85522, -1448.97754, 5.44126463),
    "ville": (-100.59, 1784.77722, 1345.11218, 4.04383707),
    "montagne": (-145.73, -3393.26416, 6303.71924, 395.341339),
    "mer": (-36.67, 438.913696, 4666.18115, 1.70089316),
    "lac": (-68.91, -4444.92334, 2070.87646, 5.74841785),
    "foret": (-10.04, -4508.771, 2078.78955, 8.63352489),
    "aeroport": (-159.61, -6895.85693, -6283.36377, 2.78416133),
}

# (plan, lieu, recul m, hauteur m au-dessus du personnage, tangage deg, réglage s, mesure s, heure, titre, dynamique)
# Ordre : le moins de grands sauts possible ; la nuit en dernier (l'horloge ne revient pas en arrière).
MESURE = 12.0
PLANS = [
    ("maison-pres", None, 0, 0, 0, 4.0, MESURE, None, "Maison : le dessous de la maison sur pilotis, de près (ombres, relief)", None),
    ("aeroport", "aeroport", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Aéroport, vue du trainer", "traffic"),
    ("route", "route", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Route, vue du trainer", "traffic"),
    ("lac", "lac", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Lac, vue du trainer", None),
    ("lac-rive-pres", "lac", 0.0, 0.6, -30.0, 3.0, MESURE, None, "Lac de près : l'eau et la rive à quelques mètres", None),
    ("foret", "foret", 3.0, 0.7, 0.0, 4.0, MESURE, None, "Forêt, vue du trainer", None),
    ("foret-sol-pres", "foret", 0.0, 0.8, -45.0, 3.0, MESURE, None, "Forêt de près : le sol sous les arbres (ombres de feuilles, relief)", None),
    ("montagne", "montagne", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Montagne (12 km de la maison), vue du trainer", None),
    ("mer", "mer", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Mer, vue du trainer", None),
    ("boite", "boite", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Boîte de nuit, dehors, de jour", "traffic"),
    ("boite-dedans", "boite-dedans", 2.0, 0.7, 0.0, 4.0, MESURE, None, "Boîte de nuit, dedans (peut ne pas se charger sans le personnage)", None),
    ("ville", "ville", 3.0, 0.7, 0.0, 12.0, MESURE, None, "Ville de jour, vue du trainer", "traffic"),
    ("ville-nuit", "ville", 3.0, 0.7, 0.0, 6.0, MESURE, "23:00", "Ville de nuit (23:00), même vue", "traffic"),
]

INDOOR = {"boite-dedans", "maison-pres"}


def pose_for(lieu: str | None, recul: float, haut: float, tangage: float, plan: str) -> dict:
    if lieu is None:
        # sous la maison sur pilotis : 9 m devant la cuisine côté cour, 5 m plus bas, regard vers les pilotis
        return {"position_m": None, "forward": None, "up": None, "right": None, "yaw_deg": None, "pitch_deg": None, "fov_deg": None,
                "derive": {"from": "kitchen", "offset_m": [0.0, 12.0, -4.5], "look_at_offset_m": [0.0, 0.0, -6.0]},
                "source": "vodka-bench v2 (15/12/2026) : près de la maison, vers le dessous (pilotis, ombres)"}
    cam, x, y, z = LIEUX[lieu]
    cap = cam + 90.0  # convention du parcours : depuis +X, sens trigonométrique
    fx, fy = math.cos(math.radians(cap)), math.sin(math.radians(cap))
    wx, wy, wz = x - recul * fx, y - recul * fy, z + haut
    off = [round(wx - KITCHEN_WORLD[0], 3), round(wy - KITCHEN_WORLD[1], 3), round(wz - KITCHEN_WORLD[2], 3)]
    return {"position_m": None, "forward": None, "up": None, "right": None, "yaw_deg": None, "pitch_deg": None, "fov_deg": None,
            "derive": {"from": "kitchen", "offset_m": off, "heading_deg": round(cap % 360.0, 2), "pitch_deg": tangage},
            "source": f"vodka-bench v2 (15/12/2026) : lieu « {lieu} » du trainer ({x:.2f}, {y:.2f}, {z:.2f}), "
                      f"cap caméra {cam} deg (jeu), {recul} m en arrière, {haut} m plus haut, tangage {tangage} deg"}


def build() -> tuple[dict, str]:
    std = json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8"))
    poses: dict = {}
    shots: list = []
    segments: list = []
    total = 0.0
    for (plan, lieu, recul, haut, tangage, reglage, mesure, heure, titre, dyn) in PLANS:
        poses[plan] = pose_for(lieu, recul, haut, tangage, plan)
        area = "indoor" if plan in INDOOR else "outdoor"
        shot = {"id": plan, "title": titre, "area": area, "camera": "static", "category": f"{area}-static",
                "status": "scouted", "description": titre}
        if dyn:
            shot["dynamic_content"] = dyn
        if heure:
            shot["time_of_day"] = heure
        if lieu is not None:
            shot["requires"] = ["focus"]
        if plan == "ville":
            shot["hero"] = True
        shots.append(shot)
        segments.append({"id": f"{plan}-settle", "shot": plan, "role": "settle", "kind": "hold", "measured": False,
                         "duration_s": reglage, "pose": plan, "description": "Non mesuré : la caméra vient d'arriver, le décor se charge."})
        segments.append({"id": plan, "shot": plan, "role": "measure", "kind": "hold", "measured": True,
                         "duration_s": mesure, "pose": plan, "description": "Mesuré : vue fixe, caméra et horloge figées."})
        total += reglage + mesure
    path = {
        "schema": std["schema"],
        "id": "vodka-lieux",
        "version": "1.0.0",
        "status": "scouted",
        "title": f"vodka-bench v2 : lieux du trainer (aéroport, route, lac, forêt, montagne, mer, boîte de nuit, ville de jour et de nuit) et vues de près, {len(PLANS)} plans fixes, {total:.0f} s",
        "description": "Parcours vodka-bench v2 (15/12/2026), fabriqué par tools/vodka_lieux.py : les lieux enregistrés dans le trainer gta6master le 13/12 deviennent des caméras posées au même endroit et au même cap, sans téléportation (le personnage reste dans la maison de la sauvegarde, le point de chargement du décor suit la caméra). Plus trois vues de près (dessous de la maison, rive du lac, sol de la forêt) pour les ombres de feuilles et le relief. Midi, la ville de nuit en dernier (23:00). Météo non figée.",
        "game_build": std["game_build"],
        "save": std["save"],
        "area": "mixed",
        "fixed_length_s": total,
        "clock": {"pin_time_of_day": True, "time_of_day": "12:00", "pin_weather": False, "weather": None,
                  "notes": "Horloge en pause à midi ; le plan de nuit pose 23:00 au début de son réglage. Météo non figée (v2 : à faire)."},
        "timing": dict(std["timing"]),
        "requires": ["camera_pin", "clock_pin", "camera_path_player"],
        "shots": shots,
        "poses": poses,
        "segments": segments,
    }
    if "evidence_screenshot_shot" in std:
        path["evidence_screenshot_shot"] = "ville"
    sc = (REPO / "scenarios" / "standard.toml").read_text(encoding="utf-8")
    sc = sc.replace('id = "standard"', 'id = "vodka-lieux"', 1)
    sc = sc.replace('path = "standard"', 'path = "vodka-lieux"', 1)
    import re
    titre = f'title = "vodka-bench v2 : lieux du trainer et vues de près, {len(PLANS)} plans, {total:.0f} s"'
    sc = re.sub(r'^title = ".*"$', lambda _m: titre, sc, count=1, flags=re.M)
    sc = "# vodka-bench v2 (15/12/2026) : copie de standard.toml, autre parcours (tools/vodka_lieux.py).\n" + sc
    return path, sc


def mes_lieux(fichier: Path) -> tuple[dict, str]:
    """Le parcours « vodka-mes-lieux » : les lieux enregistrés en jeu (tools/vodka_lieu.py enregistrer, plus tard
    la page F10 « Benchmark »), lus dans lieux.json (format : docs/vodka-bench-v2.md). Les lieux avec une heure
    passent en dernier, dans l'ordre des heures. 300 s au plus : 10 lieux (16 s de réglage, 12 s de mesure)."""
    d = json.loads(fichier.read_text(encoding="utf-8"))
    lieux = sorted(d.get("lieux", []), key=lambda l: (l.get("heure") is not None, l.get("heure") or ""))[:10]
    if not lieux:
        raise SystemExit(f"aucun lieu dans {fichier}")
    path, sc = build()
    poses, shots, segments, total = {}, [], [], 0.0
    for l in lieux:
        plan = "lieu-" + l["nom"]
        w = l["monde_m"]
        off = [round(w[i] - KITCHEN_WORLD[i], 3) for i in range(3)]
        poses[plan] = {"position_m": None, "forward": None, "up": None, "right": None, "yaw_deg": None, "pitch_deg": None, "fov_deg": None,
                       "derive": {"from": "kitchen", "offset_m": off, "heading_deg": l["cap_deg"], "pitch_deg": l.get("tangage_deg", 0.0)},
                       "source": f"lieu enregistré en jeu le {l.get('enregistre')} ({l.get('par')})"}
        shot = {"id": plan, "title": f"Lieu enregistré : {l['nom']}", "area": "outdoor", "camera": "static", "category": "outdoor-static",
                "status": "scouted", "description": f"Lieu enregistré en jeu : {l['nom']}", "requires": ["focus"]}
        if l.get("heure"):
            shot["time_of_day"] = l["heure"]
        if l.get("fov_deg"):
            shot["fov_deg"] = l["fov_deg"]
        shots.append(shot)
        segments.append({"id": f"{plan}-settle", "shot": plan, "role": "settle", "kind": "hold", "measured": False, "duration_s": 16.0, "pose": plan})
        segments.append({"id": plan, "shot": plan, "role": "measure", "kind": "hold", "measured": True, "duration_s": MESURE, "pose": plan})
        total += 16.0 + MESURE
    shots[0]["hero"] = True
    path.update({"id": "vodka-mes-lieux", "title": f"vodka-bench v2 : {len(shots)} lieux enregistrés en jeu, {total:.0f} s",
                 "description": f"Fabriqué par tools/vodka_lieux.py --mes-lieux depuis {fichier}.", "fixed_length_s": total,
                 "shots": shots, "poses": poses, "segments": segments})
    sc = sc.replace('id = "vodka-lieux"', 'id = "vodka-mes-lieux"', 1).replace('path = "vodka-lieux"', 'path = "vodka-mes-lieux"', 1)
    return path, sc


def main() -> None:
    if "--mes-lieux" in sys.argv:
        i = sys.argv.index("--mes-lieux")
        f = Path(sys.argv[i + 1]) if len(sys.argv) > i + 1 else Path("D:/vodka-bench/lieux/lieux.json")
        path, sc = mes_lieux(f)
        nom = "vodka-mes-lieux"
    else:
        path, sc = build()
        nom = "vodka-lieux"
    (REPO / "paths" / f"{nom}.json").write_text(json.dumps(path, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (REPO / "scenarios" / f"{nom}.toml").write_text(sc, encoding="utf-8")
    print(f"paths/{nom}.json : {len(path['shots'])} plans, {path['fixed_length_s']:.0f} s"
          + ("  (à recompiler : les parcours sont dans l'exe)" if nom != "vodka-lieux" else ""))


if __name__ == "__main__":
    main()
