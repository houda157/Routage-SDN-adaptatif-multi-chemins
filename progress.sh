#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
OUT="results_rerun_full/$(git rev-parse --short HEAD 2>/dev/null || echo nogit)"
TOTAL="${TOTAL:-150}"
LOG="$OUT/rerun_full.log"
fmt(){ printf '%dh%02dm' $(( $1/3600 )) $(( ($1%3600)/60 )); }
show(){
  if [ ! -f "$LOG" ]; then echo "no log yet: $LOG"; return; fi
  done=$(grep -c '^=== \[' "$LOG" 2>/dev/null); done=${done:-0}
  fails=$(grep -c '^FAILED ' "$OUT/failed.txt" 2>/dev/null); fails=${fails:-0}
  start=$(cat "$OUT/.start" 2>/dev/null); [ -z "$start" ] && start=$(stat -c %Y "$LOG" 2>/dev/null); now=$(date +%s)
  if [ -n "$start" ] && [ "$done" -gt 0 ]; then
    el=$((now-start)); eta=$(( el*(TOTAL-done)/done ))
  else el=0; eta=0; fi
  pct=$(( done*100/TOTAL )); [ "$pct" -gt 100 ] && pct=100
  filled=$(( pct*40/100 )); empty=$(( 40-filled ))
  bar="$(printf '%0.s#' $(seq 1 "$filled" 2>/dev/null))$(printf '%0.s-' $(seq 1 "$empty" 2>/dev/null))"
  last=$(grep '^=== \[' "$LOG" 2>/dev/null | tail -1)
  printf '[%s] %d/%d %3d%%  elapsed %s  ETA %s  fails %d\n' "$bar" "$done" "$TOTAL" "$pct" "$(fmt "$el")" "$(fmt "$eta")" "$fails"
  [ -n "$last" ] && echo "  last: $last"
}
if [ "${1:-}" = "--watch" ]; then
  while :; do clear; date; show; sleep 10; done
else
  show
fi
