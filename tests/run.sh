#!/bin/sh
set -eu
test_dir=$(CDPATH= cd -P "$(dirname "$0")" && pwd -P)
temp_dir=$(mktemp -d)
work=$(CDPATH= cd -P "$temp_dir" && pwd -P)
trap 'find "$work" -depth -delete' 0
trap 'exit 1' HUP INT TERM
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$work" XDG_CACHE_HOME="$work/cache"
"${PYTHON:-python3}" -B "$test_dir/check.py" "$work"
