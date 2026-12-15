"""vodka-bench v2 : fabrique les parcours des lieux (paths/<id>.json et scenarios/<id>.toml).

    python tools/vodka_lieux.py                (vodka-lieux : les vues fixes des lieux et 3 caméras qui filent)
    python tools/vodka_lieux.py --complet      (vodka-complet : les 10 vues du parcours standard, puis les lieux)
    python tools/vodka_lieux.py --reperage     (vodka-reperage : vues candidates à juger sur captures, jamais mesuré)
    python tools/vodka_lieux.py --meteo-essai  (vodka-meteo-essai : une météo forcée par plan, pour trouver les numéros)
    python tools/vodka_lieux.py --meteo-pluie  (vodka-meteo-pluie : les types de base pluvieux, dans la rue)
    python tools/vodka_lieux.py --mes-lieux [lieux.json]   (vodka-mes-lieux : les lieux enregistrés en jeu)

Les parcours sont dans l'exe : recompiler vodka-bench après les avoir fabriqués.

Les lieux viennent du trainer gta6master (%LOCALAPPDATA%\\gta6master\\locations.txt, recopiés plus bas pour
que le parcours ne dépende pas de ce fichier) : « nom@cap_camera » x y z cap_personnage.
- x y z : position du personnage, en mètres, repère du monde (le même que la caméra de vodka-bench une fois
  ses mots de secteur comptés : monde = position + secteur * 32 m).
- cap_camera : en degrés, convention du jeu (0 = +Y, sens inverse des aiguilles d'une montre). Le parcours
  compte le cap depuis +X : cap_parcours = cap_camera + 90.
Chaque lieu devient une caméra posée derrière le personnage, comme la caméra du jeu (3 m en arrière, 0,7 m
plus haut), dérivée de la pose « kitchen » de la carte caméra : aucune téléportation, le personnage reste
dans la maison de la sauvegarde.

Le parcours complet (15/12/2026, demande du joueur : « toutes les vues dans chaque essai », caméras qui
bougent comprises) met bout à bout les 10 vues de paths/standard.json, inchangées (mêmes plans, mêmes temps,
même ordre : les séries d'avant restent comparables vue par vue), puis les lieux.
"""
from __future__ import annotations

import json
import math
import re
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

