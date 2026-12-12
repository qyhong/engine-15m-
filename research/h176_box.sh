#!/usr/bin/env bash
# H176 on the Singapore box: one process, one thread, lowest priority, everything written under /data/research_h176.
# Reads /data/mind15/data READ ONLY. It pauses the study while the live engine's last step took over 200 s and stops it
# when its own memory passes 3 GB or its folder 500 MB. Nothing live is touched, nothing is restarted.
#     bash /data/research_h176/code/research/h176_box.sh            (the whole job; add --go-on only after reading check.json)
set -u
H=/data/research_h176
export H171_DATA=/data/mind15/data H176_WORK=$H/work H176_OUT=$H/out ENGINE15_ESTATE=/data/estate
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
PY=${H176_PY:-/data/venv/bin/python}
mkdir -p "$H176_WORK" "$H176_OUT"
cd "$H/code" || exit 1

slow() {  # the live engine's last whole step, in seconds
  grep "timing step" /data/mind15/live.log | tail -1 | sed -E 's/.*timing step: ([0-9]+).*/\1/'
}

guarded() {
  nice -n 19 ionice -c3 "$PY" -X utf8 -W ignore "$@" >> "$H/run.log" 2>&1 &
  local p=$! held=0 peak=0
  while kill -0 "$p" 2>/dev/null; do
    sleep 10
    local s m d
    s=$(slow); s=${s:-0}
    m=$(awk '/RssAnon/ {print int($2/1024)}' "/proc/$p/status" 2>/dev/null); m=${m:-0}
    [ "$m" -gt "$peak" ] && peak=$m
    d=$(du -sm "$H" | cut -f1)
    if [ "$m" -gt 3000 ] || [ "$d" -gt 500 ]; then
      echo "$(date -u +%T) stopped: memory $m MB, folder $d MB" >> "$H/run.log"; kill -CONT "$p"; kill "$p"; wait "$p"; return 9
    fi
    if [ "$s" -gt 200 ] && [ "$held" = 0 ]; then kill -STOP "$p"; held=1; echo "$(date -u +%T) paused, live step ${s}s" >> "$H/run.log"; fi
    if [ "$s" -le 200 ] && [ "$held" = 1 ]; then kill -CONT "$p"; held=0; echo "$(date -u +%T) resumed" >> "$H/run.log"; fi
  done
  wait "$p"; local r=$?
  echo "$(date -u +%T) $* ended with $r, peak memory $peak MB" >> "$H/run.log"
  return $r
}

for g in index fx energy metals crypto; do
  [ -f "$H176_WORK/meta_$g.json" ] || guarded research/h176_cross_alarm.py prep "$g" || exit 1
done
guarded research/h176_cross_alarm.py run "$@"
