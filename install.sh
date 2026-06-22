#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
#  Oma-Telefon — one-command installer for Raspberry Pi OS / Debian / Ubuntu
#
#  Usage (on the Pi):
#     curl -fsSL https://raw.githubusercontent.com/chofste/oma-telefon/main/install.sh | bash
#  or, from a clone:
#     ./install.sh
#
#  It is interactive (asks for FRITZ!Box IP, SIP login, language) but every
#  answer has a default, and it is safe to re-run (idempotent).
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

REPO_URL="${OMA_REPO_URL:-https://github.com/chofste/oma-telefon.git}"
INSTALL_DIR="${OMA_INSTALL_DIR:-$HOME/oma-telefon}"
MODELS_DIR="$HOME/models"
VOSK_DE_URL="https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip"
VOSK_EN_URL="https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"

c() { printf "\033[1;36m%s\033[0m\n" "$*"; }       # info
ok() { printf "\033[1;32m✓ %s\033[0m\n" "$*"; }    # success
warn() { printf "\033[1;33m! %s\033[0m\n" "$*"; }  # warning
ask() { # ask "Question" "default" -> echoes the answer
  local q="$1" def="${2:-}" ans=""
  if [ -t 0 ]; then read -rp "$q [$def]: " ans </dev/tty || true; fi
  echo "${ans:-$def}"
}

c "╔══════════════════════════════════════════╗"
c "║   Oma-Telefon installer                  ║"
c "╚══════════════════════════════════════════╝"

# ── 1. System packages ───────────────────────────────────────────────────────
c "Installing system packages (sudo may ask for your password)…"
sudo apt-get update -qq
sudo apt-get install -y -qq \
  python3 python3-pip python3-venv python3-dev \
  baresip baresip-core \
  alsa-utils espeak-ng \
  git curl unzip portaudio19-dev libatlas-base-dev
ok "System packages installed."

# ── 2. Get the code ──────────────────────────────────────────────────────────
if [ -d "$INSTALL_DIR/.git" ]; then
  c "Updating existing checkout in $INSTALL_DIR…"
  git -C "$INSTALL_DIR" pull --ff-only || warn "Could not fast-forward; keeping local code."
elif [ -f "./install.sh" ] && [ -d "./oma_telefon" ]; then
  INSTALL_DIR="$(pwd)"
  c "Running from an existing checkout: $INSTALL_DIR"
else
  c "Cloning $REPO_URL → $INSTALL_DIR"
  git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
fi
cd "$INSTALL_DIR"
ok "Code ready in $INSTALL_DIR"

# ── 3. Python environment ────────────────────────────────────────────────────
c "Creating Python virtual environment…"
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -e ".[voice]" || pip install -q -e .
# GPIO libs only make sense on a real Pi; ignore failure elsewhere.
pip install -q -e ".[gpio]" 2>/dev/null || warn "GPIO libs skipped (not a Pi?)."
ok "Python environment ready."

# ── 4. Language + speech models ──────────────────────────────────────────────
LANG_CHOICE="$(ask "Spoken language for grandma (de/en)" "de")"
mkdir -p "$MODELS_DIR"
if [ "$LANG_CHOICE" = "en" ]; then VOSK_URL="$VOSK_EN_URL"; else VOSK_URL="$VOSK_DE_URL"; fi
VOSK_DIR="$MODELS_DIR/$(basename "$VOSK_URL" .zip)"
if [ ! -d "$VOSK_DIR" ]; then
  c "Downloading Vosk speech model ($LANG_CHOICE)…"
  curl -L -# -o /tmp/vosk.zip "$VOSK_URL"
  unzip -q /tmp/vosk.zip -d "$MODELS_DIR" && rm /tmp/vosk.zip
fi
ok "Speech model: $VOSK_DIR"

# Piper TTS (binary + a voice). The apt 'piper' is rarely present, so fetch it.
PIPER_BIN="$(command -v piper || true)"
PIPER_VOICE=""
if [ -z "$PIPER_BIN" ]; then
  ARCH="$(uname -m)"
  case "$ARCH" in
    aarch64|arm64) PIPER_TGZ="piper_linux_aarch64.tar.gz" ;;
    armv7l)        PIPER_TGZ="piper_linux_armv7l.tar.gz" ;;
    x86_64)        PIPER_TGZ="piper_linux_x86_64.tar.gz" ;;
    *) PIPER_TGZ="" ;;
  esac
  if [ -n "$PIPER_TGZ" ]; then
    c "Installing Piper TTS for $ARCH…"
    curl -L -# -o /tmp/piper.tgz \
      "https://github.com/rhasspy/piper/releases/latest/download/$PIPER_TGZ" \
      && tar -xzf /tmp/piper.tgz -C "$MODELS_DIR" && rm /tmp/piper.tgz \
      && PIPER_BIN="$MODELS_DIR/piper/piper" || warn "Piper download failed – will use espeak-ng."
  else
    warn "No Piper build for $ARCH – will use espeak-ng instead."
  fi
fi
if [ "$LANG_CHOICE" = "en" ]; then
  VOICE_BASE="en_US-amy-medium"
else
  VOICE_BASE="de_DE-thorsten-medium"
