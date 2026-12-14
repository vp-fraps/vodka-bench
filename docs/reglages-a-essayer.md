# Réglages à essayer (PascalVodka, GTX 1080 Ti)

Catalogue pour les séries de `tools/vodka_series.py`. Chaque réglage se passe dans une configuration
comme variable `LARP_*` (`"env": {"LARP_X": "valeur"}`), par-dessus la base (les réglages du lanceur
du joueur, `Run-Pascal.cmd`). Lu dans le code du fork (`larp-game/src/settings.rs` : page F10 ; et
les variables lues par `larp-gpu` / `larp-hle`). « Effet attendu » est ce que dit le code ou ses
notes ; la colonne « Ce qu'il fait » du rapport de série (`--rapport`) reprend la première phrase.
Première série mesurée le 14/12/2026 (`essais-1412`, résumé plus bas).

Colonne « quand » : **Now** = pris en compte en jeu ; **Start** = lu au démarrage (shaders traduits
avec : le premier passage après un changement refait des pipelines, d'où le préchauffage de chaque
passage) ; **Reset** = au prochain changement de taille.

## Base actuelle (Run-Pascal.cmd)

`LARP_UPSCALER=fsr`, `LARP_UPSCALER_SCALE=0.9`, `LARP_SHARPENING=0.5`, `LARP_TEXTURE_DETAIL=0`,
`LARP_SKIP_SHADOW_MESH=far`, `LARP_SKIP_PIPELINES=f22a76fcb967ee59,b58eb3ca6ee46427,f607780aa8e502d0`,
`LARP_FRAME_RATE=60`, `LARP_REFLEX=boost`, `LARP_AMBIENT=0.8`, `LARP_AMBIENT_ASIDE=1`, profil
`--console series-s` (préréglage `gtx1080ti-series-s-fsr`, 1920x1080). Laissés de côté par la série :
la résolution (celle du préréglage), les chemins (`LARP_FSR_PATH`, `LARP_AMBIENT_LIVE`), le panneau
de performances (il serait sur les captures), `LARP_HITCH_MS` (mis à 1 par vodka-bench).

## Les plus prometteurs pour gagner des images/s

| Variable | Valeurs utiles | Quand | Effet attendu |
|---|---|---|---|
| `LARP_UPSCALER_SCALE` | 0.9 (base), 0.8, 0.75, 0.7, 0.6667 (quality) | Reset | Taille de rendu avant FSR. Le levier principal : moins de pixels. 0.7 = 1344x752 « plus doux, plus rapide » (note du lanceur). Qualité : SSIM en baisse attendue. |
| `LARP_SHADOW_FAR_EVERY` | off (base), 3, 6 (« 1 in 3 », « 1 in 6 ») | Now | Les deux cascades d'ombre lointaines du soleil redessinées 1 image sur N, figées entre. Remplace `LARP_SKIP_SHADOW_MESH`. Joué par le joueur en 1/3 et 1/6. |
| `LARP_SHADOW_FAR_FREEZE` | (défaut on), 0 | Now | Avec `SHADOW_FAR_EVERY` : figer ou non les cascades entre deux mises à jour. |
| `LARP_SKIP_SHADOW_MESH` | far (base), vide/off | Start | Les cascades lointaines ne dessinent pas les maillages (mesh draws). « Images gratuites (mesuré) » selon le lanceur. |
| `LARP_DRAW_SCALE` | 100% (défaut), 90%, 80%, 70%, 60% | Now | Distances de détail des objets et de l'herbe, plus d'élimination des petits objets : moins d'appels de dessin (CPU). |
| `LARP_CROWD_DENSITY` | 100%, 75%, 50%, 25% | Now | Densité des piétons : moins de CPU (IA, dessin). Peu visible sur les plans sans foule. |
| `LARP_TRAFFIC_DENSITY` | 100%, 75%, 50%, 25% | Now | Densité de la circulation. Attention : les plans à circulation deviennent moins comparables (la qualité mesurée baissera parce que les voitures changent, pas le rendu). |
| `LARP_TEXTURE_DETAIL` | 0 (base = pleine), 1, 2 (niveaux en moins) | Now | Textures diffusées 1 ou 2 niveaux plus grossières : moins de mémoire vidéo (11 Go de la 1080 Ti) ; images/s surtout si la mémoire sature. |
| `LARP_MIP_BIAS` | (défaut), auto, auto-soft | Start | Décalage de niveau de texture selon le rapport rendu/affichage (netteté sous FSR). Qualité plutôt que vitesse. |
| `LARP_SHARPENING` | 0.5 (base), 0.3, 0.7, off | Now | Netteté RCAS de FSR : coût faible ; joue sur la qualité perçue (et le SSIM). |
| `LARP_HEAT_HAZE` | (on), off | Start | Expérimental. Supprime la distorsion de chaleur. Petit gain possible. |
| `LARP_VIGNETTE` | (on), off | Start | Expérimental. Note du code : off rend la dernière passe *un peu plus lente*. |
| `LARP_DEPTH_OF_FIELD` | (on), off | Start | Expérimental. Sans flou de profondeur : gain possible dans les plans où il agit. |
| `LARP_DARK_EDGES`, `LARP_AIM_VIGNETTE` | (on), off | Start | Expérimentaux, effets de bord ; gain faible attendu. |
| `LARP_SKIP_PIPELINES` | liste de hachages (base : 3 passes RT sautées) | Start | Pipelines jamais faites ni dessinées. Ajouter un hachage = sauter une passe ; à manier avec la qualité. |

