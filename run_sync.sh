#!/bin/bash
# =============================================================================
# run_sync.sh — Daily sync runner
# Called by cron. Uses a lock file to prevent overlapping runs.
# Can also be run manually at any time.
# =============================================================================

INSTALL_DIR="/opt/spotify-sync"
LOG_FILE="$INSTALL_DIR/logs/sync.log"
LOCK_FILE="/tmp/spotify_sync.lock"
PYTHON_BIN="$INSTALL_DIR/venv/bin/python"

# ---------------------------------------------------------------------------
# Lock: exit cleanly if a sync is already running
# ---------------------------------------------------------------------------
if [ -f "$LOCK_FILE" ]; then
    PID=$(cat "$LOCK_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') [WARN] Sync already running (PID $PID), skipping." >> "$LOG_FILE"
        exit 0
    else
        rm -f "$LOCK_FILE"  # stale lock — clean it up
    fi
fi

echo $$ > "$LOCK_FILE"
trap "rm -f $LOCK_FILE" EXIT INT TERM

# ---------------------------------------------------------------------------
# Run the sync
# ---------------------------------------------------------------------------
cd "$INSTALL_DIR" || exit 1

"$PYTHON_BIN" "$INSTALL_DIR/spotify_sync.py"
EXIT_CODE=$?

if [ $EXIT_CODE -eq 2 ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') [WARN] Sync finished with some failures — check sync.log" >> "$LOG_FILE"
elif [ $EXIT_CODE -ne 0 ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') [ERROR] Sync failed (exit code $EXIT_CODE)" >> "$LOG_FILE"
fi

exit $EXIT_CODE
