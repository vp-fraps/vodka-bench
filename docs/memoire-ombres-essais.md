# Essais memoire-ombres (14/12/2026 soir)

Outil : `C:\Dev\vodka-bench\tools\memoire_ombres.py` (branche `outils/memoire-ombres`). Jeu lance par vodka-bench
(`tools\memoire_ombres_lancer.sh <preset>` : passage court, base Run-Pascal, `LARP_SKIP_SHADOW_MESH=off`, reglages
`D:\vodka-bench\reglages\settings-memoire-ombres.ini` avec `far_shadows = off` : cascades lointaines entieres a chaque image).
Le banc est suspendu sur le plan `swamp-village-wide` (midi, angle 67 deg) : camera et heure restent figees.

Un essai par ligne : heure | profil | candidats touches | effet vu.

| Heure | Profil | Candidats touches | Effet vu |
|---|---|---|---|
| 19:45 | Series X | aucun (photos X1, X1b) | capture `194600-X-swamp.png` |
| 19:49 | Series S | aucun (photos S1, S1b) | capture `194937-S-avant.png` : ombres nettes jusqu'aux bâches et cabanes du milieu (~40 m), forêt au-delà éclairée à plat |
| 19:49 | — | famille A : S≠X dans l'image du titre | 1 394 658 mots différents dans .data, 134 945 « distances » stables : du bruit d'exécution, inutilisable tel quel. Les distances de coupure (+0x84ddb44) sont **identiques** en S et en X |
| 19:50 | Series S | famille C : 452 flottants stables du bloc des cascades (+0x84dd000..+0x84de400, hors 0 et ±1), tous ×2 | les ombres du milieu disparaissent (`195009-C-tout-x2.png`), coupures recalculées en valeurs négatives. Lot tenu |
| 19:50 | Series S | restauration | ombres revenues, coupures 3,475 / 11,30 / 39,96 / 158,90 (`195036-restaure-1.png`) |
| 19:51 | Series S | moitié 226..451 ×2 | ombres du milieu perdues (`cmp-C-226-451.png`) |
| 19:51 | Series S | les 5 coupures seules (+0x84ddb40..b50) ×2 | réécrites par le jeu à chaque image (moins de 0,3 s) : ce sont des résultats, pas des réglages. Image : variation due aux nuages (témoin `195145-temoin-1.png` aussi plus terne) |
| 19:52 | Series S | mesure par les coupures lues en mémoire (indépendante des nuages) : sous-blocs 0..225, 226..282, 288..309, 343..361, 362..451 | aucun effet sur les coupures |
| 19:52 | Series S | sous-bloc 310..342 (33 réglages, +0x84ddd48..+0x84dde00) | coupures changées : c'est le bloc des réglages |
| 19:52 | Series S | un par un (33) | **+0x84dddf4 (0,9)** : coupures ×2 (lissées sur ~1 s) ; +0x84ddd88 (0,9) : ×1,35 ; +0x84ddde4 (0,96) : coupures négatives (coefficient de répartition, >1 casse) ; +0x84dddf8/dddfc/de00 : effet lent minime |
| 19:53 | Series S | +0x84dddf4 ×2 (1,8) | coupures 6,95 / 22,6 / 79,9 / 317,7 ; ombres des arbres à droite de la cabane sur pilotis (~60-70 m) apparues, caisses blanches à l'ombre (`cmp-T339-droite.png`) ; restauré = comme avant |
| 19:53 | Series S | +0x84dddf4 ×4 (3,6) | coupures 13,9 / 45,2 / 159,8 / 635,5 ; toute la forêt du fond ombrée (arbres en relief, cabane au toit de chaume du fond dans l'ombre des arbres) ; ombres proches plus floues (`cmp-T339x4-loin.png`, `cmp-T339x4-haut.png`) ; restauré = forêt à plat |
| 19:55 | Series S | +0x84dddf4 ×4 gardé 30 s | valeur gardée par le jeu (pas réécrite) ; 15-16 img/s avant comme après (titre de la fenêtre) ; objets dessinés 6 150 → 5 865 par image |
| 19:56 | Series S | répartition +0x84ddde4 (0,96) avec échelle ×4 : 0,98 / 0,99 / 0,995 / 0,9 / 0,8 | coupures 10,9/39,5/153/636 ; 9,3/36,7/150/636 ; 8,6/35,3/148/636 ; 23/62/180/636 ; 38/91/213/636 |
| 19:56 | Series S | voisins +0x84ddde8, dddec, dddf0, dddf8, dddfc, dde00 ×2 | aucun effet sur les coupures. +0x84ddd88 suit l'échelle (valeur lissée, 0,9 → 3,6) : un résultat, pas le réglage |
| 19:57 | Series S | séries de captures `R-x1`, `R-x2`, `R-x2-l099` (coupures 4,7/18,3/75/318), `R-x4-l099` (9,3/36,7/150/635), `R-x1-fin` | ombres proches gardées (ombre du palmier sur les toits, `cmp-R-pres.png`) ; au loin, arbres ombrés |
| 19:58 | Series S | témoin : passage court normal, rien écrit | `D:\vodka-bench\resultats\20261214-195825-...` : 14,7 img/s sur la cour, 15,3 sur swamp-village-wide (cascades lointaines entières à chaque image) |
| 20:04 | Series S | `loin --echelle 4 --repartition 0.99` lancé avec le jeu | bloc trouvé par motif (+0x84ddde4), écrit une fois pendant le chargement, **jamais remis par le jeu** jusqu'au monde (~3 min 30). Passage arrêté à 20:08 à la demande du joueur, avant ses captures : pas d'images du banc |
| 20:08 | — | valeurs d'origine remises (0,96 et 0,9), jeu et banc fermés | aucun vodka.exe restant |
