# vodka-bench v2 : toutes les vues, lieux, caméra du jeu, météo (état du 15/12/2026, jour)

Branche `v2/lieux`, fusionnée dans `master` le 15/12. Émulateur : branche `gtx1080ti/banc` du fork (partie de
`gtx1080ti/relief`), exe `vodka-banc.exe` à côté de l'exe d'essai ; depuis le 15/12, les options du banc sont dans
`main` du fork (`vp-fraps/pascalvodka-gtx1080ti`), coupées par défaut. Elles n'existent ni dans PascalVodka ni dans
VODKA : le parcours complet tourne sans elles (invites possibles sur les captures, météo de la sauvegarde).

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
cet exe a la portée, le relief, la taille de rendu dans F10 et les ajouts du banc), **`base_env` :
`LARP_UPSCALER_SCALE=0.9` et `LARP_HIDE_INTERFACE=1`** (la taille de rendu ne dépend pas du fichier du joueur ;
les invites ne sont plus sur les captures), réglages du joueur du soir (`settings_from`). Attend jusqu'à 4 h
que le jeu soit fermé (`wait_for_game_s`), puis `fin_avant` 09:00. Vérifié dans le journal du jeu de l'essai
du 15/12 à 12h51 : le fichier du joueur dit `upscaler_mode=0.6` et `frame_generation=2x`, le jeu rend en
1728×976 (0,9 × 1920×1080) et la génération d'images est coupée (« frame generation off at the start »).

| Configuration | Ce qu'elle change |
|---|---|
| `base` | rien (Run-Pascal + F10 du joueur ; le 15/12 à midi : portée x2, relief soft, flou de mouvement, circulation 100 %) |
| `parallele-coupe` | `LARP_ASYNC_COMPUTE=0` |
| `temoin` | rien (au milieu de l'ordre : passages 3, 8 et 13) |
| `tout-ensemble` | F10 : éclairage high, reflets ultra, eau ultra, volumes high, ombres des lampes high, POM high, décalcomanies high, particules high, ombres d'écran 3, occlusion 8, ombres douces medium ; `LARP_RELIEF=1` (relief normal, la base est en soft) ; pas l'illumination globale ultra |
| `tout-ensemble-parallele-coupe` | les deux |

`portee-x2` n'y est pas : le fichier du joueur a la portée x2 depuis le 15/12 au matin, c'est la base.

16 passages de **26 min 12 s** (mesuré le 15/12, passage complet de 12h51 à 13h18 : 1 572 s, chargement,
parcours de chauffe et parcours mesuré compris), soit **environ 7 h**. Repli `nuit-1512-4.json` : sans
`tout-ensemble-parallele-coupe`, 13 passages, environ 5 h 45.

**Lancer** (chef de chantier), en arrière-plan :

    bash D:/vodka-bench/series/nuit-chaine.sh "chef de chantier HHhMM"

La chaîne garde le verrou `nuit.lock` (retiré à la fin) et la limite de 9h00 : elle prend `nuit-1512` si
elle finit avant 9h00 (départ avant 1h49), sinon `nuit-1512-4` (départ avant 3h07), sinon rien. Essai du
choix sans rien lancer : `NUIT_ESSAI=1 NUIT_ESSAI_HEURE=23:00 bash D:/vodka-bench/series/nuit-chaine.sh essai`.
L'ancienne chaîne : `nuit-chaine-1415.sh.bak`.

## 4. La voiture, sans trainer (pas aboutie)

Pas de trainer : l'émulateur joue lui-même des appuis de manette, et vodka-bench rend la caméra au jeu.

- **Émulateur** (`gtx1080ti/banc`) : un pas de `LARP_INPUT_SCRIPT` peut être compté depuis un repère,
  `voiture+2.5s trigger r 0.7` : le moment où le fichier `<script>.voiture` apparaît.
- **vodka-bench** : un segment `"kind": "game"` (derniers segments d'un parcours seulement), avec ses
  appuis `"pad": ["0s press Y 300", "3s trigger r 0.7", ...]`. Dans un passage mesuré, à son début : la
  caméra et le point de chargement sont rendus au jeu (la caméra du jeu suit le personnage), puis le fichier
  repère lance ses appuis. Dans une chauffe, il est tenu à sa pose comme une vue fixe. L'horloge reste figée.
- **Essayé en jeu le 15/12 (13h18, `vodka-essais-banc`)** : la caméra est rendue au jeu sans erreur, la
  caméra du jeu suit le personnage, les repères sont vus et les appuis partent à l'heure ; le personnage
  marche. Le stick droit à 0,4 pendant 1,5 s n'a pas fait tourner la caméra de façon visible (intérieur
  étroit ?).
- **Arrêté le 15/12 (chef de chantier)** : pas de trajet à l'aveugle. Reste la sauvegarde à côté d'une
  voiture (section 7).
- **Pourquoi** : la sauvegarde du banc met le personnage **dans la salle de bains, à
  l'étage, devant le lavabo** (c'est de là que venaient les invites). La voiture est dans l'allée, de l'autre
  côté de la maison, en bas de l'escalier extérieur : un trajet à l'aveugle demanderait beaucoup d'essais.
  Parcours d'essai : `vodka-voiture-essai` (`python tools/vodka_voiture.py`).
- **Faire apparaître une voiture par une fonction du jeu : écarté.** Le trainer passe par la table des
  fonctions de script du jeu (recherche par hachage, identifiants d'entité sur 128 bits, appel depuis le fil
  des scripts) ; la refaire dans l'émulateur serait une longue recherche.
- **Si le trajet ne tient pas d'un passage à l'autre** : une sauvegarde faite par le joueur à côté d'une
  voiture (voir section 7).
