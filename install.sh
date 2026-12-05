#!/usr/bin/env bash
# install.sh - set up everything shotcrop needs, then install shotcrop itself.
#
# What it does:
#   1. Installs system packages (python3 + Pillow, ImageMagick, Tesseract, curl,
#      and screenshot / key-press tools for your display server).
#   2. Downloads the high-accuracy ("tessdata_best") Persian + English OCR models
#      into ~/.local/share/shotcrop/tessdata and points shotcrop at them.
#   3. Copies shotcrop.py (next to this script) to ~/.local/bin/shotcrop.
#   4. Verifies every requirement and prints a summary.
#
# Safe to re-run. Only the package step needs root (it uses sudo if needed).
# Supports: apt (Debian/Ubuntu), pacman (Arch), dnf (Fedora), zypper (openSUSE).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$HOME/.local/bin"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/shotcrop/tessdata"
CONFIG="$HOME/.config/shotcrop.json"          # same path shotcrop.py uses
MODEL_URL="https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main"
MODELS=(fas eng)

ASSUME_YES=0
DO_PACKAGES=1
DO_MODELS=1
FORCE_MODELS=0
DISPLAY_KIND=""

usage() {
  cat <<EOF
Usage: ./install.sh [options]

  -y, --yes            don't ask for confirmation
  --display KIND       wayland | x11 | both   (default: detect from session)
  --no-packages        skip installing system packages
  --no-models          skip downloading the high-accuracy OCR models
                       (the distro's own language packages are used instead)
  --force-models       re-download the OCR models even if present
  -h, --help           show this help
EOF
}

while (($#)); do
  case "$1" in
    -y|--yes) ASSUME_YES=1 ;;
    --no-packages) DO_PACKAGES=0 ;;
    --no-models) DO_MODELS=0 ;;
    --force-models) FORCE_MODELS=1 ;;
    --display) shift; DISPLAY_KIND="${1:-}" ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

if [[ -n "$DISPLAY_KIND" && ! "$DISPLAY_KIND" =~ ^(wayland|x11|both)$ ]]; then
  echo "--display must be wayland, x11 or both" >&2
  exit 2
fi

# ---------- output helpers ----------
if [[ -t 1 ]]; then
  B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; N=$'\e[0m'
else
  B=""; G=""; Y=""; R=""; N=""
fi
step() { printf '\n%s==> %s%s\n' "$B" "$*" "$N"; }
ok()   { printf '  %s✓%s %s\n' "$G" "$N" "$*"; }
warn() { printf '  %s!%s %s\n' "$Y" "$N" "$*" >&2; }
bad()  { printf '  %s✗%s %s\n' "$R" "$N" "$*" >&2; }
have() { command -v "$1" >/dev/null 2>&1; }

# ---------- detect environment ----------
if [[ -z "$DISPLAY_KIND" ]]; then
  case "${XDG_SESSION_TYPE:-}" in
    wayland) DISPLAY_KIND=wayland ;;
    x11)     DISPLAY_KIND=x11 ;;
    *)       DISPLAY_KIND=both ;;
  esac
fi

PM=""
for candidate in apt-get pacman dnf zypper; do
  if have "$candidate"; then PM="$candidate"; break; fi
done

SUDO=""
CAN_ROOT=1
if [[ $EUID -ne 0 ]]; then
  if have sudo; then SUDO="sudo"; else CAN_ROOT=0; fi
fi

# package names per distro family
CORE=(); LANGPKGS=(); WAYLAND_PKGS=(); X11_PKGS=()
case "$PM" in
  apt-get)
    CORE=(python3 python3-pil imagemagick tesseract-ocr curl)
    LANGPKGS=(tesseract-ocr-fas tesseract-ocr-eng)
    WAYLAND_PKGS=(grim wtype); X11_PKGS=(maim xdotool) ;;
  pacman)
    CORE=(python python-pillow imagemagick tesseract curl)
    LANGPKGS=(tesseract-data-fas tesseract-data-eng)
    WAYLAND_PKGS=(grim wtype); X11_PKGS=(maim xdotool) ;;
  dnf)
    CORE=(python3 python3-pillow ImageMagick tesseract curl)
    LANGPKGS=(tesseract-langpack-fas tesseract-langpack-eng)
    WAYLAND_PKGS=(grim wtype); X11_PKGS=(maim xdotool) ;;
  zypper)
    CORE=(python3 python3-Pillow ImageMagick tesseract-ocr curl)
    LANGPKGS=(tesseract-ocr-traineddata-persian tesseract-ocr-traineddata-english)
    WAYLAND_PKGS=(grim wtype); X11_PKGS=(maim xdotool) ;;
