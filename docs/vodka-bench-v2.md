# vodka-bench v2 : toutes les vues, lieux, caméra du jeu, météo (état du 15/12/2026, jour)

Branche `v2/lieux`. Émulateur : branche `gtx1080ti/banc` du fork (partie de `gtx1080ti/relief`), exe
`vodka-banc.exe` à côté de l'exe d'essai.

## 1. Le parcours complet : toutes les vues dans chaque passage

Demande du joueur (15/12) : « moins de tests, mais plus de détails sur les tests », plus jamais le mode court.

- **`vodka-complet`** (`paths/vodka-complet.json`, fabriqué par `python tools/vodka_lieux.py --complet`) :
  26 plans, 599 s de parcours.
  - Les **10 vues de `paths/standard.json`**, inchangées (mêmes plans, mêmes temps, même ordre) : cuisine
    (travelling), cour, route d'en haut, route en roulant (53 m/s), vol de nuit vers la ville (139 m/s),
    rue en ville en roulant, carrefour, centre de nuit d'en haut, marais d'en haut, marais.
  - Puis les **13 lieux** de `vodka-lieux` (dessous de la maison, aéroport, route, lac, rive du lac, forêt,
    sol de la forêt, montagne, mer, boîte dehors, boîte dedans, ville, ville de nuit), à midi, la ville de
    nuit en dernier (23:00).
  - Et **3 caméras qui filent**, mesurées comme des tests de chargement (à-coups), à part des vues fixes :
    traversée de la forêt (6 m du sol, 14 m/s), survol du lac et de la forêt (30 m, 45 m/s), arrivée sur la
    côte depuis la mer (40 m, 45 m/s).