MESURE = 12.0
# Vues fixes : (plan, lieu, recul m, hauteur m au-dessus du personnage, tangage deg, réglage s, mesure s, heure,
# titre, dynamique, écart de cap deg). Ordre : le moins de grands sauts possible ; la nuit en dernier.
# « boite » : le lieu du trainer est dans le hall d'entrée de la boîte, tourné vers l'intérieur (la vue du 15/12 à
# 3 m en arrière montrait le hall) ; repérage du 15/12 (10, 25 et 45 m en arrière, demi-tour) : à 25 m en arrière
# et 6 m plus haut, la façade et l'entrée, avec la rue devant.
FIXES = [
    ("maison-pres", None, 0, 0, 0, 4.0, MESURE, None, "Maison : le dessous de la maison sur pilotis, de près (ombres, relief)", None, 0.0),
    ("aeroport", "aeroport", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Aéroport, vue du trainer", "traffic", 0.0),
    ("route", "route", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Route, vue du trainer", "traffic", 0.0),
    ("lac", "lac", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Lac, vue du trainer", None, 0.0),
    ("lac-rive-pres", "lac", 0.0, 0.6, -30.0, 3.0, MESURE, None, "Lac de près : l'eau et la rive à quelques mètres", None, 0.0),
    ("foret", "foret", 3.0, 0.7, 0.0, 4.0, MESURE, None, "Forêt, vue du trainer", None, 0.0),
    ("foret-sol-pres", "foret", 0.0, 0.8, -45.0, 3.0, MESURE, None, "Forêt de près : le sol sous les arbres (ombres de feuilles, relief)", None, 0.0),
    ("montagne", "montagne", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Montagne (12 km de la maison), vue du trainer", None, 0.0),
    ("mer", "mer", 3.0, 0.7, 0.0, 16.0, MESURE, None, "Mer, vue du trainer", None, 0.0),
    ("boite", "boite", 25.0, 6.0, -8.0, 16.0, MESURE, None, "Boîte de nuit, l'entrée vue du dehors, de jour", "traffic", 0.0),
    ("boite-dedans", "boite-dedans", 2.0, 0.7, 0.0, 4.0, MESURE, None, "Boîte de nuit, dedans", None, 0.0),
    ("ville", "ville", 3.0, 0.7, 0.0, 12.0, MESURE, None, "Ville de jour, vue du trainer", "traffic", 0.0),
    ("ville-nuit", "ville", 3.0, 0.7, 0.0, 6.0, MESURE, "23:00", "Ville de nuit (23:00), même vue", "traffic", 0.0),
]

# Caméras qui filent (15/12/2026, demande du joueur : « des caméras qui bougent, comme il y en avait de base ») :
# mesurées comme des tests de chargement du décor (à-coups), à part des vues fixes, comme busy-road-streaming.
# (plan, lieu, départ m le long du cap (négatif : en arrière), hauteur m au-dessus du personnage, tangage deg,
#  vitesse m/s, durée du trajet s, tenue à la fin s, réglage s, écart de cap deg, titre, après le plan)
FILANTES = [
    ("foret-traversee", "foret", -30.0, 6.0, -8.0, 14.0, 10.0, 2.0, 4.0, 0.0,
     "Traversée de la forêt à 6 m du sol, 14 m/s (test de chargement)", "foret-sol-pres"),
    ("lac-survol", "lac", -60.0, 30.0, -15.0, 45.0, 10.0, 2.0, 4.0, 0.0,
     "Survol du lac et de la forêt à 30 m, 45 m/s (test de chargement)", "lac-rive-pres"),
    # la côte : de la mer vers la terre (le repérage du 15/12 le long de la mer ne montrait que de l'eau)
    ("cote-survol", "mer", -150.0, 40.0, -10.0, 45.0, 10.0, 2.0, 4.0, 180.0,
     "Arrivée sur la côte depuis la mer, à 40 m, 45 m/s (test de chargement)", "mer"),
]

INDOOR = {"boite-dedans", "maison-pres"}

# Repérage (vodka-reperage) : vues candidates, regardées sur la planche de captures avant d'entrer dans un parcours
# mesuré. (plan, lieu, recul, hauteur, tangage, réglage, écart de cap, titre)
REPERAGE = [
    # 15/12 : la boîte (retenue : 25 m en arrière, 6 m plus haut)
    # ("boite-r10", "boite", 10.0, 1.5, 0.0, 16.0, 0.0, "Boîte : 10 m en arrière, 1,5 m"),
    ("boite-r25", "boite", 25.0, 6.0, -8.0, 16.0, 0.0, "Boîte : 25 m en arrière, 6 m"),
]


def world_of(lieu: str, recul: float, haut: float, ecart_cap: float = 0.0) -> tuple[tuple[float, float, float], float]:
    """(position en monde, cap du parcours) d'une caméra `recul` m derrière le personnage du lieu, `haut` m plus haut."""
    cam, x, y, z = LIEUX[lieu]
    cap = cam + 90.0 + ecart_cap  # convention du parcours : depuis +X, sens trigonométrique
    fx, fy = math.cos(math.radians(cap)), math.sin(math.radians(cap))
    return (x - recul * fx, y - recul * fy, z + haut), cap


def derive(w, cap: float, tangage: float) -> dict:
    off = [round(w[i] - KITCHEN_WORLD[i], 3) for i in range(3)]
    return {"from": "kitchen", "offset_m": off, "heading_deg": round(cap % 360.0, 2), "pitch_deg": tangage}


def pose(d: dict, source: str) -> dict:
    return {"position_m": None, "forward": None, "up": None, "right": None, "yaw_deg": None, "pitch_deg": None, "fov_deg": None,
            "derive": d, "source": source}


def pose_for(lieu: str | None, recul: float, haut: float, tangage: float, plan: str, ecart_cap: float = 0.0) -> dict:
    if lieu is None:
        # sous la maison sur pilotis : 9 m devant la cuisine côté cour, 5 m plus bas, regard vers les pilotis
        return pose({"from": "kitchen", "offset_m": [0.0, 12.0, -4.5], "look_at_offset_m": [0.0, 0.0, -6.0]},
                    "vodka-bench v2 (15/12/2026) : près de la maison, vers le dessous (pilotis, ombres)")
    cam, x, y, z = LIEUX[lieu]
    w, cap = world_of(lieu, recul, haut, ecart_cap)
    return pose(derive(w, cap, tangage),
                f"vodka-bench v2 : lieu « {lieu} » du trainer ({x:.2f}, {y:.2f}, {z:.2f}), cap caméra {cam} deg (jeu)"
                + (f" {ecart_cap:+.0f} deg" if ecart_cap else "") + f", {recul} m en arrière, {haut} m plus haut, tangage {tangage} deg")


def fixed_shot(plan: str, titre: str, dyn, heure, lieu) -> dict:
    area = "indoor" if plan in INDOOR else "outdoor"
    shot = {"id": plan, "title": titre, "area": area, "camera": "static", "category": f"{area}-static",
            "status": "scouted", "description": titre}
    if dyn:
        shot["dynamic_content"] = dyn
    if heure:
        shot["time_of_day"] = heure
    if lieu is not None:
        shot["requires"] = ["focus"]
    return shot


def fixed_segments(plan: str, reglage: float, mesure: float) -> list[dict]:
    return [{"id": f"{plan}-settle", "shot": plan, "role": "settle", "kind": "hold", "measured": False,
             "duration_s": reglage, "pose": plan, "description": "Non mesuré : la caméra vient d'arriver, le décor se charge."},
            {"id": plan, "shot": plan, "role": "measure", "kind": "hold", "measured": True,
             "duration_s": mesure, "pose": plan, "description": "Mesuré : vue fixe, caméra et horloge figées."}]


def moving(f) -> tuple[dict, dict, list[dict], float]:
    """(plan, poses, segments, durée) d'une caméra qui file en ligne droite, à vitesse constante, puis tient."""
    plan, lieu, depart, haut, tangage, vitesse, trajet, tenue, reglage, ecart, titre, _apres = f
    w0, cap = world_of(lieu, -depart, haut, ecart)
    fx, fy = math.cos(math.radians(cap)), math.sin(math.radians(cap))
    poses, keys = {}, []
    n = int(round(trajet * 4))   # une image clé tous les quarts de seconde, comme busy-road-streaming
    for i in range(n + 1):
        t = trajet * i / n
        w = (w0[0] + vitesse * t * fx, w0[1] + vitesse * t * fy, w0[2])
        k = f"{plan}-k{i}"
        poses[k] = pose(derive(w, cap, tangage), f"vodka-bench v2 (15/12/2026) : {titre}, image clé {i} à {t:.2f} s")
        keys.append({"t_s": round(t, 3), "pose": k})
    keys.append({"t_s": round(trajet + tenue, 3), "pose": f"{plan}-k{n}"})
    longueur = vitesse * trajet
    shot = {"id": plan, "title": titre, "area": "outdoor", "camera": "moving", "category": "streaming", "status": "scouted",
            "description": f"{titre} : {longueur:.0f} m en {trajet:.0f} s en ligne droite, puis {tenue:.0f} s de tenue. Mesuré comme "
                           "un test de chargement du décor (à-coups, lectures du disque), pas comme une vue stable.",
            "requires": ["focus"]}
    segs = [{"id": f"{plan}-settle", "shot": plan, "role": "settle", "kind": "hold", "measured": False, "duration_s": reglage,
             "pose": f"{plan}-k0", "description": "Non mesuré : la caméra vient d'arriver au départ, le décor se charge."},
            {"id": plan, "shot": plan, "role": "measure", "kind": "move", "measured": True, "duration_s": trajet + tenue,
             "keyframes": keys, "interpolation": "linear",
             "description": "Mesuré comme un test de chargement du décor : vitesse constante, puis tenue à la fin."}]
    return shot, poses, segs, reglage + trajet + tenue


def lieux_plans(premier_reglage: float | None = None, heure_jour: str | None = None, hero: bool = True):
    """(plans, poses, segments, durée) des lieux, caméras qui filent comprises."""
    shots, poses, segments, total = [], {}, [], 0.0
    for i, (plan, lieu, recul, haut, tangage, reglage, mesure, heure, titre, dyn, ecart) in enumerate(FIXES):
        if i == 0 and premier_reglage is not None:
            reglage = premier_reglage
        poses[plan] = pose_for(lieu, recul, haut, tangage, plan, ecart)
        shot = fixed_shot(plan, titre, dyn, heure or heure_jour, lieu)
        if plan == "ville" and hero:
            shot["hero"] = True
        shots.append(shot)
        segments += fixed_segments(plan, reglage, mesure)
        total += reglage + mesure
        for f in FILANTES:
            if f[-1] == plan:
                s, p, sg, d = moving(f)
                if heure_jour:
                    s["time_of_day"] = heure_jour
                shots.append(s)
                poses.update(p)
                segments += sg
                total += d
    return shots, poses, segments, total


def scenario_text(ident: str, titre: str) -> str:
    sc = (REPO / "scenarios" / "standard.toml").read_text(encoding="utf-8")
    sc = sc.replace('id = "standard"', f'id = "{ident}"', 1)
    sc = sc.replace('path = "standard"', f'path = "{ident}"', 1)
    sc = re.sub(r'^title = ".*"$', lambda _m: f'title = "{titre}"', sc, count=1, flags=re.M)
    return "# vodka-bench v2 : copie de standard.toml, autre parcours (tools/vodka_lieux.py).\n" + sc


def base_path(std: dict, ident: str, titre: str, description: str, shots, poses, segments, total) -> dict:
    return {
        "schema": std["schema"], "id": ident, "version": "1.1.0", "status": "scouted", "title": titre, "description": description,
        "game_build": std["game_build"], "save": std["save"], "area": "mixed", "fixed_length_s": round(total, 3),
        "clock": {"pin_time_of_day": True, "time_of_day": "12:00", "pin_weather": False, "weather": None,
                  "notes": "Horloge en pause à midi ; un plan avec son heure la pose au début de son réglage. Météo non figée."},
        "timing": dict(std["timing"]), "requires": ["camera_pin", "clock_pin", "camera_path_player"],
        "shots": shots, "poses": poses, "segments": segments,
    }


def build() -> tuple[dict, str]:
    std = json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8"))
    shots, poses, segments, total = lieux_plans()
    nf = sum(1 for s in shots if s["camera"] == "static")
    titre = f"vodka-bench v2 : lieux du trainer et vues de près, {nf} vues fixes et {len(shots) - nf} caméras qui filent, {total:.0f} s"
    path = base_path(std, "vodka-lieux", titre,
                     "Parcours vodka-bench v2, fabriqué par tools/vodka_lieux.py : les lieux enregistrés dans le trainer gta6master le "
                     "13/12 deviennent des caméras posées au même endroit et au même cap, sans téléportation (le personnage reste dans "
                     "la maison de la sauvegarde, le point de chargement du décor suit la caméra). Plus trois vues de près (dessous "
                     "de la maison, rive du lac, sol de la forêt) et trois caméras qui filent (forêt, lac, côte : tests de "
                     "chargement). Midi, la ville de nuit en dernier (23:00). Météo non figée.", shots, poses, segments, total)
    path["evidence_screenshot_shot"] = "ville"
    return path, scenario_text("vodka-lieux", f"vodka-bench v2 : lieux, {len(shots)} plans, {total:.0f} s")


def complet() -> tuple[dict, str]:
    """Le parcours standard entier (10 vues, inchangées), puis les lieux. Le premier lieu (le dessous de la maison)
    revient du marais (1,5 km) : 14 s de réglage, comme le marais à son arrivée. Les lieux de jour posent 12:00."""
    std = json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8"))
    l_shots, l_poses, l_segs, l_total = lieux_plans(premier_reglage=14.0, heure_jour="12:00", hero=False)
    shots = [dict(s) for s in std["shots"]] + l_shots
    poses = {k: v for k, v in std["poses"].items() if k != "owner-pullback5"}
    if set(poses) & set(l_poses):
        raise SystemExit(f"poses en double : {sorted(set(poses) & set(l_poses))}")
    poses.update(l_poses)
    segments = list(std["segments"]) + l_segs
    total = std["fixed_length_s"] + l_total
    nf = sum(1 for s in shots if s["camera"] == "static")
    titre = (f"vodka-bench v2 complet : les 10 vues du parcours standard puis {len(l_shots)} lieux, {nf} vues fixes et "
             f"{len(shots) - nf} caméras qui bougent, {total:.0f} s")
    path = base_path(std, "vodka-complet", titre,
                     "Parcours vodka-bench v2 complet (15/12/2026), fabriqué par tools/vodka_lieux.py --complet : les 10 vues de "
                     "paths/standard.json, inchangées (mêmes plans, mêmes temps, même ordre : cuisine, cour, route d'en haut, route "
                     "en roulant, vol de nuit vers la ville, rue en ville, carrefour, centre de nuit, marais d'en haut, marais), "
                     "puis les lieux de vodka-lieux (vues fixes, vues de près, caméras qui filent ; la ville de nuit en dernier). "
                     "Une série sur ce parcours mesure chaque réglage dans toutes les vues.", shots, poses, segments, total)
    path["clock"]["notes"] = std["clock"]["notes"] + " Lieux : 12:00, la ville de nuit 23:00."
    return path, scenario_text("vodka-complet", f"vodka-bench v2 complet : {len(shots)} plans, {total:.0f} s")


def reperage() -> tuple[dict, str]:
    std = json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8"))
    shots, poses, segments, total = [], {}, [], 0.0
    for plan, lieu, recul, haut, tangage, reglage, ecart, titre in REPERAGE:
        poses[plan] = pose_for(lieu, recul, haut, tangage, plan, ecart)
        shots.append(fixed_shot(plan, titre, None, None, lieu))
        segments += fixed_segments(plan, reglage, 4.0)
        total += reglage + 4.0
    for f in FILANTES:
        s, p, sg, d = moving(f)
        shots.append(s)
        poses.update(p)
        segments += sg
        total += d
    path = base_path(std, "vodka-reperage", f"vodka-bench v2 : repérage, {len(shots)} vues candidates, {total:.0f} s",
                     "Vues candidates à juger sur la planche de captures (jamais une mesure).", shots, poses, segments, total)
    return path, scenario_text("vodka-reperage", f"vodka-bench v2 : repérage, {len(shots)} plans, {total:.0f} s")


def meteo_essai(types=range(24)) -> tuple[dict, str]:
    """vodka-meteo-essai : la route du trainer, une vue par numéro de météo forcée (`meteo` du plan, VODKA
    LARP_WEATHER_FORCE_FILE) : la planche de captures dit quel numéro est la pluie, le ciel clair, etc. Un numéro que
    le jeu n'a pas est refusé par l'émulateur (la météo d'avant reste) ; son journal donne les numéros du jeu."""
    std = json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8"))
    shots, poses, segments, total = [], {}, [], 0.0
    poses["route-ciel"] = pose_for("route", 3.0, 1.5, 8.0, "route-ciel")
    for k in types:
        plan = f"meteo-{k:02d}"
        shot = fixed_shot(plan, f"Météo forcée n° {k}", None, "12:00", "route")
        shot["meteo"] = k
        shots.append(shot)
        segments += [{"id": f"{plan}-settle", "shot": plan, "role": "settle", "kind": "hold", "measured": False,
                      "duration_s": 16.0 if k == types[0] else 7.0, "pose": "route-ciel"},
                     {"id": plan, "shot": plan, "role": "measure", "kind": "hold", "measured": True, "duration_s": 3.0, "pose": "route-ciel"}]
        total += (16.0 if k == types[0] else 7.0) + 3.0
    path = base_path(std, "vodka-meteo-essai", f"vodka-bench v2 : essai des météos forcées, {len(shots)} plans, {total:.0f} s",
                     "Essai (15/12/2026) : une météo forcée par plan, la même vue. Jamais une mesure.", shots, poses, segments, total)
    return path, scenario_text("vodka-meteo-essai", f"vodka-bench v2 : essai des météos, {len(shots)} plans, {total:.0f} s")


def meteo_pluie() -> tuple[dict, str]:
    """vodka-meteo-pluie : la rue de la ville (vue « ville » du trainer), un ciel clair de cycle (17) puis les types de
    base pluvieux de VODKA 0.7.4 (rain.rs, RAINY_BASE_TYPES) : 7 bruine, 8 pluie, 10 orage, 11 ouragan, 12 averse ;
    20 s chacun (les gouttes, le sol mouillé, la lumière). Il faut l'émulateur qui accepte les types de base
    (gtx1080ti/banc 6763670) ; pour les gouttes, son « Rain Fix » (LARP_RAIN_FIX=1)."""
    std = json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8"))
    shots, poses, segments, total = [], {}, [], 0.0
    poses["ville-pluie"] = pose_for("ville", 3.0, 0.7, 0.0, "ville-pluie")
    for i, (k, nom) in enumerate([(17, "ciel clair (cycle)"), (7, "bruine"), (8, "pluie"), (10, "orage"), (11, "ouragan"), (12, "averse")]):
        plan = f"pluie-{k:02d}"
        shot = fixed_shot(plan, f"Météo n° {k} : {nom}", "traffic", "12:00", "ville")
        shot["meteo"] = k
        shots.append(shot)
        reglage = 16.0 if i == 0 else 14.0
        segments += fixed_segments(plan, reglage, 6.0)
        segments[-2]["pose"] = segments[-1]["pose"] = "ville-pluie"
        total += reglage + 6.0
    path = base_path(std, "vodka-meteo-pluie", f"vodka-bench v2 : essai de la pluie forcée, {len(shots)} plans, {total:.0f} s",
                     "Essai (15/12/2026) : les types de base pluvieux forcés, dans la rue. Jamais une mesure.", shots, poses, segments, total)
    return path, scenario_text("vodka-meteo-pluie", f"vodka-bench v2 : essai de la pluie, {len(shots)} plans, {total:.0f} s")


def mes_lieux(fichier: Path) -> tuple[dict, str]:
    """Le parcours « vodka-mes-lieux » : les lieux enregistrés en jeu (tools/vodka_lieu.py enregistrer, plus tard
    la page F10 « Benchmark »), lus dans lieux.json (format : docs/vodka-bench-v2.md). Les lieux avec une heure
    passent en dernier, dans l'ordre des heures. 10 lieux au plus (16 s de réglage, 12 s de mesure)."""
    d = json.loads(fichier.read_text(encoding="utf-8"))
    lieux = sorted(d.get("lieux", []), key=lambda l: (l.get("heure") is not None, l.get("heure") or ""))[:10]
    if not lieux:
        raise SystemExit(f"aucun lieu dans {fichier}")
    std = json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8"))
    poses, shots, segments, total = {}, [], [], 0.0
    for l in lieux:
        plan = "lieu-" + l["nom"]
        poses[plan] = pose(derive(tuple(l["monde_m"]), l["cap_deg"], l.get("tangage_deg", 0.0)),
                           f"lieu enregistré en jeu le {l.get('enregistre')} ({l.get('par')})")
        shot = {"id": plan, "title": f"Lieu enregistré : {l['nom']}", "area": "outdoor", "camera": "static", "category": "outdoor-static",
                "status": "scouted", "description": f"Lieu enregistré en jeu : {l['nom']}", "requires": ["focus"]}
        if l.get("heure"):
            shot["time_of_day"] = l["heure"]
        if l.get("fov_deg"):
            shot["fov_deg"] = l["fov_deg"]
        shots.append(shot)
        segments += fixed_segments(plan, 16.0, MESURE)
        total += 16.0 + MESURE
    shots[0]["hero"] = True
    path = base_path(std, "vodka-mes-lieux", f"vodka-bench v2 : {len(shots)} lieux enregistrés en jeu, {total:.0f} s",
                     f"Fabriqué par tools/vodka_lieux.py --mes-lieux depuis {fichier}.", shots, poses, segments, total)
    return path, scenario_text("vodka-mes-lieux", f"vodka-bench v2 : {len(shots)} lieux enregistrés en jeu, {total:.0f} s")


def main() -> None:
    if "--mes-lieux" in sys.argv:
        i = sys.argv.index("--mes-lieux")
        f = Path(sys.argv[i + 1]) if len(sys.argv) > i + 1 else Path("D:/vodka-bench/lieux/lieux.json")
        path, sc = mes_lieux(f)
    elif "--complet" in sys.argv:
        path, sc = complet()
    elif "--reperage" in sys.argv:
        path, sc = reperage()
    elif "--meteo-essai" in sys.argv:
        path, sc = meteo_essai()
    elif "--meteo-pluie" in sys.argv:
        path, sc = meteo_pluie()
    else:
        path, sc = build()
    nom = path["id"]
    (REPO / "paths" / f"{nom}.json").write_text(json.dumps(path, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (REPO / "scenarios" / f"{nom}.toml").write_text(sc, encoding="utf-8", newline="\n")
    print(f"paths/{nom}.json : {len(path['shots'])} plans, {path['fixed_length_s']:.0f} s (recompiler : les parcours sont dans l'exe)")


if __name__ == "__main__":
    main()