esac

DISPLAY_PKGS=()
case "$DISPLAY_KIND" in
  wayland) DISPLAY_PKGS=("${WAYLAND_PKGS[@]}") ;;
  x11)     DISPLAY_PKGS=("${X11_PKGS[@]}") ;;
  both)    DISPLAY_PKGS=("${WAYLAND_PKGS[@]}" "${X11_PKGS[@]}") ;;
esac

pm_install() {
  case "$PM" in
    apt-get) $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" ;;
    pacman)  $SUDO pacman -S --needed --noconfirm "$@" ;;
    dnf)     $SUDO dnf install -y "$@" ;;
    zypper)  $SUDO zypper --non-interactive install "$@" ;;
  esac
}

# ---------- plan + confirmation ----------
if [[ ! -f "$HERE/shotcrop.py" ]]; then
  bad "shotcrop.py not found next to install.sh ($HERE)"
  exit 1
fi

step "Plan"
echo "  Display server : $DISPLAY_KIND"
if ((DO_PACKAGES)); then
  if [[ -n "$PM" ]]; then
    echo "  Package manager: $PM${SUDO:+ (via sudo)}"
    echo "  Packages       : ${CORE[*]} ${DISPLAY_PKGS[*]}"
  else
    echo "  Package manager: none recognised - system packages must be installed by hand"
  fi
else
  echo "  Packages       : skipped (--no-packages)"
fi
if ((DO_MODELS)); then
  echo "  OCR models     : ${MODELS[*]} (tessdata_best) -> $DATA_DIR"
else
  echo "  OCR models     : skipped (--no-models), distro language packages instead"
fi
echo "  shotcrop       : $BIN_DIR/shotcrop"

if ((!ASSUME_YES)) && [[ -t 0 ]]; then
  read -r -p "Proceed? [Y/n] " reply
  if [[ "$reply" =~ ^[Nn] ]]; then echo "Aborted."; exit 1; fi
fi

# ---------- 1. system packages ----------
if ((DO_PACKAGES)); then
  step "System packages"
  if [[ -z "$PM" ]]; then
    warn "Unrecognised package manager. Install by hand: python3, Pillow, ImageMagick,"
    warn "tesseract, curl, and (wayland) grim + wtype or (x11) maim + xdotool."
  elif ((!CAN_ROOT)); then
    warn "Not root and sudo not found - skipping package installation."
  else
    [[ "$PM" == apt-get ]] && { $SUDO apt-get update -qq || warn "apt-get update failed; continuing"; }
    if pm_install "${CORE[@]}"; then
      ok "core packages installed"
    else
      bad "installing core packages failed"
    fi
    # screenshot / key tools: install one by one so a missing one doesn't abort the rest
    for pkg in "${DISPLAY_PKGS[@]}"; do
      if pm_install "$pkg"; then ok "$pkg"; else warn "could not install $pkg (not packaged for your distro?)"; fi
    done
  fi
fi

# Pillow fallback if the distro package isn't visible to the python3 on PATH
if have python3 && ! python3 -c "import PIL" 2>/dev/null; then
  warn "Pillow not importable from $(command -v python3); trying pip --user"
  if python3 -m pip install --user pillow >/dev/null 2>&1; then
    ok "Pillow installed with pip --user"
  else
    warn "pip failed (externally-managed Python?). Install your distro's Pillow package, or use a venv."
  fi
fi

# ---------- 2. OCR models ----------
MODELS_OK=0
if ((DO_MODELS)); then
  step "OCR models (tessdata_best)"
  mkdir -p "$DATA_DIR"
  fetch() {
    local url=$1 dest=$2 tmp
    tmp="$(mktemp)"
    if have curl; then
      curl -fsSL --retry 3 -o "$tmp" "$url" || { rm -f "$tmp"; return 1; }
    elif have wget; then
      wget -q -O "$tmp" "$url" || { rm -f "$tmp"; return 1; }
    else
      rm -f "$tmp"; return 1
    fi
    if [[ $(wc -c <"$tmp") -lt 1000000 ]]; then rm -f "$tmp"; return 1; fi
    mv "$tmp" "$dest"; chmod 644 "$dest"
  }
  all_present=1
  for lang in "${MODELS[@]}"; do
    dest="$DATA_DIR/$lang.traineddata"
    if [[ -s "$dest" && $FORCE_MODELS -eq 0 ]]; then
      ok "$lang already present"
    elif fetch "$MODEL_URL/$lang.traineddata" "$dest"; then
      ok "downloaded $lang ($(du -h "$dest" | cut -f1))"
    else
      bad "download of $lang failed"; all_present=0
    fi
  done
  MODELS_OK=$all_present
