#!/bin/bash
# =============================================================================
# install.sh — One-time setup script for spotify-sync
# Run this once on your Linux server via SSH.
# =============================================================================

set -euo pipefail

INSTALL_DIR="/opt/spotify-sync"
LOG_DIR="$INSTALL_DIR/logs"

echo ""
echo "╔══════════════════════════════════════════╗"
echo "║         spotify-sync installer           ║"
echo "╚══════════════════════════════════════════╝"
echo ""

# ---------------------------------------------------------------------------
# Step 1 — Check required files are present
# ---------------------------------------------------------------------------
echo "[1/6] Checking required files..."
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

for f in spotify_sync.py config.yaml .env requirements.txt run_sync.sh; do
    if [ ! -f "$SCRIPT_DIR/$f" ]; then
        echo "  ✗ Missing file: $f"
        echo "    Make sure all files are in the same folder as install.sh"
        exit 1
    fi
    echo "  ✓ Found $f"
done

# ---------------------------------------------------------------------------
# Step 2 — Check Python 3.9+
# ---------------------------------------------------------------------------
echo ""
echo "[2/6] Checking Python version..."
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
PYTHON_MAJOR=$(echo "$PYTHON_VERSION" | cut -d. -f1)
PYTHON_MINOR=$(echo "$PYTHON_VERSION" | cut -d. -f2)

if [ "$PYTHON_MAJOR" -lt 3 ] || ([ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 9 ]); then
    echo "  ✗ Python 3.9+ required. Found: $PYTHON_VERSION"
    echo "    Install with: sudo apt-get install python3.11 python3.11-venv"
    exit 1
fi
echo "  ✓ Python $PYTHON_VERSION"

# ---------------------------------------------------------------------------
# Step 3 — Create install directory and copy files
# ---------------------------------------------------------------------------
echo ""
echo "[3/6] Installing files to $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
mkdir -p "$LOG_DIR"

for f in spotify_sync.py config.yaml .env requirements.txt run_sync.sh; do
    cp "$SCRIPT_DIR/$f" "$INSTALL_DIR/$f"
    echo "  ✓ $f"
done

# ---------------------------------------------------------------------------
# Step 4 — Create Python virtual environment and install dependencies
# ---------------------------------------------------------------------------
echo ""
echo "[4/6] Creating Python virtual environment..."
python3 -m venv "$INSTALL_DIR/venv"
echo "  ✓ Virtual environment created"

echo ""
echo "  Installing dependencies (this may take a few minutes)..."
"$INSTALL_DIR/venv/bin/pip" install --quiet --upgrade pip
"$INSTALL_DIR/venv/bin/pip" install --quiet -r "$INSTALL_DIR/requirements.txt"

# Verify spotdl installed correctly
if ! "$INSTALL_DIR/venv/bin/spotdl" --version &>/dev/null; then
    echo "  ✗ spotdl installation failed"
    exit 1
fi
SPOTDL_VER=$("$INSTALL_DIR/venv/bin/spotdl" --version 2>&1 | head -1)
echo "  ✓ spotDL: $SPOTDL_VER"

# Download Deno (required by spotDL for some tracks)
echo "  Downloading Deno (required by spotDL)..."
"$INSTALL_DIR/venv/bin/spotdl" --download-deno > /dev/null 2>&1 && echo "  ✓ Deno installed" || echo "  ! Deno download failed — some tracks may not download"

# ---------------------------------------------------------------------------
# Step 5 — Set permissions
# ---------------------------------------------------------------------------
echo ""
echo "[5/6] Setting permissions..."
chmod +x "$INSTALL_DIR/run_sync.sh"
chmod 600 "$INSTALL_DIR/.env"
echo "  ✓ run_sync.sh is executable"
echo "  ✓ .env is private (chmod 600)"

# ---------------------------------------------------------------------------
# Step 6 — Set up daily cron job at 3:00 AM
# ---------------------------------------------------------------------------
echo ""
echo "[6/6] Setting up daily cron job (3:00 AM)..."

CRON_CMD="0 3 * * * $INSTALL_DIR/run_sync.sh >> $LOG_DIR/cron.log 2>&1"
CURRENT_CRON=$(crontab -l 2>/dev/null || true)

if echo "$CURRENT_CRON" | grep -qF "run_sync.sh"; then
    echo "  ✓ Cron job already exists (skipped)"
else
    (echo "$CURRENT_CRON"; echo "$CRON_CMD") | crontab -
    echo "  ✓ Cron job added — runs daily at 3:00 AM"
fi

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------
echo ""
echo "╔══════════════════════════════════════════╗"
echo "║       Installation complete!             ║"
echo "╚══════════════════════════════════════════╝"
echo ""
echo "Next steps:"
echo ""
echo "  1. Set your music folder and playlist URLs:"
echo "     nano $INSTALL_DIR/config.yaml"
echo ""
echo "  2. Run your first sync:"
echo "     nohup $INSTALL_DIR/run_sync.sh &"
echo ""
echo "  3. Watch the log:"
echo "     tail -f $LOG_DIR/sync.log"
echo ""
echo "  4. Confirm cron is scheduled:"
echo "     crontab -l"
echo ""
