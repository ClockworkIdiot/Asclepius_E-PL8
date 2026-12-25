#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
# Linux and macOS launcher:  ./epl8-build.sh ["path to the official E-PL8 v1.1 firmware file"]
# Asks for the file if none is given. The result goes to the folder "out" beside this script.
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1

usable() { "$1" -c 'import sys; raise SystemExit(sys.version_info < (3, 10))' >/dev/null 2>&1; }

if usable python3; then python=python3
elif usable python; then python=python
else
    echo "This needs Python 3.10 or newer: https://www.python.org/downloads/" >&2
    exit 1
fi

firmware=${1-}
if [ -z "$firmware" ]; then
    echo "Type the path of your firmware file, or drag the file into this window, and press Return:"
    # no -r on purpose: a dragged file arrives with a backslash before each space
    # shellcheck disable=SC2162
    read firmware
    case $firmware in
        \'*\' | \"*\") firmware=${firmware#?}; firmware=${firmware%?} ;;
    esac
fi
if [ ! -f "$firmware" ]; then
    echo "File not found: $firmware" >&2
    exit 1
fi

exec "$python" "$here/epl8mods.py" "$firmware" "$here/out"
