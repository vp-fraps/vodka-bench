#!/usr/bin/env bash
# Lance un passage court de vodka-bench pour l'outil memoire_ombres (14/12/2026).
# $1 = preset (gtx1080ti-series-s-fsr ou gtx1080ti-series-x-fsr). Base = Run-Pascal, cascades lointaines entieres.
set -u
PRESET="$1"
EXE='C:\Dev\vodka-bench\target\release\vodka-bench.exe'
ENVS=(LARP_UPSCALER=fsr LARP_UPSCALER_SCALE=0.9 LARP_SHARPENING=0.5 LARP_TEXTURE_DETAIL=0 LARP_FG_HUDLESS=1 LARP_FG_TURN_RESET=8
      LARP_SKIP_SHADOW_MESH=off LARP_FRAME_RATE=60 LARP_REFLEX=boost LARP_PROMPTS=xbox LARP_FIRST_PERSON=0 LARP_AMBIENT=0.8
      LARP_AMBIENT_ASIDE=1 LARP_SKIP_PIPELINES=f22a76fcb967ee59,b58eb3ca6ee46427,f607780aa8e502d0 LARP_SKIP_INTRO=1)
ARGS=()
for e in "${ENVS[@]}"; do ARGS+=(--port-env "$e"); done
exec "$EXE" launch --layer 'C:\PascalVodka\gtx1080ti\vodka.exe' --game 'C:\Games\Grand Theft Auto VI\game' --preset "$PRESET" \
  --output 'D:\vodka-bench\resultats' --keep-raw --no-overlay --short --no-warmup \
  --settings-from 'D:\vodka-bench\reglages\settings-memoire-ombres.ini' "${ARGS[@]}" --run
