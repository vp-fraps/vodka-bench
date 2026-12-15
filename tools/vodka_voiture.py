"""vodka-bench v2 : parcours d'essai de la caméra du jeu et des appuis de l'émulateur (la voiture, sans trainer).

    python tools/vodka_voiture.py              (paths/vodka-voiture-essai.json et scenarios/vodka-voiture-essai.toml)
    python tools/vodka_voiture.py --essais     (vodka-essais-banc : les météos forcées, puis la caméra du jeu, un seul lancement)

Un segment « game » rend la caméra au jeu et le point de chargement au personnage (la caméra du jeu suit le
personnage), puis l'émulateur joue des appuis de manette (LARP_INPUT_SCRIPT, comptés depuis le début du
segment : vodka-bench écrit le fichier repère `input-script.txt.<segment>` à ce moment-là). Il faut un exe de
l'émulateur qui connaît ces repères (vodka-banc.exe, branche gtx1080ti/banc du fork).

Le parcours d'essai regarde d'abord la maison (vue « house-yard-wide »), puis rend la caméra au jeu et fait
tourner la caméra autour du personnage, puis le fait marcher : les captures de chaque plan (2 par plan) montrent
où il est et ce qu'il voit, pour écrire ensuite le trajet jusqu'à une voiture. Recompiler vodka-bench après.

Appuis (une ligne par pas, `<secondes>s <quoi>`) : press <bouton> [ms], down/up <bouton>, stick l|r x y (-1 à 1,
y vers le haut positif ; 0 0 rend le stick), trigger l|r v (0 à 1). Boutons : A B X Y MENU VIEW UP DOWN LEFT
RIGHT LEFT_SHOULDER RIGHT_SHOULDER LEFT_STICK RIGHT_STICK.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vodka_lieux as L  # noqa: E402

REPO = L.REPO

# (plan, durée s, appuis, titre) : des plans « game » à la suite, chacun avec ses appuis
ESSAI = [
    ("jeu-1", 6.0, [], "Caméra du jeu, sans appui"),
    # captures à 3 s et 4,5 s de chaque plan : la caméra tourne de 0 à 1,5 s, puis ne bouge plus
    ("jeu-2", 6.0, ["0s stick r 0.4 0", "1.5s stick r 0 0"], "La caméra tourne un peu (stick droit à droite)"),
    ("jeu-3", 6.0, ["0s stick r 0.4 0", "1.5s stick r 0 0"], "La caméra tourne encore"),
    ("jeu-4", 6.0, ["0s stick r 0.4 0", "1.5s stick r 0 0"], "La caméra tourne encore"),
    ("jeu-5", 6.0, ["0s stick r 0.4 0", "1.5s stick r 0 0"], "La caméra tourne encore"),
    ("jeu-6", 6.0, ["0s stick l 0 0.7", "2.8s stick l 0 0"], "Le personnage marche vers où regarde la caméra, 2,8 s"),
    ("jeu-7", 6.0, ["0s stick l 0 0.7", "2.8s stick l 0 0"], "Il marche encore 2,8 s"),
    ("jeu-8", 6.0, ["0s press Y 300"], "Y (entrer dans un véhicule, s'il y en a un tout près)"),
]


def essai() -> tuple[dict, str]:
    std = json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8"))
    poses = {"house-yard-wide": std["poses"]["house-yard-wide"]}
    shots = [{"id": "depart", "title": "Départ : la maison vue de la cour (caméra de vodka-bench)", "area": "outdoor",
              "camera": "static", "category": "outdoor-static", "status": "scouted", "description": "Départ"}]
    segments = [{"id": "depart-settle", "shot": "depart", "role": "settle", "kind": "hold", "measured": False,
                 "duration_s": 10.0, "pose": "house-yard-wide"},
                {"id": "depart", "shot": "depart", "role": "measure", "kind": "hold", "measured": True,
                 "duration_s": 4.0, "pose": "house-yard-wide"}]
    total = 14.0
    for plan, duree, pad, titre in ESSAI:
        shots.append({"id": plan, "title": titre, "area": "outdoor", "camera": "moving", "category": "streaming",
                      "status": "scouted", "description": f"{titre} (caméra du jeu, appuis de l'émulateur)"})
        segments.append({"id": plan, "shot": plan, "role": "measure", "kind": "game", "measured": True, "duration_s": duree,
                         "pose": "house-yard-wide", "pad": pad,
                         "description": "La caméra du jeu et les appuis de l'émulateur (essai de la voiture sans trainer)."})
        total += duree
    path = L.base_path(std, "vodka-voiture-essai", f"vodka-bench v2 : essai de la caméra du jeu et des appuis, {len(shots)} plans, {total:.0f} s",
                       "Essai (15/12/2026) : la caméra rendue au jeu et des appuis de manette joués par l'émulateur, pour trouver le "
                       "trajet du personnage jusqu'à une voiture. Jamais une mesure.", shots, poses, segments, total)
    return path, L.scenario_text("vodka-voiture-essai", f"vodka-bench v2 : essai de la caméra du jeu, {len(shots)} plans, {total:.0f} s")


def essais_banc() -> tuple[dict, str]:
    """Les deux essais en un lancement : vodka-meteo-essai (une météo forcée par plan), puis vodka-voiture-essai."""
    m, _ = L.meteo_essai()
    v, _ = essai()
    if set(m["poses"]) & set(v["poses"]):
        raise SystemExit("poses en double")
    total = m["fixed_length_s"] + v["fixed_length_s"]
    path = L.base_path(json.loads((REPO / "paths" / "standard.json").read_text(encoding="utf-8")), "vodka-essais-banc",
                       f"vodka-bench v2 : essais du banc (météos forcées, caméra du jeu), {len(m['shots']) + len(v['shots'])} plans, {total:.0f} s",
                       "Essais (15/12/2026) : vodka-meteo-essai puis vodka-voiture-essai, en un lancement. Jamais une mesure.",
                       m["shots"] + v["shots"], {**m["poses"], **v["poses"]}, m["segments"] + v["segments"], total)
    return path, L.scenario_text("vodka-essais-banc", f"vodka-bench v2 : essais du banc, {len(path['shots'])} plans, {total:.0f} s")


def main() -> None:
    path, sc = essais_banc() if "--essais" in sys.argv else essai()
    nom = path["id"]
    (REPO / "paths" / f"{nom}.json").write_text(json.dumps(path, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (REPO / "scenarios" / f"{nom}.toml").write_text(sc, encoding="utf-8", newline="\n")
    print(f"paths/{nom}.json : {len(path['shots'])} plans, {path['fixed_length_s']:.0f} s (recompiler : les parcours sont dans l'exe)")


if __name__ == "__main__":
    main()