- La caméra qui file à la place de la voiture est **refusée par le joueur** (« il faut avoir une voiture
  devant ») : ce n'est pas une solution de repli.

## 5. La météo, sans trainer (presque)

- **Émulateur** (`gtx1080ti/banc`) : `LARP_WEATHER_FORCE=<numéro>` force une météo dès le chargement, ou
  `LARP_WEATHER_FORCE_FILE=<fichier>` (numéro relu toutes les demi-secondes ; `off` : la météo normale). La
  météo forcée persistante du jeu (`start_overtime_weather(numéro, 1 s, persistante)`, comme le correctif de
  sov87), refaite si le jeu l'enlève. Numéros acceptés : les types de base 0 à 16 (6763670) et ceux des
  cycles du jeu, que le journal donne au premier chargement (`weather: the day patterns' types` : generic
  17, 19, 21, 22, 27, 29, 31, 36, 37 ; seasonal 17 et plus). Installe aussi les correctifs de sov87
  (`LARP_WEATHER_FIX`).
- **vodka-bench** : `"meteo": <numéro>` sur un plan ; la série écrit `meteo.txt` au début de chaque plan.
- **Essayé en jeu le 15/12 (13h18, `vodka-meteo-essai`, types 0 à 23)** : le fichier météo marche, les types
  17 à 23 sont forcés et changent le ciel (17 clair, 21 et 23 voilés, 22 brume de poussière), aucun ne pleut.
  Les types 0 à 16 étaient refusés (le filtre ne prenait que ceux des cycles) : corrigé (6763670), pas
  encore essayé.
- **Types de base** (VODKA 0.7.4, `rain.rs`) : 7 bruine, 8 pluie, 10 orage, 11 ouragan, 12 averse ; les cycles
  commencent à 17. Essai : `vodka-meteo-pluie` (`--meteo-pluie` : 17 puis 7, 8, 10, 11, 12 dans la rue).
- **Essayé en jeu le 15/12 (13h34 et 13h41, exe `gtx1080ti/pluie` 1abfcbc, avec puis sans `LARP_RAIN_FIX=1`)** :
  les cinq types sont acceptés et forcés ; le ciel devient gris et blanc, le sol un peu plus sombre, brume pour
  11. **Aucune goutte visible** sur les captures, même en pleine taille, avec ou sans le Rain Fix (son journal :
  « driving falling rain prev=8 intensity=0.6 », 10 : 1.0) ; les ombres du soleil restent nettes. Pistes non
  vérifiées : particules en low dans les réglages du joueur ; gouttes faites autour du personnage (resté dans
  la maison) plutôt qu'autour de la caméra ; ciel pas tout à fait passé à la pluie (transition de 1 s).
  La pluie se met en dernier dans un parcours (le sol reste mouillé).

## 6. Les invites du jeu sur les captures (BOIRE, POSER, JETER, UTILISER)

Elles viennent de la sauvegarde : le personnage reste dans la cuisine, près d'objets qu'on peut utiliser, et
l'invite est dessinée par l'interface même quand la caméra est ailleurs (« Y UTILISER » au-dessus de la maison
sur la vue de la cour). Aucun réglage de l'émulateur ne les cachait.

- **Émulateur** (`gtx1080ti/banc`, fusionné dans l'exe du joueur) : `LARP_HIDE_INTERFACE=1` ne montre pas le
  plan de l'interface (avec le profil console Series S, le jeu dessine toute son interface dans un plan à
  part : invites, marqueurs, menus). Coupé par défaut. **Vérifié le 15/12 (essai de 12h51)** : plus de
  « Y UTILISER » sur la vue de la cour, plus de marqueur sur le frigo dans la cuisine. Mis dans `base_env` des
  séries de nuit.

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

1. La pluie : faire tomber les gouttes (pistes en section 5), puis un plan de pluie en fin de parcours.
2. La voiture : une sauvegarde à côté d'une voiture (section 7), ou un trajet depuis la salle de bains ; puis
   un plan « voiture » en fin de `vodka-complet` (15 à 20 s de conduite, génération d'images coupée et 4x).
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

- 15/12, 12h51-13h18 : **passage complet** `vodka-complet`, exe du joueur (bf26b09), `LARP_HIDE_INTERFACE=1`,
  rendu 0,9 : valide, **les 26 vues vues sur la planche**, 26 min 12 s, 16,3 img/s (réglages du joueur du
  jour : circulation 100 %, flou de mouvement, relief soft). Invites disparues.
- 15/12, 13h18-13h28 : `vodka-essais-banc` (sans chauffe) : météos 0 à 23 (sections 5) et caméra du jeu
  (section 4).

### Essais faits ensuite (pour mémoire, la liste d'avant)

1. `python -I tools\vodka_series.py D:\vodka-bench\series\essais-aide\essai-complet.json` (~25 min) : toutes
   les vues du parcours complet, la durée réelle d'un passage (à reporter dans `minutes_par_passage` des séries
   de nuit), les invites cachées sur les captures.
2. Recompiler vodka-bench (le parcours `vodka-essais-banc` n'est pas encore dans l'exe : toucher
   `crates\bench-core\src\defs.rs`, puis `cargo build --release -p gtavi-bench-app --bin vodka-bench`), puis
   `python -I tools\vodka_series.py D:\vodka-bench\series\essais-aide\essais-banc.json` (~10 min) : les numéros
   des météos (planche de captures, et la ligne « weather: the day patterns' types » du journal du jeu), puis
   la caméra du jeu et les premiers appuis (où est le personnage, vers où il marche).
