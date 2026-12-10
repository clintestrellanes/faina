#!/usr/bin/env bash
# Optional bare-command shell helper for FAINA — fAInancial Tracker
# Usage: source ./scripts/activate.sh
# Gives direct bare commands (startup, update, viewt, view, help, flog, fadd, fedit, fdel)
# without permanently shadowing system `view` or shell builtin `help` outside this session.

_FAINA_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
_FAINA_BIN="$_FAINA_SCRIPT_DIR/faina.py"

startup() { python3 "$_FAINA_BIN" startup "$@"; }
update()  { python3 "$_FAINA_BIN" update "$@"; }
upgrade() { python3 "$_FAINA_BIN" upgrade "$@"; }
viewt()   { python3 "$_FAINA_BIN" viewt "$@"; }
view()    { python3 "$_FAINA_BIN" view "$@"; }
help()    { python3 "$_FAINA_BIN" help "$@"; }
flog()    { python3 "$_FAINA_BIN" log "$@"; }
fadd()    { python3 "$_FAINA_BIN" add "$@"; }
fedit()   { python3 "$_FAINA_BIN" edit "$@"; }
fdel()    { python3 "$_FAINA_BIN" delete "$@"; }
finbox()  { python3 "$_FAINA_BIN" inbox "$@"; }
faudit()  { python3 "$_FAINA_BIN" audit "$@"; }

faina_deactivate() {
  unset -f startup update upgrade viewt view help flog fadd fedit fdel finbox faudit faina_deactivate
  echo "FAINA bare commands deactivated (use 'faina <cmd>' anytime)."
}

echo "FAINA bare commands active: startup | update | upgrade | viewt | view | help | flog | fadd | fedit | fdel | finbox | faudit"
echo "Tip: run 'faina_deactivate' to restore default shell 'view' and 'help'."
