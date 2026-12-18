#!/bin/bash
# setup.sh <workdir>: compile the original tabfmt (stripped, no source) into <workdir>/bin/tabfmt
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1/bin"
gcc -O2 -s -o "$1/bin/tabfmt" "$here/hidden/src/tabfmt.c"
