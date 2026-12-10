#!/usr/bin/env bash
# Cross-platform post-clone installer for FAINA — fAInancial Tracker (Linux PC + Android Termux)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BARE_MODE=0
DEVICE_ARG=""
DATA_REPO=""
GH_MODE=0
LOCAL_ONLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bare) BARE_MODE=1; shift ;;
    --device) DEVICE_ARG="${2:-}"; shift 2 ;;
    --data-repo) DATA_REPO="${2:-}"; shift 2 ;;
    --gh) GH_MODE=1; shift ;;
    --local-only|--no-prompt) LOCAL_ONLY=1; shift ;;
    *)
      echo "Usage: ./setup.sh [--device pc|phone] [--gh | --data-repo <private-git-url> | --local-only] [--bare]"
      exit 1
      ;;
  esac
done

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  FAINA — fAInancial Tracker Setup"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# 1. Check dependencies
if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required. On Termux run: pkg install python git" >&2
  exit 1
fi
if ! command -v git >/dev/null 2>&1; then
  echo "Error: git is required. On Termux run: pkg install git" >&2
  exit 1
fi

# 2. Ensure executable bits
chmod +x "$REPO_ROOT/faina.py" \
         "$REPO_ROOT/setup.sh" \
         "$REPO_ROOT/scripts/activate.sh" \
         "$REPO_ROOT/.githooks/pre-commit" \
         "$REPO_ROOT/.agents/hooks/session_start.py" \
         "$REPO_ROOT/.agents/hooks/protect_ledger.py" \
         "$REPO_ROOT/.agents/hooks/validate_ledger.py"

# 3. Detect Termux vs Linux bin directory
if [[ -n "${TERMUX_VERSION:-}" || "${PREFIX:-}" == /data/data/com.termux* ]]; then
  BIN_DIR="${PREFIX}/bin"
  PLATFORM_NAME="Termux (Android)"
else
  BIN_DIR="${HOME}/.local/bin"
  PLATFORM_NAME="Linux / Desktop"
fi
mkdir -p "$BIN_DIR"
ln -sf "$REPO_ROOT/faina.py" "$BIN_DIR/faina"
echo "✓ Installed 'faina' CLI -> $BIN_DIR/faina ($PLATFORM_NAME)"

# 4. Activate outer public repo pre-commit hook (prevents accidental data/ commits)
if git -C "$REPO_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git -C "$REPO_ROOT" config core.hooksPath .githooks
  echo "✓ Activated public app pre-commit guard (.githooks/pre-commit)"
fi

# 5. Initialize device profile & check whether data/ already has a private remote
HAS_DATA_REMOTE="$(python3 - "$REPO_ROOT" "$DEVICE_ARG" <<'PY'
import sys
from pathlib import Path
repo = Path(sys.argv[1])
dev_arg = sys.argv[2] or None
sys.path.insert(0, str(repo))
from core.config import save_device_config
from core.sync_engine import get_sync_status

cfg = save_device_config(device_id=dev_arg, root=repo)
print(f"✓ Device profile: {cfg['device_id']} ({cfg['platform']})", file=sys.stderr)
st = get_sync_status(repo)
print("1" if st.get("has_origin") else "0")
PY
)"

# 6. Configure Private Data Vault (explicit flag, interactive wizard, or local-only)
if [[ -n "$DATA_REPO" ]]; then
  python3 "$REPO_ROOT/faina.py" connect-data "$DATA_REPO"
elif [[ "$GH_MODE" -eq 1 ]]; then
  python3 "$REPO_ROOT/faina.py" connect-data --gh
elif [[ "$HAS_DATA_REMOTE" == "1" ]]; then
  echo "✓ Private data/ vault is already linked to a GitHub remote."
elif [[ "$LOCAL_ONLY" -eq 0 && -t 0 ]]; then
  echo ""
  echo "How would you like to store your personal financial data?"
  echo "  1) Automatic GitHub setup via gh CLI (login + create/link PRIVATE data repo) [Recommended]"
  echo "  2) Paste an existing private GitHub repo URL manually"
  echo "  3) Local-only for now (run 'faina connect-data --gh' anytime later)"
  read -r -p "Choose [1/2/3] (default 1): " VAULT_CHOICE || VAULT_CHOICE="3"
  VAULT_CHOICE="${VAULT_CHOICE:-1}"
  case "$VAULT_CHOICE" in
    1)
      python3 "$REPO_ROOT/faina.py" connect-data --gh || true
      ;;
    2)
      read -r -p "Private GitHub repo URL (e.g. https://github.com/<you>/faina-data.git): " MANUAL_URL || MANUAL_URL=""
      if [[ -n "${MANUAL_URL// /}" ]]; then
        python3 "$REPO_ROOT/faina.py" connect-data "$MANUAL_URL" || true
      else
        python3 -c "import sys; sys.path.insert(0, '$REPO_ROOT'); from core.sync_engine import ensure_data_repo_initialized; ensure_data_repo_initialized('$REPO_ROOT')"
        echo "✓ Initialized local nested vault in data/."
      fi
      ;;
    *)
      python3 -c "import sys; sys.path.insert(0, '$REPO_ROOT'); from core.sync_engine import ensure_data_repo_initialized; ensure_data_repo_initialized('$REPO_ROOT')"
      echo "✓ Initialized local nested vault in data/ (run 'faina connect-data --gh' anytime to enable sync)."
      ;;
  esac
else
  python3 -c "import sys; sys.path.insert(0, '$REPO_ROOT'); from core.sync_engine import ensure_data_repo_initialized; ensure_data_repo_initialized('$REPO_ROOT')"
  echo "✓ Initialized local nested vault in data/ (run 'faina connect-data --gh' anytime to enable sync)."
fi

# 7. Optional bare aliases in ~/.bashrc
if [[ "$BARE_MODE" -eq 1 ]]; then
  RC_FILE="${HOME}/.bashrc"
  MARKER="# FAINA bare commands"
  if ! grep -q "$MARKER" "$RC_FILE" 2>/dev/null; then
    {
      echo ""
      echo "$MARKER"
      echo "alias startup='faina startup'"
      echo "alias update='faina update'"
      echo "alias viewt='faina viewt'"
      echo "alias fview='faina view'"
      echo "alias fhelp='faina help'"
      echo "alias flog='faina log'"
    } >> "$RC_FILE"
    echo "✓ Added non-colliding bare aliases to $RC_FILE (startup, update, viewt, fview, fhelp, flog)"
  else
    echo "✓ Bare aliases already present in $RC_FILE"
  fi
fi

# 8. PATH hint
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo ""
  echo "! Note: Add $BIN_DIR to your PATH:"
  echo "    export PATH=\"$BIN_DIR:\$PATH\""
fi

echo ""
echo "Ready! Quick commands:"
echo "  faina help                  Show full command reference"
echo "  faina connect-data --gh     Automatic GitHub login + PRIVATE data repo setup"
echo "  faina startup               2-way semantic sync on your private data/ vault"
echo "  faina update \"msg\"          Commit & push your private data/ vault"
echo "  faina upgrade               Pull latest FAINA app updates (keeps data/ safe)"
echo "  faina viewt                 View tracker in terminal"
echo "  faina view                  Sync data/ & launch HTML dashboard"
echo ""
echo "Want bare 'startup', 'update', 'upgrade', 'viewt', 'view', 'help' in this shell?"
echo "  source \"$REPO_ROOT/scripts/activate.sh\""
