#!/usr/bin/env bash
# usage: checks.sh video.mp4  -> prints black frames, silence, loudness, verdict
f="$1"; FF=${FFMPEG:-ffmpeg}
echo "== black frames"; $FF -hide_banner -i "$f" -vf blackdetect=d=0.5:pic_th=0.98 -an -f null - 2>&1 | grep -o 'black_start.*'
echo "== silence (>0.7s)"; $FF -hide_banner -i "$f" -af silencedetect=n=-35dB:d=0.7 -vn -f null - 2>&1 | grep -oE 'silence_(start|end|duration).*'
echo "== loudness"; $FF -hide_banner -i "$f" -af loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json -vn -f null - 2>&1 | sed -n '/^{/,/^}/p' | grep -E 'input_i|input_tp'
echo "== frozen video (>1.5s)"; $FF -hide_banner -i "$f" -vf freezedetect=n=-60dB:d=1.5 -an -f null - 2>&1 | grep -oE 'freeze_(start|duration).*'