## Réglages du moteur du fork (A/B, effets à mesurer)

| Variable | Valeurs | Effet attendu (code) |
|---|---|---|
| `LARP_ASYNC_COMPUTE` | (on par défaut dans VODKA), 0 | File de calcul asynchrone ; noté « +14,2 % sur les 1 % bas en ville ». A/B pour confirmer sur la 1080 Ti. |
| `LARP_CULL_FIRST` | (on), 0 | Élimination avant dessin. |
| `LARP_SUBMIT_AHEAD` | (off), 1 | Appels de file du jeu exécutés en ordre sur un fil à part (opt-in). |
| `LARP_BARRIER_MERGE` | (on), 0 | Fusion des barrières ; 0 = seulement doublons exacts (prévu pour les A/B). |
| `LARP_REFLEX` | boost (base), on, off | Boost tient la carte à sa fréquence maximale : plus chaud. À comparer à température égale (alterner A/B). |
| `LARP_FRAME_RATE` | 60 (base) | Plafond ; sans effet tant qu'on est sous 60 images/s. |
| `LARP_ONE_QUEUE` | (off), 1 | Tout le travail passe par une seule file vers la carte : les envois de calcul du jeu vont sur la file graphique, dans leur ordre. |
| `LARP_CORES` | fast (défaut), title, free | Placement des fils : fast lie les fils du jeu aux meilleurs cœurs ; free laisse Windows les placer sur tous les cœurs. |
| `LARP_DEFER_LISTS` | (défaut du fork), 0, auto | Traduction des listes de commandes du jeu par des fils de l'émulateur ; 0 la laisse aux fils du jeu. |
| `LARP_SEND_AS_PREPARED` | (on), 0 | Coupe un gros envoi en groupes pour que la carte travaille pendant que le processeur prépare la suite ; 0 envoie d'un bloc. |
| `LARP_TITLE_DENOISERS` | (gardés), 0, reflections | Coupe les filtres de débruitage du jeu (reflets et éclairage global) ; risque de reflets faux. |
| `LARP_ASYNC_MESH` | (off), 1 | Fabrique les pipelines de maillage en arrière-plan ; leurs dessins manquent jusqu'à ce qu'elles soient prêtes. |

## Mesuré le 14/12/2026 (série essais-1412, 4 plans, 2 passages chacun)

FSR 0.8 (`LARP_UPSCALER_SCALE=0.8`) : +10,7 %, sur les 4 plans. `LARP_ASYNC_COMPUTE=0` et
`LARP_ONE_QUEUE=1` : environ +2 % sur les vues fixes, à confirmer. `LARP_DEFER_LISTS=0` : −9 %.
Ombres lointaines 1 sur 3 : même vitesse, des ombres en plus (le SSIM bas venait de là). Dans le
bruit : `CORES=free`, `SUBMIT_AHEAD=1`, `SEND_AS_PREPARED=0`, `TITLE_DENOISERS=0`, `ASYNC_MESH=1`,
`TEXTURE_DETAIL=1`. `LARP_DRAW_SCALE=80%` n'a pas été mesuré (valeur refusée par le banc, corrigé
depuis). Réglages du jeu : ceux du banc, pas ceux du joueur (`"settings_from"` depuis).

## Ce qui ne s'essaie pas avec cette série

- **Génération d'images** (`LARP_FRAME_GENERATION`, `LARP_FRAME_GENERATOR=mvfg`) : les images
  générées ne sont pas des images du jeu ; le relevé `hitch:` compte les présentations du jeu. À
  traiter à part.
- **Résolution de sortie** (`LARP_RESOLUTION`) : changer la taille de sortie change les captures ;
  la qualité (SSIM) est alors calculée après mise à l'échelle, moins fiable.
- **Profil Series X** (`--console series-x`) : c'est un argument, pas une variable ; il faut un autre
  préréglage (`vodka-bench preset create ... --set console_profile=series-x`) et le nommer dans
  `"preset"` de la série (une série = un préréglage).
- **Lancer de rayons** : la 1080 Ti n'a pas de RT matériel ; le fork fait manquer les rayons.
