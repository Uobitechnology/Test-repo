#!/usr/bin/env bash
# AI Failover Gateway - one-shot installer
# Works on: Termux (Android), Ubuntu/Debian/Mint/Kali, Fedora/RHEL, Arch/Manjaro,
#           openSUSE, Alpine, macOS (Homebrew), WSL.   -- UOBI TECHNOLOGY
set -e

echo "== AI Failover Gateway installer =="

SUDO=""
if [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1; then SUDO="sudo"; fi

need_py=0
command -v python3 >/dev/null 2>&1 || need_py=1
command -v git >/dev/null 2>&1 || need_py=1

if [ "$need_py" -eq 1 ]; then
  echo "-> Installing python3 and git ..."
  if [ -n "$PREFIX" ] && [ -d "$PREFIX/bin" ] && command -v pkg >/dev/null 2>&1; then
    pkg update -y && pkg install -y python git nano            # Termux
  elif command -v apt-get >/dev/null 2>&1; then
    $SUDO apt-get update -y && $SUDO apt-get install -y python3 python3-pip git nano   # Ubuntu/Debian/Kali/WSL
  elif command -v dnf >/dev/null 2>&1; then
    $SUDO dnf install -y python3 python3-pip git nano           # Fedora/RHEL
  elif command -v pacman >/dev/null 2>&1; then
    $SUDO pacman -Sy --noconfirm python python-pip git nano     # Arch/Manjaro
  elif command -v zypper >/dev/null 2>&1; then
    $SUDO zypper install -y python3 python3-pip git nano        # openSUSE
  elif command -v apk >/dev/null 2>&1; then
    $SUDO apk add python3 py3-pip git nano                      # Alpine
  elif command -v brew >/dev/null 2>&1; then
    brew install python git                                     # macOS
  else
    echo "Unknown system. Please install Python 3.9+ and git manually, then run this again."
    exit 1
  fi
fi

PY=python3
command -v python3 >/dev/null 2>&1 || PY=python
"$PY" - <<'PYEOF'
import sys
if sys.version_info < (3, 9):
    sys.exit("Python 3.9+ is required, found %s" % sys.version.split()[0])
PYEOF

if [ ! -f .env ]; then
  cp .env.example .env
  echo "-> Created .env  (add your API keys in it)"
else
  echo "-> .env already exists, keeping it"
fi

echo
echo "Done! Next steps:"
echo "  1. Edit your keys :  nano .env"
echo "  2. Test them      :  $PY -m ai_failover check"
echo "  3. Start chatting :  $PY -m ai_failover chat"
echo "  4. Local server   :  $PY -m ai_failover"