- **Boîte de nuit** : le lieu du trainer est dans le hall, tourné vers l'intérieur. Repérage du 15/12
  (10, 25 et 45 m en arrière, demi-tour) : la vue retenue est à 25 m en arrière et 6 m plus haut (la façade,
  l'entrée, la rue devant).
- Limite d'un parcours : 900 s (300 s avant ; `MAX_FIXED_LENGTH_S` et le schéma).
- Dans une série : `"scenario": "vodka-complet"`, `"short": false`. Recompiler vodka-bench après avoir
  fabriqué un parcours (les parcours sont dans l'exe ; toucher `crates/bench-core/src/defs.rs`, sinon cargo
  ne voit pas un fichier ajouté).

## 2. Le rapport vue par vue

`python tools/vodka_series.py <série> --rapport` (aussi à la fin de chaque série) :

- Section **« Vue par vue »** : pour chaque vue (vues fixes, puis caméras qui bougent), la référence est la
  moyenne de **tous les passages réglés comme la base (base + témoin)**, avec leur mini et leur maxi ; chaque
  réglage y a son écart à cette moyenne, et le mini et le maxi de ses propres passages. Vert : tous ses
  passages au-dessus de tous ceux de la référence ; rouge : tous au-dessous ; gris : dans le bruit sur cette
  vue. Raison : la nuit du 14-15/12, dans la cuisine, la base et le témoin allaient de 21,1 à 24,1 img/s.
- Caméras qui bougent : à-coups (images de plus de 2 fois la médiane de la vue) et « 1 % bas ».
- **`vues.csv`** dans le dossier de la série : une ligne par passage et par vue, pour trier dans un tableur.
- Le témoin : une configuration sans variable **et** sans réglage F10 à elle.

## 3. Les séries : réglages F10 par configuration, arrêt avant 9 h

- `"settings_set": {"lighting_quality": "high", ...}` dans une configuration : le fichier de réglages du
  joueur (`settings_from`) **tel qu'il est le soir même**, avec ces réglages changés (ou ajoutés), écrit dans
  `<série>\reglages\<configuration>.ini` à chaque passage.
- `"fin_avant": "09:00"` : aucun passage ne commence s'il ne finirait pas à l'heure (durée : la moyenne des
  passages déjà faits, sinon `"minutes_par_passage"`).

### La série de la nuit du 15 au 16/12

`D:\vodka-bench\series\nuit-1512.json` : parcours complet, 3 répétitions, chauffe, mode calme, l'exe du jeu
du joueur `C:\PascalVodka\gtx1080ti\vodka.exe` et son `Run-Pascal.cmd` (demande du chef de chantier, 15/12 :
cet exe aura la portée, le relief et la taille de rendu dans F10), **`LARP_UPSCALER_SCALE=0.9` dans
`base_env`** (la taille de rendu ne dépend pas du fichier du joueur), réglages du joueur du soir
(`settings_from`). Attend jusqu'à 4 h que le jeu soit fermé (`wait_for_game_s`), puis `fin_avant` 09:00.

| Configuration | Ce qu'elle change |
|---|---|
| `base` | rien (Run-Pascal + F10 du joueur ; depuis le 15/12 au matin : ombres douces medium, portée x2, relief normal) |
| `parallele-coupe` | `LARP_ASYNC_COMPUTE=0` |
| `temoin` | rien (au milieu de l'ordre : passages 3, 8 et 13) |
| `tout-ensemble` | F10 : éclairage high, reflets ultra, eau ultra, volumes high, ombres des lampes high, POM high, décalcomanies high, particules high, ombres d'écran 3, occlusion 8, ombres douces medium ; `LARP_RELIEF=1` ; pas l'illumination globale ultra |
| `tout-ensemble-parallele-coupe` | les deux |

`portee-x2` n'y est pas : le fichier du joueur a la portée x2 depuis le 15/12 au matin, c'est la base.

16 passages, environ 26 min chacun (estimation : passage court 357 s pour 88 s de parcours, lieux 815 s pour
288 s ; à vérifier par un vrai passage), soit **environ 7 h 10**. Repli `nuit-1512-4.json` : sans
`tout-ensemble-parallele-coupe`, 13 passages, environ 5 h 55.

**Lancer** (chef de chantier), en arrière-plan :

    bash D:/vodka-bench/series/nuit-chaine.sh "chef de chantier HHhMM"

La chaîne garde le verrou `nuit.lock` (retiré à la fin) et la limite de 9h00 : elle prend `nuit-1512` si
elle finit avant 9h00 (départ avant 1h49), sinon `nuit-1512-4` (départ avant 3h07), sinon rien. Essai du
choix sans rien lancer : `NUIT_ESSAI=1 NUIT_ESSAI_HEURE=23:00 bash D:/vodka-bench/series/nuit-chaine.sh essai`.
L'ancienne chaîne : `nuit-chaine-1415.sh.bak`.

## 4. La voiture, sans trainer (en cours)

Pas de trainer : l'émulateur joue lui-même des appuis de manette, et vodka-bench rend la caméra au jeu.

- **Émulateur** (`gtx1080ti/banc`) : un pas de `LARP_INPUT_SCRIPT` peut être compté depuis un repère,
  `voiture+2.5s trigger r 0.7` : le moment où le fichier `<script>.voiture` apparaît.
- **vodka-bench** : un segment `"kind": "game"` (derniers segments d'un parcours seulement), avec ses
  appuis `"pad": ["0s press Y 300", "3s trigger r 0.7", ...]`. Dans un passage mesuré, à son début : la
  caméra et le point de chargement sont rendus au jeu (la caméra du jeu suit le personnage), puis le fichier
  repère lance ses appuis. Dans une chauffe, il est tenu à sa pose comme une vue fixe. L'horloge reste figée.
- **Ce qui manque** : un trajet du personnage jusqu'à une voiture. Il est dans la cuisine de la sauvegarde ;
  une voiture est garée dans l'allée, de l'autre côté de la maison (escalier extérieur). Parcours d'essai
  `vodka-voiture-essai` (`python tools/vodka_voiture.py`) : la caméra du jeu, qui tourne autour du
  personnage, puis quelques pas ; ses captures diront où il est et quoi lui faire faire.
- **Si le trajet ne tient pas d'un passage à l'autre** : une sauvegarde faite par le joueur à côté d'une
  voiture (voir section 7).
- La caméra qui file à la place de la voiture est **refusée par le joueur** (« il faut avoir une voiture
  devant ») : ce n'est pas une solution de repli.

## 5. La météo, sans trainer (en cours)

- **Émulateur** (`gtx1080ti/banc`) : `LARP_WEATHER_FORCE=<numéro>` force une météo dès le chargement, ou
  `LARP_WEATHER_FORCE_FILE=<fichier>` (numéro relu toutes les demi-secondes ; `off` : la météo normale). La
  météo forcée persistante du jeu (`start_overtime_weather(numéro, 1 s, persistante)`, comme le correctif de
  sov87), refaite si le jeu l'enlève. Seuls les numéros des cycles du jeu sont acceptés ; le journal du jeu
  les donne au premier chargement (`weather: the day patterns' types`). Installe aussi les correctifs de
  sov87 (`LARP_WEATHER_FIX`).
- **vodka-bench** : `"meteo": <numéro>` sur un plan ; la série écrit `meteo.txt` au début de chaque plan.
- **Ce qui manque** : les numéros (lequel est la pluie, le ciel clair). Parcours d'essai
  `vodka-meteo-essai` (`python tools/vodka_lieux.py --meteo-essai`) : la même vue, une météo par plan,
  0 à 23. La pluie se met en dernier dans un parcours (le sol reste mouillé).

## 6. Les invites du jeu sur les captures (BOIRE, POSER, JETER, UTILISER)

Elles viennent de la sauvegarde : le personnage reste dans la cuisine, près d'objets qu'on peut utiliser, et
l'invite est dessinée par l'interface même quand la caméra est ailleurs (« Y UTILISER » au-dessus de la maison
sur la vue de la cour). Aucun réglage de l'émulateur ne les cachait.

- **Émulateur** (`gtx1080ti/banc`) : `LARP_HIDE_INTERFACE=1` ne montre pas le plan de l'interface (avec le
  profil console Series S, le jeu dessine toute son interface dans un plan à part : invites, marqueurs,
  menus). Coupé par défaut. À essayer en jeu, puis à mettre dans `base_env` d'une série avec `vodka-banc.exe`.

## 7. Ce qui demande le joueur

- (si le trajet scripté ne suffit pas) **Une sauvegarde à côté d'une voiture** : en jeu, garer une voiture au
  bord d'une route droite et dégagée, dans le sens de la route ; descendre ; rester debout contre la portière
  du conducteur, rien d'utilisable autour ; sauvegarder ; dire au chef de chantier le nom de la sauvegarde.
  Elle remplacerait celle du banc pour tous les plans (le personnage ne serait plus dans la cuisine), donc les
  séries d'avant ne seraient plus tout à fait comparables.

## 8. Enregistrer un lieu en jeu, format `lieux.json` (inchangé)

- `python tools/vodka_lieu.py enregistrer <nom> [--heure 23:00]`, jeu en marche, caméra placée où l'on veut
  (lecture seule de la mémoire) ; `lire`, `liste`. Puis `python tools/vodka_lieux.py --mes-lieux` fabrique
  `paths/vodka-mes-lieux.json` (10 lieux au plus) ; recompiler ; `--scenario vodka-mes-lieux`.
- `<dossier des données>\lieux\lieux.json` (`D:\vodka-bench\lieux\lieux.json`), UTF-8 :

```json
{"schema": "vodka-bench/lieux/1",
 "lieux": [
  {"nom": "lieu-01", "monde_m": [-4508.77, 2078.79, 9.33], "cap_deg": 80.0, "tangage_deg": -5.0,
   "fov_deg": 49.1, "heure": "23:00", "meteo": null, "de_pres": false,
   "enregistre": "2026-12-15T01:10:00", "par": "F10"}
 ]}
```

- `monde_m` : position de la caméra rendue en monde = position du cadre + mots de secteur × 32 m.
- `cap_deg` : direction de l'axe « avant » de la caméra, depuis +X, sens trigonométrique (convention des
  parcours ; le cap du jeu vaut `cap_deg - 90`). `tangage_deg` : asin(avant.z).
- `heure` : `HH:MM` ou `null` (midi). `meteo` : un numéro de météo du jeu (section 5) ou `null`.

## 9. Ce qui reste à faire

1. Essais en jeu (quand le jeu est libre) : un passage complet (durée réelle, toutes les vues, invites
   cachées) ; les météos forcées ; la caméra du jeu et les appuis.
2. La voiture : le trajet, puis un plan « voiture » en fin de `vodka-complet` (15 à 20 s de conduite,
   génération d'images coupée et 4x).
3. La page F10 « Benchmark » de l'émulateur : décrite dans la note de conception (réglage d'activation sur la
   page GTX 1080 Ti ; « Enregistrer ce lieu » qui écrit `lieux.json` ; liste avec « supprimer » ; « Lancer »).
4. Parcours hors de l'exe : `--scenario` accepte déjà un chemin de `.toml` ; à vérifier.

## Essais en jeu

- 15/12, 00h46-00h59 : `vodka-lieux` (13 vues), 1 passage, valide, 21,8 img/s, 13 min.
- 15/12, 09h14-09h20 : `vodka-reperage` (sans chauffe, 6 min) : boîte vue de 10, 25 et 45 m et demi-tour ;
  traversée de la forêt 15,7 img/s ; survol du lac 15,5 img/s ; survol de la côte le long de la mer : que de
  l'eau (28,7 img/s, refait depuis la mer vers la terre).
- 15/12, 09h49-09h52 : passage complet `vodka-complet` avec `vodka-banc.exe` et `LARP_HIDE_INTERFACE=1`
  (série `D:\vodka-bench\series\essais-aide\essai-complet.json`) : arrêté au chargement, le joueur voulait
  jouer. Le journal du jeu montre l'option prise (« the interface plane is not shown ») ; rien d'autre.

### Essais à faire (dans cet ordre, quand le jeu est libre)

1. `python -I tools\vodka_series.py D:\vodka-bench\series\essais-aide\essai-complet.json` (~25 min) : toutes
   les vues du parcours complet, la durée réelle d'un passage (à reporter dans `minutes_par_passage` des séries
   de nuit), les invites cachées sur les captures.
2. Recompiler vodka-bench (le parcours `vodka-essais-banc` n'est pas encore dans l'exe : toucher
   `crates\bench-core\src\defs.rs`, puis `cargo build --release -p gtavi-bench-app --bin vodka-bench`), puis
   `python -I tools\vodka_series.py D:\vodka-bench\series\essais-aide\essais-banc.json` (~10 min) : les numéros
   des météos (planche de captures, et la ligne « weather: the day patterns' types » du journal du jeu), puis
   la caméra du jeu et les premiers appuis (où est le personnage, vers où il marche).
