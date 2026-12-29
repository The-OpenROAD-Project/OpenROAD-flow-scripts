#!/usr/bin/env bash

set -euo pipefail

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

if [[ "$OSTYPE" == "darwin"* ]] && [[ $EUID -eq 0 ]]; then
  echo "Do NOT run this script with sudo on macOS"
  exit 1
fi

if [[ "$OSTYPE" != "darwin"* ]] && [[ $EUID -ne 0 ]]; then
  echo "This script must be run with sudo on Linux"
  exit 1
fi

tmpfile=$(mktemp)
# Run separately, not in a pipe, so git errors stand out and set -e stops the script.
git submodule status --recursive > "$tmpfile"

if grep -q "^-" "$tmpfile"; then
  if [[ "$OSTYPE" == "darwin"* ]]; then
    git submodule update --init --recursive
  else
    sudo -u $SUDO_USER git submodule update --init --recursive
  fi
elif grep -q "^+" "$tmpfile"; then
  echo "Submodules are not up to date, run 'git submodule update --recursive' and try again"
  exit 1
fi

if [[ "$OSTYPE" == "darwin"* ]]; then
  if [[ ! -d "$DIR/.venv" ]]; then
    echo "Creating Python virtual environment at $DIR/.venv"
    python3 -m venv "$DIR/.venv"
  fi

  echo "Activating virtual environment"
  source "$DIR/.venv/bin/activate"

  python -m pip install --upgrade pip
fi

"$DIR/etc/DependencyInstaller.sh" -base
if [[ "$OSTYPE" == "darwin"* ]]; then
  "$DIR/etc/DependencyInstaller.sh" -common -prefix="$DIR/dependencies"
else
  sudo -u $SUDO_USER env VIRTUAL_ENV="$DIR/.venv" \
    "$DIR/etc/DependencyInstaller.sh" -common -prefix="$DIR/dependencies"
fi
