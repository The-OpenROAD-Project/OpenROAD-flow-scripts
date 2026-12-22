#!/usr/bin/env bash

# Get the directory where the script is located
script_dir="$(dirname "${BASH_SOURCE[0]}")"

# Succeeds only if the Python interpreter $1 is 3.12 or newer, the same minimum
# as requires-python in pyproject.toml.
check_python() {
    "$1" -c '
import sys
if sys.version_info < (3, 12):
    sys.exit("ERROR: AutoTuner needs Python 3.12 or newer; %s is %s."
             % (sys.executable, sys.version.split()[0]))
'
}

# Define the virtual environment name
venv_name="autotuner_env"
venv_python="$script_dir/$venv_name/bin/python3"
# venv keeps the interpreter of an existing environment, so check that one.
if [[ ! -e "$venv_python" && ! -L "$venv_python" ]]; then
    check_python python3 || exit 1
    python3 -m venv "$script_dir/$venv_name" || exit 1
elif ! check_python "$venv_python"; then
    echo "Remove $script_dir/$venv_name and run this script again with Python 3.12 or newer." >&2
    exit 1
fi
source "$script_dir/$venv_name/bin/activate"

retry_count=0
max_retries=5
success=false

while [[ $retry_count -lt $max_retries ]]; do
    if pip3 cache purge && pip3 install --no-cache-dir -U -r "$script_dir/requirements.txt"; then
        success=true
        break
    else
        retry_count=$((retry_count + 1))
        echo "Attempt $retry_count failed. Retrying in 1 minute..."
        sleep 60
    fi
done

if [ "$success" = false ]; then
    echo "Failed to install requirements after $max_retries attempts."
    deactivate
    exit 1
fi

if ! pip3 install --no-cache-dir -e "$script_dir"; then
    echo "Failed to install AutoTuner."
    deactivate
    exit 1
fi
deactivate
