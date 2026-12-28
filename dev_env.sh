#!/usr/bin/env bash
#
# Set developer paths and environment variables here,
# user settings go in ./env.sh
function __setpaths() {
    local DIR=$(readlink -f "$(dirname "${BASH_SOURCE[0]:-${(%):-%x}}")")
    [ "$(find $DIR/dependencies -type f -user root)" ] && echo "WARNING! Files set up by sudo found in $DIR"
    export PATH="$DIR/dependencies/bin:$PATH"

    if [[ "$OSTYPE" == "darwin"* ]]; then
        export QT_QPA_PLATFORM=cocoa
    fi
}
__setpaths
unset -f __setpaths
