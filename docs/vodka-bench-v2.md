# vodka-bench v2 : lieux, heure, lieux enregistrés (état du 15/12/2026)

Note de conception : celle du joueur (hors dépôt). Branche `v2/lieux`.

## Ce qui existe

- **Parcours `vodka-lieux`** (`paths/vodka-lieux.json`, `scenarios/vodka-lieux.toml`), fabriqué par
  `python tools/vodka_lieux.py` : 13 plans fixes, 288 s. Les 9 lieux du trainer gta6master
  (`%LOCALAPPDATA%\gta6master\locations.txt`, recopiés dans l'outil) deviennent des caméras posées à leur
  place, sans téléportation ; 3 vues de près (dessous de la maison, rive du lac, sol de la forêt) ;
  midi, puis la ville à 23:00 en dernier. Le parcours standard ne change pas.
- **Lancer ce parcours** : `vodka-bench launch --scenario vodka-lieux ...` (ou `VODKA_BENCH_SCENARIO`),
  et dans une série : `"scenario": "vodka-lieux"` avec `"short": false`.
- **Enregistrer un lieu en jeu** : `python tools/vodka_lieu.py enregistrer <nom> [--heure 23:00]`, jeu en
  marche, caméra placée où l'on veut. Lecture seule de la mémoire (caméra rendue et angle de vue, par les
  adresses de la carte caméra). `lire` affiche la caméra, `liste` les lieux. Puis
  `python tools/vodka_lieux.py --mes-lieux` fabrique `paths/vodka-mes-lieux.json` (10 lieux au plus) ;
  recompiler l'exe (les parcours sont dans l'exe), puis `--scenario vodka-mes-lieux`.

## Essai en jeu (15/12/2026, 00h46-00h59)

Série `D:\vodka-bench\series\v2-essai` (1 passage, base, exe de cette branche) : code 0, valide,
21,8 img/s, 13 min. Caméras lues pendant le passage aux positions calculées (repère et cap vérifiés : vues
conformes aux captures BenchVI du 14/12). Img/s par vue : maison de près 16,7 ; aéroport 27,0 ; route 27,5 ;
lac 17,1 ; rive de près 19,5 ; forêt 15,7 ; sol de forêt de près 24,1 ; montagne 20,5 ; mer 24,1 ;
boîte 32,7 ; boîte dedans 23,3 ; ville 18,0 ; ville de nuit 17,5. Planche : `stills\contact.jpg` du passage.
À corriger au prochain parcours : la vue « boite » montre l'entrée de la boîte (dedans, sombre), pas le
dehors ; le titre le dit à tort. L'intérieur « boite-dedans » se charge bien sans le personnage.

## Format `lieux.json` (pour la page F10 « Benchmark »)

`<dossier des données>\lieux\lieux.json` (`D:\vodka-bench\lieux\lieux.json`), UTF-8 :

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
- `heure` : `HH:MM` ou `null` (midi). `meteo` : réservé (nom de météo, quand vodka-bench saura la figer).
- Un lieu de même nom remplace l'ancien. Noms : lettres, chiffres, `-`, `_` (F10 : `lieu-01`, `lieu-02`...).

## Ce qui reste à faire

1. **Page F10 « Benchmark » dans l'émulateur** (fork `pascalvodka-gtx1080ti`, recompilation, pas faite) :
   réglage d'activation sur la page GTX 1080 Ti, coupé par défaut ; bouton « Enregistrer ce lieu » qui
   écrit une entrée de `lieux.json` comme ci-dessus (l'émulateur lit déjà la caméra à chaque image ; nom
   automatique `lieu-NN`, heure du jeu) ; liste avec « supprimer » ; « Lancer » qui écrit une série
   (`"scenario": "vodka-mes-lieux"`) et appelle `python tools\vodka_series.py <série>` après fermeture du jeu.
   Modèle : la page « Controls » (boutons et ligne de message).
2. **Parcours hors de l'exe** : aujourd'hui un parcours neuf demande de recompiler. Piste : `--scenario`
   accepte déjà un chemin de fichier `.toml` (Source::find lit un fichier existant tel quel) ; à vérifier
   (nom du dossier de passage, chemin du parcours dans le scénario).
3. **Météo figée** : la carte caméra n'a pas de section `weather` (vodka-bench sait déjà écrire une météo
   nommée si la carte en a une : `MapWeather`, champs et octets). L'émulateur (`weather.rs`, correctif de
   sov87) ne pose pas de valeurs : il appelle des fonctions du jeu (`start_overtime_weather(type, durée,
   persistance)`, `clear_forced_weather`) depuis ses détours. Depuis l'extérieur, il faudrait soit trouver
   les octets d'une météo forcée et persistante (à relever en mémoire avant/après un changement par le
   trainer), soit passer par le trainer (noms `am_clear` / `am_rain`, vérifiés le 13/12 dans BenchVI).
   La pluie en dernier (le sol reste mouillé).
4. **Voiture** : trainer gta6master attaché sans fenêtre (comme BenchVI : `zion2`, moteur, tâche 23),
   en dernière scène.
5. **Parcours enregistré** (début / fin, 10 positions par seconde) : même fichier, une liste de positions.
