# vodka-bench

**vodka-bench** est un dérivé (fork) de **GTAVI-Bench 1.0.27** (Kiloutre et les auteurs de
GTAVI-Bench, GPL-3.0-or-later : tout le mérite du banc lui-même leur revient), adapté au fork
PascalVodka pour GTX 1080 Ti. Licence inchangée : GPL-3.0-or-later (`LICENSE`). Avis de
modification : `NOTICE` et `CHANGELOG.md` (section vodka-bench). Le code garde ses noms internes
(`gtavi-bench-app`, `bench-core`...) ; seuls le nom visible et l'exe changent.

Ce qu'il ajoute :

- **Profil `vodka`** (variante de `adapters/larp.toml`) : reconnaît `vodka.exe` directement
  (PascalVodka et VODKA), sans copie renommée en `larp.exe`.
- **Relevé image par image** sur les PC où Bench ne lit pas les événements d'affichage : le profil met
  `LARP_HITCH_MS=1`, le port écrit alors une ligne `hitch: <ms> ms between presents` par image dans son
  journal, et le rapport la lit comme relevé par image (type `larp-hitch`, `crates/bench-core/src/framelogs.rs`).
  Médiane, centiles, 1 % bas et saccades sont alors réels, plus des moyennes de 5 s.
- **Écart d'image à la base** : `vodka-bench quality <passage> --reference <passage>` mesure la
  distance des captures d'un passage à celles d'une référence (SSIM et écart moyen de luminance, plan
  par plan, caméra et heure figées). **Ce n'est pas une qualité** : une image meilleure que la base
  (des ombres que la base n'a pas) s'en écarte autant qu'une moins bonne. `--sheet <fichier.jpg>`
  écrit une planche base contre configuration pour juger à l'œil. Les deux passages gardent leurs
  données brutes (`--keep-raw`).
- **Captures pleine taille** (`--full-stills`, par défaut dans les séries) : les plans à caméra fixe
  gardent aussi leurs captures à la taille de sortie du jeu (`data\stills-full\`, 1920x1080, JPEG 0,95
  sans sous-échantillonnage des couleurs, environ 1 Mo chacune), écrites après le passage, jamais
  pendant la mesure. `quality` s'en sert quand les deux passages les ont (sinon les captures réduites
  1280x720, qui cachent une partie du flou d'un agrandissement FSR).
- **`--port-env`** accepte aussi les réglages du préréglage (`LARP_UPSCALER_SCALE`, `LARP_UPSCALER`...),
  les valeurs simples du profil (`LARP_HITCH_MS`...) et les pourcentages (`LARP_DRAW_SCALE=80%` ;
  `%VARIABLE%` reste refusé : jamais un chemin).
- **Dossier des données** au choix de l'utilisateur (ci-dessous), jamais un dossier synchronisé.
- **Réglages de jeu du joueur** : `--settings-from <settings.ini>` copie le fichier du menu F10 du
  joueur (`<port>\data\<titre>\settings.ini`) dans le dossier de données du passage avant le lancement ;
  l'original n'est que lu. Les variables (préréglage, base, configuration) passent avant lui.
- **Séries pour une IA** et **rapport HTML** : `tools/vodka_series.py` et `tools/vodka_rapport.py` (ci-dessous).
- **v2 : le parcours complet** `vodka-complet` (26 vues, environ 26 min par passage), des lieux enregistrés
  depuis le jeu et un **rapport vue par vue** (ci-dessous, et [docs/vodka-bench-v2.md](docs/vodka-bench-v2.md)).

## Dossier des données

Le cache de shaders du port pèse 2 à 3 Go en quelque 100 000 fichiers, et un passage 15 à 25 Mo.
Ils vont dans un seul dossier, choisi une fois : `<dossier>\resultats\` (passages et cache, qui reste
chaud d'une série à l'autre) et `<dossier>\series\`.

```
python tools\vodka_series.py --dossier-donnees D:\vodka-bench     (ou : vodka-bench donnees D:\vodka-bench)
python tools\vodka_series.py --dossier-donnees                    montre le réglage
```

Le réglage est écrit dans `%LOCALAPPDATA%\vodka-bench\donnees.json` (`{"dossier": "D:\\vodka-bench"}`) ;
la variable `VODKA_BENCH_DATA` passe avant lui. Sans réglage, une série lancée à la console demande le
dossier et dit la place nécessaire ; sinon elle s'arrête avec un message, sans lancer de passage
(de même `vodka-bench launch --run` sans `--output`). Refusés : Documents, OneDrive, et tout chemin
qui contient « Synology » ou « Drive ». Avant une série, la place libre est vérifiée (3 Go pour un
cache absent, 25 Mo par passage).

## Lancer une série (sans personne devant le PC)

```
python tools\vodka_series.py <serie.json>                  # la série ; --dry-run : montre l'ordre sans lancer
python tools\vodka_series.py <serie.json> --resume-paused  # si la série a été tuée : reprend les programmes mis en pause
python tools\vodka_series.py <serie.json> --recalcul       # écarts d'image, empreinte de scène et résumé à nouveau, sans jeu
python tools\vodka_series.py <serie.json> --rapport        # <série>\rapport.html, sans jeu (écrit aussi à la fin de chaque série)
```

Exemple : `tools/exemple-serie.json`. Chaque configuration = la base (les réglages du lanceur du
joueur, lus dans `Run-Pascal.cmd` par `"base_from"`, ou une table `"base_env"`) + ses propres `LARP_*`
(`"env"`), avec un `"titre"` et une `"description"` facultatifs pour le rapport. Une configuration sans
`"env"` autre que la base est un **témoin** : il mesure la dérive, et le rapport le compte dans la base.
Autres clés : `"settings_from"` (le `settings.ini` du joueur), `"repeats"` (2), `"warmup_pass"`,
`"short"`, `"full_stills"` (vrai par défaut), `"quiet"`, `"retries"`, `"pass_timeout_s"`,
`"wait_for_game_s"`, `"output"` et `"bench_output"` (sinon le dossier des données),
`"forbidden_output"`, `"exe"`, `"reference_run"`.

Ordre alterné (base, B, C... puis ...C, B, base), un premier passage de chauffe non compté, chaque
passage = `vodka-bench launch ... --short --keep-raw --full-stills --warm-then-run --run` dans son propre
processus, relancé une fois s'il échoue. Le jeu ne démarre pas tant qu'un `vodka.exe`, `larp.exe` ou un
banc tourne (attente, puis arrêt de la série). Une série relancée après un plantage reprend au premier
passage manquant (`--fresh` : tout refaire).

**Mode calme** (par défaut) : les programmes de `tools/calme.json` sont suspendus (jamais tués) pendant
la série et repris à la fin, même en cas d'erreur ; les services listés sont arrêtés seulement si Windows
le permet sans droits administrateur (sinon c'est noté) ; mode d'alimentation « Performances élevées »,
remis comme avant. Ce qui a été mis en pause et ce qui tournait encore est écrit dans le résultat.

Résultats : `<dossier des données>\series\<nom>\` : `series.json` (tout), `config-<nom>.json` (une par
configuration), `passes-json\` (un par passage), `quality\` (écart d'image de chaque passage),
`planches\` (base contre configuration), `logs\`, `series-log.txt`, `rapport.html` et `img\`.
Les dossiers de passage restent dans `<dossier des données>\resultats\`.

Par configuration : img/s moyen et médian, 1 % bas, ms au 99e centile, saccades (>50 ms, >100 ms),
img/s sur les plans à caméra fixe, température et fréquence de la carte par passage, validité, et
`vs_base.verdict` : « ecart reel » ou « bruit » (règle écrite dans le fichier), plus :

- **`ecart_image_base`** = 1 - SSIM contre le premier passage compté de la base (0 = même image), sur
  les plans à caméra fixe et sans circulation (`paths/standard.json` : house-yard-wide, swamp-aerial,
  swamp-village-wide ; 2 plans en `--short`). `vs_base.ecart_image_plancher` est l'écart des autres
  passages de la base (mêmes réglages : personnage, invites du jeu, météo) ;
  `ecart_image_au_dela_du_plancher` la différence. Le détail par plan reste dans `quality\`.
  L'ancien nom (`quality_ssim`, « perte de qualité ») est abandonné : le 14/12, les ombres une image
  sur trois donnaient 0,65 de SSIM sur la cour avec une image meilleure (des ombres au loin que la
  base n'avait pas). Les anciens fichiers de passage se relisent, et `--recalcul` les réécrit.
- **`vs_base.empreinte_scene`** : objets dessinés par image (`N draws/frame` des lignes de 5 s du
  port), plan par plan, contre la base ; **alerte au-delà de 10 %** d'écart, comme le banc de
  PascalVodka 0.8.2 entre deux passages : la scène dessinée n'est pas la même (réglage qui élimine
  des objets, chargement du décor pas fini). Le 14/12 : ombres une image sur trois, +17,6 % dans la
  cuisine (les cascades lointaines dessinent à nouveau les maillages).

### Le rapport de série (`rapport.html`)

Toujours la même forme : (1) introduction, date, passages, base et réglages du jeu, puis un tableau de
tout ce qui a été testé (réglage, variable, ce qu'il fait, tiré de
[docs/reglages-a-essayer.md](docs/reglages-a-essayer.md), résultat en un mot, écart en %) ; (2) une
section par réglage notable, avec un tableau par plan : la base (passages de base et des témoins, avec
leur fourchette), la configuration, l'écart, « au-dessus de toute la base » ou « dans l'écart de la
base » ; (3) la page reste en texte seul : un bouton par section ouvre une visionneuse plein écran
(onglets de plan, interrupteur base/configuration au même endroit avec la barre d'espace, loupe x2,5,
plein écran) ; (4) les limites. Les images sont copiées dans `img\`, en chemins relatifs : le dossier se
déplace d'un bloc. « Gain réel » : plus de 3 % et au-delà du bruit ; « petit gain » ou « perte » :
sous ce seuil mais au-delà de toute la base sur la plupart des plans.

Pression de touches : le profil `vodka` n'appuie sur A que de 10 s à 300 s après le lancement (le
profil larp d'origine appuyait pendant 4 h, mesures comprises : un menu du jeu ouvert par un appui
est apparu sur des captures). Avec un cache de shaders chaud, le monde est atteint en 66 à 202 s.
Avec un cache froid, l'écran titre peut ne pas être passé à temps : faire un premier passage avec
le lanceur GTAVI-Bench ou relancer.

Catalogue des réglages : [docs/reglages-a-essayer.md](docs/reglages-a-essayer.md).

### v2 : toutes les vues dans chaque série (15/12/2026)

Le détail : [docs/vodka-bench-v2.md](docs/vodka-bench-v2.md).

- **Le parcours complet** : `"scenario": "vodka-complet"` et `"short": false` dans la série. 26 vues, 599 s de
  parcours : les 10 vues du parcours standard (inchangées), 13 lieux (dessous de la maison, aéroport, route, lac,
  rive du lac, forêt, sol de la forêt, montagne, mer, boîte dehors et dedans, ville à midi et à 23 h) et 3 caméras
  qui filent (forêt, lac, côte), mesurées à part comme des tests de chargement. **26 min 12 s par passage**,
  mesurées le 15/12 sur une GTX 1080 Ti (rendu 0,9 ; chargement, parcours de chauffe et parcours mesuré compris) :
  une série de 5 configurations à 3 passages, plus la chauffe (16 passages), dure environ 7 h. Un passage pèse
  environ 75 Mo dans `resultats\`.
- **Les règles d'une série** : toutes les vues, jamais `--short` (4 vues ne permettent pas de conclure : un réglage
  peut gagner dans un intérieur et rien ailleurs) ; au moins 3 passages par configuration, une chauffe et un
  témoin. Pour tenir le temps, on enlève des configurations, jamais des vues ni des passages.
- **Le rapport vue par vue** (section « Vue par vue » de `rapport.html`, aussi `vues.csv`) : pour chaque vue, la
  référence est la moyenne de tous les passages réglés comme la base (base et témoin), avec leur mini et leur
  maxi ; chaque configuration y a son écart et le mini et le maxi de ses propres passages (vert : tous au-dessus ;
  rouge : tous au-dessous ; gris : dans le bruit sur cette vue). Pour les caméras qui bougent : à-coups et 1 % bas.
- **Lire les résultats** : pour un réglage seul, seul un écart de plus de 3 % et au-delà du bruit compte (le même
  réglage mesuré deux fois varie jusqu'à environ 2,5 % sur un passage ; dans la cuisine, la base et le témoin
  allaient de 21,1 à 24,1 img/s). Mais **les petits coûts s'additionnent** : une perte de 1 % reste une perte, à
  compter dans le total, et des réglages gratuits un par un se mesurent aussi **ensemble** (une configuration
  « tout ensemble »). Ne dire « rien à gagner » qu'après avoir regardé chaque vue.
- **Réglages du jeu par configuration** : `"settings_set": {"clé": "valeur"}`, sur le fichier du joueur
  (`settings_from`) tel qu'il est le soir même. `"fin_avant": "09:00"` : aucun passage ne commence s'il ne finit
  pas à l'heure (`"minutes_par_passage"` tant qu'aucun passage n'est fait).
- **Options d'émulateur facultatives, qui n'existent que dans le fork GTX 1080 Ti**
  ([vp-fraps/pascalvodka-gtx1080ti](https://github.com/vp-fraps/pascalvodka-gtx1080ti)), ni dans PascalVodka ni
  dans VODKA :
  - `LARP_HIDE_INTERFACE=1` (dans `"base_env"`) : l'interface du jeu n'est pas montrée, donc plus d'invites
    (« Y UTILISER ») sur les captures. Elles viennent de la sauvegarde du banc, qui laisse le personnage dans la
    maison, près d'objets utilisables ;
  - `LARP_WEATHER_FORCE` / `LARP_WEATHER_FORCE_FILE` : une météo forcée, par `"meteo": <numéro>` sur un plan d'un
    parcours (la série écrit le fichier) ;
  - `LARP_INPUT_SCRIPT` avec repère : les appuis de manette des segments `"game"` (caméra rendue au jeu).

  Le parcours complet n'en a pas besoin : sans elles, il tourne de même, mais les invites peuvent rester sur les
  captures, et la météo est celle de la sauvegarde.

### Durées et limites connues (14/12/2026)

- Un passage court (`--short`, 4 plans, avec préchauffage dans le même processus ; abandonné depuis la
  v2, voir plus haut) dure environ 9 minutes, du lancement à la fermeture du jeu. En 2 h 30 : une quinzaine de passages, par exemple
  base + 3 configurations, deux tours (8 passages) et une chauffe.
- Pendant un passage, la carte monte à 84-86 °C et sa fréquence varie de 1 340 à 1 800 MHz : d'où
  l'alternance et le relevé de température par passage et par plan (`gpu`, `gpu_sampled`).
- Répétabilité mesurée (passages courts, réglages du lanceur, mode calme) : deux passages identiques
  diffèrent de 1,6 % (18,16 / 18,45 img/s) à 7 % (17,28 / 18,50) en moyenne sur les 4 plans, surtout à
  cause du plan en mouvement (kitchen-dolly) et du plan de streaming ; sur les plans à caméra fixe, de
  0,6 à 2,5 %. D'où `fps_static_shots` et un second verdict `vs_base.static_shots`, plus fiables ;
  prévoir au moins 2 passages par configuration et ne croire qu'à des écarts de plus de 3 %.
- Écart d'image entre passages réglés comme la base (série essais-1412, captures réduites) : 0,08 à
  0,13 sur les plans fixes sans circulation ; le personnage et les invites du jeu changent d'un passage
  à l'autre. Un écart ne compte que nettement au-dessus, et il ne dit pas si l'image est meilleure.
- Coût du relevé image par image (`LARP_HITCH_MS=1`) : non mesurable, sous le bruit (moins de 2 %).
- Les services (indexation, SysMain, BITS) ne s'arrêtent pas sans droits administrateur : la série
  le note (`quiet.services[].why`) et continue.
- Le relevé par image vient des lignes `hitch:` du journal du port ; le pilotage du banc (attente du
  monde, plans prêts) reste sur la ligne de moyenne de 5 s. Les nombres de `frames` de la série
  comptent les 4 plans ; le résumé de Bench (`bench_summary`) laisse de côté le plan de circulation
  rapide (streaming).
- Avertissement `NV_SHADER_HEAP_DEFAULT` : le tas de shaders NVIDIA de `vodka.exe` est au défaut du
  pilote (512 Mo). Sans effet constaté ; à régler par le joueur s'il le souhaite (NVIDIA Profile Inspector).

### Pas encore vérifié en jeu (14/12/2026, soir)

Vérifié par les tests (Rust et Python), par `--dry-run` et en recalculant la série essais-1412 sur ses
passages existants ; à voir au prochain passage réel :

- les captures pleine taille (`stills-full\`) : écrites à la fin du passage, taille et poids réels,
  temps ajouté après la mesure ;
- `--settings-from` : que le port relise bien la copie du `settings.ini` (et ce qu'il en réécrit), et
  que le préréglage passe avant (agrandisseur, génération d'images) ;
- `LARP_DRAW_SCALE=80%` passé au port et lu par lui (le refus est corrigé, l'effet n'est pas mesuré) ;
- la visionneuse du rapport généré (reprise telle quelle du modèle testé dans Chrome ; non ouverte
  dans un navigateur ici).

---

*Ce qui suit est le README d'origine de GTAVI-Bench.*

<p align="center"><img src="docs/media/darner-run.gif" alt="A full GTAVI-Bench run (16 shots) on the Darner layer, 20x speed" width="560"></p>

<p align="center"><img src="docs/media/arbor-result.png" alt="GTAVI-Bench result image from a PortWatch run on the Arbor build" width="560"></p>

# GTAVI-Bench

GTAVI-Bench is a benchmark for ports that run the Xbox Series build of
GTA VI on Windows. It starts the game with a settings preset, films 16 camera shots in the same
house and street every time, and writes a report with frame times, memory use and a video. Two
runs of the same preset can then be compared fairly.

The program contains no game files and does not download any. You bring your own copy of the
game and your own port.

## What you need

- Windows 10 or 11, 64-bit.
- Your own copy of the game and a port to test.

Nothing else is needed: frame times, memory, GPU memory and GPU engine use work out of the box.
Counts of displayed and generated frames (frame generation) are captured by the tool itself when
you run it as administrator or your account is in the "Performance Log Users" group (add it in
Computer Management, then sign out and in). Otherwise the run still works and the report says
those counts were not measured. PresentMon is not needed: Bench uses one only when you set its path
(Advanced, or `[collectors] presentmon_path`), and it needs the same rights. `nvidia-smi`
only adds the whole card's load (used for the bottleneck line), clocks, temperature and power. As administrator, Bench also writes a frame-time log
in PresentMon's format (`frame-time-log.csv`) without PresentMon installed.

## Quick start

1. Download `GTAVI-Bench.exe` from the **Releases** page. It is one file. Nothing else is needed.
2. Double-click it. The launcher opens.
3. Set these, top to bottom:
   - **Port**: the port's folder or its `.exe`. The box starts empty each time. A coloured
     label tells you whether the port is recognised and supported. **Run** is greyed out while the
     layer is checked, and stays greyed out for a port the tool does not support. A downloaded
     release works too: extract the archive and choose the extracted folder. The tool finds the
     port's `.exe` inside it and never runs the release's own launcher or scripts.
   - **Game folder**: the folder that holds `game_scarlett_master.exe`.
   - **Preset**: the settings the run uses. **PortWatch** is the default (see below). The built-in
     presets are locked, so runs stay comparable. To change a setting, press **Change...**, then make a custom preset from a locked
     one. Reports name the preset it came from.
   - **Results folder**: where reports go. The default is shown in the box.
   - **Show overlay on the game**: a small panel on the game with the shot, the time left and live
     numbers. It is on by default.
   - **Record a video of the game window**: saves a recording of the game window as `video.mp4` in
     the run's folder, with a still picture of each shot. It is off by default: tick it to record.
   - **Short run: 4 of the 10 scenes**: measures only Kitchen, House yard, Busy road (streaming)
     and Swamp village, in about a third of the time. Its results compare only with other short
     runs. It is off by default. From the command line, add `--short`.
4. Press **Run**. Do not touch the keyboard or mouse while it runs. The tool sends the one key press
   the title screen needs, and nothing else.

The benchmark game save is built in. The tool copies it into each run. It never touches your own saves.

## What a run does

1. It checks the machine (free memory, other heavy programs) and notes what it finds in the report.
   It never closes any of your programs.
2. It starts the game through the port in the background, muted, and presses the button on the
   title screen once. Arbor-mix's release exes (locked builds) take that press through a
   key file Bench names in a lower-case variable; if a build does not take it, the tool tells you to
   press A yourself.
3. When the world has loaded, it plays the benchmark: **16 shots**, 226 seconds in all. There are
   indoor and outdoor shots, still and moving ones, with the time of day fixed at noon. Each shot
   is measured for 12 seconds after a short settling time. Loading takes as long as the game takes
   to load. The benchmark itself takes about 4 minutes.
4. It closes the game, builds the report and prints where it is.

### Shaders and your processor

- **No port builds its whole pipeline book through GTAVI-Bench.** The warm-up is an in-game pass
  over the benchmark route: the port builds only the pipelines the route uses. Where a port can
  build its own list of the pipelines it used before, that list goes first. Arbor-mix's locked
  builds would build every pipeline before their window opens; GTAVI-Bench writes the port's
  "already preloaded" mark in its own private folder for the port (never yours) before each
  launch, so they skip it. The launch plan says so.
- **No port translates all the game's shaders before launch either** (1.0.17). Every port
  translates a shader the first time the game uses it, so the in-game warm-up route translates
  the ones the benchmark needs. A shader first used during a measured shot is counted and shown
  as a warning on that shot (`SHADERS_TRANSLATED_DURING_MEASUREMENT`), never a reason to drop it.
- **Processor limit.** Until the game window opens, the port and the pre-launch shader commands
  get at most the share of your processors set by **Preload jobs** in Settings > Advanced (half
  your logical processors by default, `--preload-jobs N` in the CLI). The limit is lifted when the
  window opens: the warm-up route and the measured shots run without it. If Windows refuses the
  limit, the run goes on with a warning.

## The PortWatch preset

The **PortWatch** preset follows the PortWatch test criteria: the game draws a **3840x2160**
output with the upscaler on **Quality** (DLSS Quality on NVIDIA, FSR Quality on AMD, XeSS
Ultra Quality on Intel; the tool picks the row from your main graphics card), and the evidence is a
3840x2160 picture of the game in the world with the fps on it.

- **Before the run** the tool checks that the game can draw at 3840x2160. Most layers draw at the
  size of your Windows desktop. If your desktop is smaller, the launcher says so under the preset
  as soon as the port is picked, **Run** is greyed out, and the message tells you what to do: turn on your driver's supersampling (NVIDIA DSR 2.25x DL on a 1440p screen,
  4.00x on a 1080p screen; AMD Virtual Super Resolution), set Windows' display resolution to
  3840x2160, run, then set it back. **GTAVI-Bench never changes your display settings.**
- **After the run** the run folder holds `portwatch-evidence.png`: the game window at full
  resolution (not the desktop, not the video), with a stamp in the top-left corner such as
  `GTAVI-Bench · 33.6 fps average · DLSS Quality · 3840×2160`. On a smaller desktop the picture is
  the game window, which Windows scales down from the port's 3840x2160 output: the report notes it
  (`PORTWATCH_OUTPUT_NOT_4K`, info), and what decides is the port's internal resolution, read from
  its log (2560x1440 for Quality) and added to the stamp. Check the file's size
  in Explorer (Properties, Details) and post it yourself: the tool posts nothing anywhere.
- **Before the run** the tool also checks the upscaler: the port must be able to set exactly the
  upscaler and mode of your card's row. It never uses another mode instead (no FSR Balanced for
  FSR Quality, no XeSS Quality for Ultra Quality). If the port cannot, the run does not start and
  the message says why, for example "This port (victory profile): DLSS only, needs an NVIDIA GPU"
  or "its XeSS has Quality, Balanced and Performance, not Ultra Quality". `GTAVI-Bench layers` lists
  each profile's upscalers and the graphics cards its source names.

  | Card | Ports the tool can run PortWatch on | Refused (reason) |
  |---|---|---|
  | NVIDIA (DLSS Quality) | VIctory and kilo-nvidia (`victory`, `victory-menu`, `victory-intel`), Darner, sixmoon, longroad, blackbebe, HITMAN-V7, mandy/kuma and jaxe (`leonida`, `jaxe`) | ReVIctory, the AMD FSR 4K forks, jaxe's AMD release, VIctory-xmem, VIctory-Intel-Arc, and unknown forks of the environment-only lineage (`victory-env`, `victory-base`): no DLSS the tool can set |
  | AMD (FSR Quality) | ReVIctory (FSR through `VICTORY_FSR_4K`, AMD's FidelityFX files found by the tool), the AMD FSR 4K forks (`victory-fsr4k`: VIctory-AMD-UM, Belobug, 7900XTX, amd-xen, Northstar), VIctory-xmem (Linux only), jaxe's AMD release (`jaxe-amd`: FSR through `JAXE_FSR_4K`); AMD's files are looked for in `fidelityfx` or `ffx` beside the port | every DLSS-only layer, kilo-nvidia included; longroad and leonida (they run on AMD with the game's own upscaling, which is not FSR Quality) |
  | Intel (XeSS Ultra Quality) | VIctory-Intel-Arc (`victory-xess`, a build with its `xess` feature) | VIctory-INTEL (XeSS without Ultra Quality), every DLSS or FSR layer |

  None of the AMD or Intel paths has been tested on an AMD or Intel card or in game: they come
  from reading each port's source. Generic and unknown ports are not checked (their settings are
  flagged `SETTINGS_UNCONTROLLED`).

## Where the results go

Each run gets its own folder under `Documents\GTAVI-Bench` (or the folder you chose). **Open
results folder** in the launcher opens it. The folder's name starts with the date and time, then
the port (`20261204-093709-kilo-nvidia-landing13-standard-series-x-default`). It holds, with
`<run>` standing for `GTAVI-Bench <layer>` (for example `GTAVI-Bench kilo-nvidia-landing13`):

- `<run>.html`: the whole result in one file. Open it in a browser. It holds the score and how it
  is computed, the port, every number, the frame-time charts and the shots' pictures. The report
  JSON is embedded in it.
- `<run>.png`: the result image, ready to share. On the results screen, **Copy image** puts it on
  the clipboard and **Save image…** saves it wherever you like.
- `<run>-mosaic.jpg`: all the shots' pictures on one sheet. On by default; untick **Save one
  picture with a screenshot of every shot** on the main screen (or pass `--no-mosaic`) to skip it.
- `frame-time-log.csv`: the frame-time log of the measured shots in PresentMon's CSV format, for
  sites that take a PresentMon, CapFrameX or OCAT log. Bench writes it from its own capture of the
  game's presents, so PresentMon doesn't need to be installed, but only when Bench runs as
  administrator (or your account is in "Performance Log Users"); otherwise there is no log and
  the HTML says so. If your own PresentMon measured the run instead, its CSV is copied here as it
  wrote it. The HTML links to it ("Frame-time log (PresentMon format)"), and it is never deleted
  with the raw files. See [below](#the-frame-time-log-presentmon-format) for its columns.
- `data\`: the raw files, deleted once the HTML has been written and checked. They are kept in
  these cases:
  - **Raw data** is ticked in Settings > Advanced;
  - the run failed or is invalid (the results screen says why);
  - for the video alone, when **Record a video of the game window** was ticked:
    `data\video.mp4` stays, with `video-markers.json` (where each shot starts in the video).

  The raw files are:
  - `report.json`, in a documented format (`schema/report.schema.json`);
  - `summary.md`, the same in plain text, with a category table (indoor/outdoor, static/moving,
    whole run) and one row per shot;
  - the stills and the raw logs.

To get the image again from a run, use `GTAVI-Bench.exe report --from <run>.html --image`.

### The frame-time log (PresentMon format)

`frame-time-log.csv` holds every present of the game's main swap chain (the one the report's frame
times use) from the first measured shot's start to the last one's end, a few minutes. It is
written the way PresentMon 2.6.0 writes its "1.x metrics" CSV (`--v1_metrics` with its default
tracking), checked against a genuine PresentMon file of the same run: UTF-8 with a byte-order
mark, CRLF line ends, every time with 14 decimals, and these columns in this order:
`Application,ProcessID,SwapChainAddress,Runtime,SyncInterval,PresentFlags,Dropped,TimeInSeconds,msInPresentAPI,msBetweenPresents,AllowsTearing,PresentMode,msUntilRenderComplete,msUntilDisplayed,msBetweenDisplayChange,msFlipDelay,msUntilRenderStart,msGPUActive,msSinceInput`.

- Measured by Bench: the port's exe name and process ID, the swap chain's address, the runtime
  (`DXGI`, or `Other` for a port that presents without DXGI), the sync interval and present flags
  of each Present call, `Dropped` (1 for a present that never reached the screen),
  `TimeInSeconds` (from the file's first present), `msInPresentAPI` (how long the Present call
  took), `msBetweenPresents` (the frame time), the presentation mode in PresentMon's words (for
  example `Hardware: Independent Flip`, `Composed: Flip`), `msUntilRenderComplete` (from the
  call until the GPU finished the frame's present packet), `msUntilDisplayed` (from the call to
  the screen) and `msBetweenDisplayChange` (from the previous displayed present).
- Derived: `AllowsTearing` is 1 for a hardware flip that went to the screen at once, without
  waiting for a vertical sync.
- Not measured, written as PresentMon writes "nothing": `msFlipDelay`, `msUntilRenderStart`,
  `msGPUActive` and `msSinceInput` are 0 (Bench does not follow the GPU's work or input), and so is
  `msUntilRenderComplete` when the GPU's end of the frame was not seen; a dropped present has 0 in
  `msUntilDisplayed` and `msBetweenDisplayChange`; an unknown sync interval is -1 and an unknown
  mode is `Other`.
- The display columns (`Dropped`, `msUntilDisplayed`, `msBetweenDisplayChange`) use Bench's own
  display time, which differs from PresentMon's by design: for a game composed by the desktop
  compositor, Bench takes the moment the compositor confirms the frame, PresentMon the later
  scan-out of the compositor's own frame (on a 60 Hz screen about 9 ms later at the median). The
  frame times (`msBetweenPresents`) and the call times match PresentMon's to the microsecond.

With **Raw data** kept, `data\frame-time-log-full.csv` holds the whole capture in the same format.

## The score

The big number is **playable %**: the average frame rate against 30 fps. 30 fps is 100 %
playable, 60 fps is 200 %. The **score** (1000 points = the 30 fps reference) combines five parts:

| Part | Weight |
| --- | --- |
| frame rate | 40 % |
| smoothness | 25 % |
| memory | 10 % |
| loading | 10 % |
| streaming | 15 % |

Each part gets a word for its points: EXCELLENT (1400 and up), GOOD (1000 and up), MEH (700 and
up), POOR (400 and up) or BAD.

- A part that could not be measured says "not measured". It never counts as 0, and the total is
  then marked *partial*.
- An invalid run is marked *provisional*.
- The HTML explains every number and its reference.

The port's name on the image comes from the exe. To use your own name for a build, type it in
**Port name** under the port field; it is remembered for that exe.

## Reading the report

- **Validity** comes first. A report is valid when nothing invalidated it. A flag such as
  `HOST_LOAD` (the PC was busy) or `SHADER_CACHE_NOT_WARM` explains why a result may be off. An
  invalid shot is marked, and the other shots still count.
- **Frame times** are given per shot and for the whole run: median, 1% and 0.1% lows, percentiles
  and how many frames took 50, 100, 250 and 1000 ms or more. Stutter is counted separately.
- **Memory** is the game's own process (private commit, working set), with the port counted in it.
  Machine-wide numbers are listed apart as context and never as the game's use.
- **Compare two runs** with `GTAVI-Bench.exe compare base\report.json candidate\report.json`. It
  prints a per-shot table and warns when the difference is within normal noise.

## Windows warns about the exe

The exe is not signed. Windows SmartScreen may say "Windows protected your PC". Click
**More info**, then **Run anyway**.

To check that your download is the released file, compare its hash with the line for
`GTAVI-Bench.exe` in the release's `SHA256SUMS` file:

```
Get-FileHash .\GTAVI-Bench.exe -Algorithm SHA256
```

## Updates

**Check for updates** in the launcher asks GitHub for the newest release. If you say yes, it
downloads `GTAVI-Bench.exe`, checks it against `SHA256SUMS`, starts it once to make sure it runs,
and only then replaces the old file (kept as `GTAVI-Bench.exe.old` until the next start). Nothing
is installed without your answer.

## Privacy

Nothing is uploaded. The tool has no accounts and no telemetry. The only network use is the
update check, and it talks to GitHub only. Reports hold no user name and no computer name.

## Command line

The same exe runs commands: `GTAVI-Bench.exe selftest`, `validate report.json`,
`summarize report.json`, `compare a.json b.json`, `detect <port folder>`, and more (`--help`).
It is a windowed program, so a shell does not wait for it. In PowerShell use
`Start-Process -Wait -NoNewWindow .\GTAVI-Bench.exe selftest`. In cmd use
`start /wait GTAVI-Bench.exe selftest`.

## For developers

Building from source, the project layout and the port profiles are in
[docs/DEVELOPING.md](docs/DEVELOPING.md). The design is in [docs/DESIGN.md](docs/DESIGN.md). To make
a release, follow [scripts/release-checklist.md](scripts/release-checklist.md). Changes are listed
in [CHANGELOG.md](CHANGELOG.md).

## Licence

GPL-3.0-or-later. This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version. It is distributed WITHOUT ANY
WARRANTY; see [LICENSE](LICENSE) for the full text.

The result image uses the Inter typeface (Inter 4.1, copyright The Inter Project Authors),
licensed under the SIL Open Font License 1.1, and DejaVu Sans (Bitstream Vera licence); see
[NOTICE](NOTICE).