fi
if [ -n "${PIPER_BIN:-}" ] && [ ! -f "$MODELS_DIR/$VOICE_BASE.onnx" ]; then
  c "Downloading Piper voice $VOICE_BASE…"
  HF="https://huggingface.co/rhasspy/piper-voices/resolve/main"
  LP="${VOICE_BASE%%_*}"; LF="${VOICE_BASE%%-*}"; QV="${VOICE_BASE##*-}"; NM="${VOICE_BASE#*-}"; NM="${NM%-*}"
  for ext in onnx onnx.json; do
    curl -L -# -o "$MODELS_DIR/$VOICE_BASE.$ext" \
      "$HF/${LP}/${LF}/${NM}/${QV}/${VOICE_BASE}.$ext" || warn "voice $ext failed (fallback: espeak)."
  done
  [ -s "$MODELS_DIR/$VOICE_BASE.onnx" ] && PIPER_VOICE="$MODELS_DIR/$VOICE_BASE.onnx"
fi

# ── 5. baresip (the SIP phone) ───────────────────────────────────────────────
c "Configuring baresip (the SIP phone registered on your FRITZ!Box)…"
FB_HOST="$(ask "FRITZ!Box IP address" "192.168.178.1")"
SIP_USER="$(ask "SIP username (from the FRITZ!Box IP-phone you created)" "")"
SIP_PASS="$(ask "SIP password" "")"

BARESIP_DIR="$HOME/.baresip"
mkdir -p "$BARESIP_DIR"
MODDIR="$(dirname "$(find /usr/lib -name 'ctrl_tcp.so' 2>/dev/null | head -1)")"
MODDIR="${MODDIR:-/usr/lib/baresip/modules}"

cat > "$BARESIP_DIR/config" <<EOF
# Minimal baresip config generated by oma-telefon install.sh
module_path             $MODDIR
module                  stdio.so
module                  ctrl_tcp.so
module                  account.so
module                  alsa.so
module                  g711.so
module                  g722.so
ctrl_tcp_listen         127.0.0.1:4444
audio_player            alsa,default
audio_source            alsa,default
audio_alert             alsa,default
EOF

if [ -n "$SIP_USER" ] && [ -n "$SIP_PASS" ]; then
  cat > "$BARESIP_DIR/accounts" <<EOF
<sip:${SIP_USER}@${FB_HOST}>;auth_user=${SIP_USER};auth_pass=${SIP_PASS};answermode=manual;regint=600;mediaenc=
EOF
  chmod 600 "$BARESIP_DIR/accounts"
  ok "baresip account configured for ${SIP_USER}@${FB_HOST}"
else
  warn "No SIP login entered — edit $BARESIP_DIR/accounts later (see README)."
fi

# ── 6. App config + contacts ────────────────────────────────────────────────
[ -f config.yaml ] || cp config.example.yaml config.yaml
[ -f contacts.yaml ] || cp contacts.example.yaml contacts.yaml
python3 - "$FB_HOST" "$LANG_CHOICE" "$VOSK_DIR" "${PIPER_VOICE:-}" <<'PY'
import sys, re, pathlib
host, lang, vosk_dir, piper_voice = sys.argv[1:5]
p = pathlib.Path("config.yaml"); t = p.read_text()
t = re.sub(r'host: ".*"', f'host: "{host}"', t, count=1)
t = re.sub(r'^language: ".*"', f'language: "{lang}"', t, count=1, flags=re.M)
t = re.sub(r'vosk_model: ".*"', f'vosk_model: "{vosk_dir}"', t, count=1)
if piper_voice:
    t = re.sub(r'piper_model: ".*"', f'piper_model: "{piper_voice}"', t, count=1)
p.write_text(t)
print("config.yaml updated.")
PY
ok "config.yaml and contacts.yaml are ready (edit contacts.yaml to add people)."

# ── 7. systemd services (optional) ───────────────────────────────────────────
if [ "$(ask "Install as auto-start background services? (y/n)" "y")" = "y" ]; then
  mkdir -p "$HOME/.config/systemd/user"
  # baresip as a user service
  cat > "$HOME/.config/systemd/user/baresip.service" <<EOF
[Unit]
Description=baresip SIP phone for Oma-Telefon
After=network-online.target sound.target
[Service]
ExecStart=$(command -v baresip) -f $BARESIP_DIR
Restart=on-failure
RestartSec=5
[Install]
WantedBy=default.target
EOF
  cat > "$HOME/.config/systemd/user/oma-telefon.service" <<EOF
[Unit]
Description=Oma-Telefon (voice-controlled phone)
After=baresip.service
Wants=baresip.service
[Service]
WorkingDirectory=$INSTALL_DIR
ExecStart=$INSTALL_DIR/.venv/bin/python -m oma_telefon.app
Restart=on-failure
RestartSec=5
[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now baresip.service oma-telefon.service || \
    warn "Could not start user services (no systemd --user session?). See README."
  loginctl enable-linger "$USER" 2>/dev/null || true
  ok "Services installed. Logs: journalctl --user -u oma-telefon -f"
fi

echo
ok "Done! 🎉"
c "Next:"
echo "  1. Enable the FRITZ!Box call monitor ONCE: dial  #96*5*  on any phone."
echo "  2. Edit your contacts:   nano $INSTALL_DIR/contacts.yaml"
echo "  3. Test now:   cd $INSTALL_DIR && source .venv/bin/activate && python -m oma_telefon.app"
echo "     (dev console: press ENTER to simulate the button, 'ring 0301234' to fake a call)"
