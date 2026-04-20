#!/bin/bash
# =============================================================================
# Survival AI — Setup & Update Script
# One-liner install: curl -fsSL https://raw.githubusercontent.com/dallascampbell1984/survival-ai/main/setup.sh | bash
# Run again any time to update models and the app.
# =============================================================================
set -e

GITHUB_RAW="https://raw.githubusercontent.com/dallascampbell1984/survival-ai/main"
SURVIVAL_DIR="$HOME/survival-ai"
DOCS_DIR="$HOME/survival-docs"
LOG="$SURVIVAL_DIR/setup.log"

mkdir -p "$SURVIVAL_DIR" "$DOCS_DIR"

# ── Bootstrap: pull companion files from GitHub if missing/outdated ──────────
echo "Checking files..."
for f in catalog.json tiers.json tools.py system_prompt.txt configure_webui.py; do
    TARGET="$SURVIVAL_DIR/$f"
    if [ ! -f "$TARGET" ]; then
        echo "  Downloading $f..."
        curl -fsSL "$GITHUB_RAW/$f" -o "$TARGET"
    else
        # On update runs, always refresh from GitHub
        if [ "${1}" = "--update" ] || [ "${UPDATE:-false}" = "true" ]; then
            echo "  Updating $f..."
            curl -fsSL "$GITHUB_RAW/$f" -o "$TARGET"
        fi
    fi
done

exec > >(tee -a "$LOG") 2>&1

echo ""
echo "=============================================="
echo "  Survival AI Setup  —  $(date)"
echo "=============================================="
echo ""

# ── Hardware detection ────────────────────────────────────────────────────────
TOTAL_RAM_GB=$(free -g | awk '/^Mem:/{print $2}')
echo "RAM detected: ${TOTAL_RAM_GB}GB"

HAS_GPU=false
if command -v nvidia-smi &>/dev/null 2>&1 && nvidia-smi &>/dev/null 2>&1; then
    HAS_GPU=true
    NVIDIA_VRAM_GB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null \
                    | head -1 | awk '{print int($1/1024)}')
    echo "NVIDIA GPU detected: ${NVIDIA_VRAM_GB}GB VRAM"
else
    echo "No GPU detected — CPU inference mode"
fi

# ── Model selection from tiers.json ──────────────────────────────────────────
TIERS_FILE="$SURVIVAL_DIR/tiers.json"

# Try to fetch updated tiers from remote (silent fail if offline)
TIERS_URL=$(python3 -c "import json; d=json.load(open('$TIERS_FILE')); print(d.get('tiers_url',''))" 2>/dev/null || true)
if [ -n "$TIERS_URL" ]; then
    curl -sf --max-time 8 "$TIERS_URL" -o "$TIERS_FILE.tmp" 2>/dev/null \
        && mv "$TIERS_FILE.tmp" "$TIERS_FILE" \
        && echo "Tiers refreshed from remote." \
        || echo "Offline or tiers unreachable — using local copy."
fi

read PRIMARY_MODEL TIER_LABEL FAST_MODEL < <(python3 - <<PYEOF
import json, sys

with open("$TIERS_FILE") as f:
    data = json.load(f)

ram    = $TOTAL_RAM_GB
gpu    = $HAS_GPU
fast   = data.get("fast_model", "phi3:mini")
chosen = "phi3:mini"
label  = "Fallback"

for tier in data.get("tiers", []):
    if ram <= tier["ram_max_gb"] and tier["gpu"] == gpu:
        chosen = tier["model"]
        label  = tier["label"]
        break

print(chosen, label.replace(" ", "_"), fast)
PYEOF
)
TIER_LABEL="${TIER_LABEL//_/ }"

echo ""
echo "  Tier:           $TIER_LABEL"
echo "  Primary model:  $PRIMARY_MODEL"
echo "  Fast model:     $FAST_MODEL"
echo ""

# ── Ollama ────────────────────────────────────────────────────────────────────
echo "Installing / updating Ollama..."
curl -fsSL https://ollama.com/install.sh | sh

# Ensure Ollama daemon is running
if ! pgrep -x ollama &>/dev/null; then
    echo "Starting Ollama daemon..."
    nohup ollama serve &>/dev/null &
    sleep 4
fi

# Pull/update models
INSTALLED=$(ollama list 2>/dev/null || echo "")
PRIMARY_BASE=$(echo "$PRIMARY_MODEL" | cut -d: -f1)
FAST_BASE=$(echo "$FAST_MODEL" | cut -d: -f1)

echo "Pulling primary model: $PRIMARY_MODEL"
ollama pull "$PRIMARY_MODEL"

if [ "$FAST_BASE" != "$PRIMARY_BASE" ]; then
    echo "Pulling fast model: $FAST_MODEL"
    ollama pull "$FAST_MODEL"
fi

