#!/bin/bash
# build.sh SRC OUT [extra gcc flags]: the exact flags used for the shipped binary (deterministic)
set -euo pipefail
src=$1 out=$2; shift 2
gcc -std=c11 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fPIE -pie -s "$@" -o "$out" "$src"