fi

# If we aren't using the best models, make sure distro language packs are there.
if ((!MODELS_OK)) && ((DO_PACKAGES)) && [[ -n "$PM" ]] && ((CAN_ROOT)); then
  step "Distro OCR language packages (fallback)"
  for pkg in "${LANGPKGS[@]}"; do
    if pm_install "$pkg"; then ok "$pkg"; else warn "could not install $pkg"; fi
  done
fi

# ---------- 3. install shotcrop + config ----------
step "Installing shotcrop"
mkdir -p "$BIN_DIR"
install -m 755 "$HERE/shotcrop.py" "$BIN_DIR/shotcrop"
ok "$BIN_DIR/shotcrop"

if ((MODELS_OK)) && have python3; then
  python3 - "$CONFIG" "$DATA_DIR" <<'PY'
import json, os, sys
path, data = sys.argv[1:3]
try:
    with open(path) as f:
        cfg = json.load(f)
except (OSError, ValueError):
    cfg = {}
if not cfg.get("ocr_tessdata"):        # never overwrite a folder the user chose
    cfg["ocr_tessdata"] = data
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(cfg, f, indent=2)
    print("  set OCR tessdata folder in", path)
else:
    print("  kept your existing OCR tessdata folder:", cfg["ocr_tessdata"])
PY
fi

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) warn "$BIN_DIR is not in your PATH - add this to your shell profile:"
     warn "    export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
esac

# ---------- 4. verify ----------
step "Verifying"
FAILED=0
check() {  # description, command...
  local desc=$1; shift
  if "$@" >/dev/null 2>&1; then ok "$desc"; else bad "$desc"; FAILED=1; fi
}
check "python3 with curses"            python3 -c "import curses"
check "Pillow (auto-crop, OCR fixes)"  python3 -c "import PIL"
if have magick || have convert; then ok "ImageMagick ($(have magick && echo magick || echo convert))"; else bad "ImageMagick"; FAILED=1; fi

if have tesseract; then
  if ((MODELS_OK)); then langs="$(TESSDATA_PREFIX="$DATA_DIR" tesseract --list-langs 2>&1 || true)"
  else langs="$(tesseract --list-langs 2>&1 || true)"; fi
  for lang in "${MODELS[@]}"; do
    if grep -qx "$lang" <<<"$langs"; then ok "tesseract language: $lang"; else bad "tesseract language: $lang"; FAILED=1; fi
  done
else
  bad "tesseract"; FAILED=1
fi

want_wayland=0; want_x11=0
[[ "$DISPLAY_KIND" =~ ^(wayland|both)$ ]] && want_wayland=1
[[ "$DISPLAY_KIND" =~ ^(x11|both)$ ]] && want_x11=1
shot_ok=0; key_ok=0
if ((want_wayland)); then
  if have grim; then shot_ok=1; fi
  if have wtype; then key_ok=1; fi
fi
if ((want_x11)); then
  if have maim || have scrot || have import; then shot_ok=1; fi
  if have xdotool; then key_ok=1; fi
fi
if ((shot_ok)); then ok "screenshot tool"; else bad "screenshot tool (grim on Wayland; maim, scrot or import on X11)"; FAILED=1; fi
if ((key_ok)); then ok "key-press tool"; else bad "key-press tool (wtype on Wayland; xdotool on X11)"; FAILED=1; fi

if [[ "${XDG_SESSION_TYPE:-}" == wayland && "${XDG_CURRENT_DESKTOP:-}" == *GNOME* ]]; then
  warn "GNOME on Wayland doesn't support grim/wtype; screenshots and key presses"
  warn "will not work there. Use an X11 session, or a wlroots compositor (Sway, Hyprland...)."
fi

echo
if ((FAILED)); then
  bad "Some requirements are missing - see the ✗ lines above, fix them, and re-run ./install.sh"
  exit 1
fi
printf '%sAll set.%s Run:  shotcrop\n' "$G$B" "$N"
