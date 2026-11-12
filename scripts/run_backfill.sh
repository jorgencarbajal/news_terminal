#!/usr/bin/env bash
# Runs the Alpaca backfill with ntfy notifications: on start, every 30 min, and on finish.
#
#   export NTFY_TOPIC=some-long-random-name
#   scripts/run_backfill.sh                      # full run (any backfill args pass through)
#   scripts/run_backfill.sh --start 2020-01-01 --end 2020-01-31
#
# Anyone who knows the topic name can read it, so pick one that's hard to guess.

cd "$(dirname "$0")/.." || exit 1             # repo root
TOPIC="${NTFY_TOPIC:?set NTFY_TOPIC first}"   # stop if no topic is set
LOG=data/raw/alpaca/backfill.log
PROGRESS_EVERY_S=1800

notify() {
    curl -s -m 10 -H "Title: backfill" -d "$1" "https://ntfy.sh/$TOPIC" > /dev/null || true
}

notify "started on $(hostname)"

# Every 30 min, send the latest log line (it has the day count, items, and ETA).
( while sleep "$PROGRESS_EVERY_S"; do notify "$(tail -n 1 "$LOG")"; done ) &
progress_pid=$!
trap 'kill "$progress_pid" 2>/dev/null' EXIT  # stop the progress loop however this script ends

uv run python -m news_terminal.backfill "$@"
code=$?

case $code in
    0)   status="done" ;;
    1)   status="some days failed, rerun to retry" ;;
    130) status="stopped by user" ;;
    *)   status="crashed" ;;
esac
notify "finished: $status (exit $code). $(tail -n 1 "$LOG")"
exit "$code"
