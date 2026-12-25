#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
# macOS: double-click this file. It runs epl8-build.sh, which asks for the firmware file.
exec sh "${0%/*}/epl8-build.sh" "$@"
