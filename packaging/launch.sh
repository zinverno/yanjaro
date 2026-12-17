#!/bin/sh
set -eu
prefix=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
export LD_LIBRARY_PATH="$prefix/loader${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$prefix/env/bin/$(basename "$0")" "$@"
