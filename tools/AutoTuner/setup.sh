#!/usr/bin/env bash

script_dir="$(dirname "${BASH_SOURCE[0]}")"

venv_path="$script_dir/autotuner_env/bin/activate"
if [ ! -f "$venv_path" ]; then
  echo "Error: Virtual environment activation script not found at $venv_path"
  echo "Please run installer.sh for installing the packages."
  exit 1
fi

source "$venv_path"
echo "Virtual environment activated successfully."

AUTOTUNER_SHARED_DIR=$HOME/.local/shared-data/autotuner
mkdir -p $AUTOTUNER_SHARED_DIR
chmod 777 $AUTOTUNER_SHARED_DIR