# Remove old primary model if it changed (saves disk space)
OLD_PRIMARY=$(cat "$SURVIVAL_DIR/.last_primary_model" 2>/dev/null || true)
if [ -n "$OLD_PRIMARY" ] && [ "$OLD_PRIMARY" != "$PRIMARY_MODEL" ]; then
    OLD_BASE=$(echo "$OLD_PRIMARY" | cut -d: -f1)
    if [ "$OLD_BASE" != "$FAST_BASE" ]; then
        echo "Removing old model: $OLD_PRIMARY"
        ollama rm "$OLD_PRIMARY" 2>/dev/null || true
    fi
fi
echo "$PRIMARY_MODEL" > "$SURVIVAL_DIR/.last_primary_model"

echo "Models ready."

# ── Docker ────────────────────────────────────────────────────────────────────
if ! command -v docker &>/dev/null; then
    echo "Installing Docker..."
    curl -fsSL https://get.docker.com | sh
    sudo usermod -aG docker "$USER"
    DOCKER_CMD="sudo docker"
else
    DOCKER_CMD="docker"
    # Try without sudo first
    if ! docker info &>/dev/null 2>&1; then
        DOCKER_CMD="sudo docker"
    fi
fi

# ── Open WebUI ────────────────────────────────────────────────────────────────
echo "Updating Open WebUI..."
$DOCKER_CMD pull ghcr.io/open-webui/open-webui:main

$DOCKER_CMD rm -f open-webui 2>/dev/null || true

$DOCKER_CMD run -d \
    --name open-webui \
    --restart always \
    --add-host=host.docker.internal:host-gateway \
    -p 3000:8080 \
    -v open-webui:/app/backend/data \
    -e OLLAMA_BASE_URL=http://host.docker.internal:11434 \
    ghcr.io/open-webui/open-webui:main

echo "Waiting for Open WebUI to start..."
for i in $(seq 1 40); do
    if curl -sf http://localhost:3000/health &>/dev/null; then
        echo "Open WebUI is up."
        break
    fi
    sleep 3
    printf "."
done
echo ""

# ── Configure Open WebUI (admin, tools, system prompt) ───────────────────────
echo "Configuring Open WebUI..."
python3 "$SURVIVAL_DIR/configure_webui.py" || echo "Config had errors — see $LOG"

# ── Autostart: browser opens to localhost:3000 on login ──────────────────────
AUTOSTART_DIR="$HOME/.config/autostart"
mkdir -p "$AUTOSTART_DIR"

cat > "$AUTOSTART_DIR/survival-ai-browser.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Survival AI
Comment=Open the Survival AI interface on login
Exec=bash -c 'sleep 8 && xdg-open http://localhost:3000'
Icon=applications-internet
X-GNOME-Autostart-enabled=true
EOF

# Also autostart Ollama (in case it isn't running as a service yet)
cat > "$AUTOSTART_DIR/survival-ai-ollama.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Survival AI — Ollama
Comment=Start Ollama inference engine
Exec=bash -c 'pgrep ollama || ollama serve'
Icon=utilities-terminal
X-GNOME-Autostart-enabled=true
EOF

# ── Desktop shortcuts ─────────────────────────────────────────────────────────
DESKTOP="$HOME/Desktop"
mkdir -p "$DESKTOP"

cat > "$DESKTOP/Survival AI.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Survival AI
Comment=Open the offline survival assistant
Exec=xdg-open http://localhost:3000
Icon=applications-internet
Terminal=false
Categories=Utility;
EOF
chmod +x "$DESKTOP/Survival AI.desktop"
gio set "$DESKTOP/Survival AI.desktop" metadata::trusted true 2>/dev/null || true

cat > "$DESKTOP/Update Survival AI.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Update Survival AI
Comment=Pull latest models and app update (requires internet)
Exec=bash -c 'UPDATE=true bash "$HOME/survival-ai/setup.sh" --update 2>&1 | tee /tmp/survival-update.log; xdg-open http://localhost:3000'
Icon=system-software-update
Terminal=true
Categories=Utility;
EOF
chmod +x "$DESKTOP/Update Survival AI.desktop"
gio set "$DESKTOP/Update Survival AI.desktop" metadata::trusted true 2>/dev/null || true

# ── Done ──────────────────────────────────────────────────────────────────────
echo ""
echo "=============================================="
echo "  Setup complete!"
echo "=============================================="
echo ""
echo "  AI model:    $PRIMARY_MODEL"
echo "  Fast model:  $FAST_MODEL"
echo "  Interface:   http://localhost:3000"
echo "  Docs folder: $DOCS_DIR"
echo ""
echo "  Desktop shortcuts created."
echo "  Browser will open automatically on next login."
echo ""
echo "  Getting started — ask the AI:"
echo "    'What survival guides do you have available?'"
echo "    'Download the first aid manual and dental guide'"
echo "    'What are the water sources in Central Utah?'"
echo "    'Flash flood — what do I do right now?'"
echo ""
xdg-open http://localhost:3000 2>/dev/null || true
