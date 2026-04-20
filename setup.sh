#!/bin/bash
# ============================================================
#  Survival AI - Setup Script
#  Run once after Ubuntu install. Needs internet for download.
# ============================================================
set -e

SURVIVAL_DIR="$HOME/survival-ai"
MODEL_FILE="$SURVIVAL_DIR/.model"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo ""
echo "╔══════════════════════════════════════════╗"
echo "║          SURVIVAL AI  —  SETUP           ║"
echo "╚══════════════════════════════════════════╝"
echo ""

mkdir -p "$SURVIVAL_DIR"

# ── 1. Install Ollama ────────────────────────────────────────
if command -v ollama &>/dev/null; then
    echo -e "${GREEN}✓ Ollama already installed${NC}"
else
    echo "Installing Ollama..."
    curl -fsSL https://ollama.com/install.sh | sh
    echo -e "${GREEN}✓ Ollama installed${NC}"
fi

# ── 2. Start Ollama service ──────────────────────────────────
sudo systemctl enable ollama 2>/dev/null || true
sudo systemctl start  ollama 2>/dev/null || ollama serve &>/dev/null &
sleep 2

# ── 3. Pick model based on available RAM ────────────────────
RAM_GB=$(free -g | awk '/^Mem:/{print $2}')
echo ""
echo "Detected ${RAM_GB} GB RAM"

if   [ "$RAM_GB" -ge 14 ]; then MODEL="gemma2:9b";   LABEL="Gemma 2 9B  (best quality)"
elif [ "$RAM_GB" -ge  6 ]; then MODEL="mistral:7b";  LABEL="Mistral 7B  (good balance)"
else                             MODEL="phi3:mini";   LABEL="Phi-3 Mini  (fast, compact)"
fi

# Override if a previous model was saved
if [ -f "$MODEL_FILE" ]; then
    SAVED=$(cat "$MODEL_FILE")
    echo -e "${YELLOW}Previously used model: $SAVED${NC}"
    read -p "Keep $SAVED? [Y/n] " KEEP
    if [[ "$KEEP" =~ ^[Nn]$ ]]; then
        echo "Auto-selected: $MODEL ($LABEL)"
    else
        MODEL="$SAVED"
        LABEL="(saved)"
    fi
else
    echo "Auto-selected: $MODEL — $LABEL"
    echo "(You can re-run setup to change models)"
fi

# ── 4. Pull model ────────────────────────────────────────────
echo ""
echo "Downloading $MODEL — this takes a few minutes on first run..."
echo "(progress bar will appear below)"
echo ""
ollama pull "$MODEL"

echo "$MODEL" > "$MODEL_FILE"
echo -e "${GREEN}✓ Model ready: $MODEL${NC}"

# ── 5. Copy chat UI to survival dir ─────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/chat.html" ]; then
    cp "$SCRIPT_DIR/chat.html" "$SURVIVAL_DIR/chat.html"
    echo -e "${GREEN}✓ Chat UI installed${NC}"
fi

# ── 6. Create desktop launchers ─────────────────────────────
DESKTOP="$HOME/Desktop"
mkdir -p "$DESKTOP"

cat > "$DESKTOP/survival-ai.desktop" <<DESK
[Desktop Entry]
Version=1.0
Type=Application
Name=Survival AI
Comment=Offline AI assistant for emergency use
Icon=firefox
Exec=bash -c 'sudo systemctl start ollama 2>/dev/null; sleep 1; xdg-open $HOME/survival-ai/chat.html'
Terminal=false
Categories=Utility;
DESK
chmod +x "$DESKTOP/survival-ai.desktop"
gio set "$DESKTOP/survival-ai.desktop" metadata::trusted true 2>/dev/null || true

cat > "$DESKTOP/setup-survival-ai.desktop" <<DESK2
[Desktop Entry]
Version=1.0
Type=Application
Name=Setup / Update AI
Comment=Change model or re-run setup
Icon=system-software-install
Exec=gnome-terminal -- bash -c '$SCRIPT_DIR/setup.sh; exec bash'
Terminal=false
Categories=Utility;
DESK2
chmod +x "$DESKTOP/setup-survival-ai.desktop"
gio set "$DESKTOP/setup-survival-ai.desktop" metadata::trusted true 2>/dev/null || true

# ── 7. Enable Ollama on boot ─────────────────────────────────
sudo systemctl enable ollama 2>/dev/null || true

# ── Done ─────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════╗"
echo "║         SETUP COMPLETE                   ║"
echo "╠══════════════════════════════════════════╣"
echo "║  Model : $MODEL"
echo "║  Icons added to Desktop                  ║"
echo "║  Ollama starts automatically on boot     ║"
echo "╚══════════════════════════════════════════╝"
echo ""
echo "Opening Survival AI now..."
sleep 2
xdg-open "$SURVIVAL_DIR/chat.html" 2>/dev/null || \
    firefox "$SURVIVAL_DIR/chat.html" 2>/dev/null || \
    echo "Open $SURVIVAL_DIR/chat.html in your browser."
