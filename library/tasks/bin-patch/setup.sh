#!/bin/bash
# setup.sh <workdir>: compile the shipped ledgerchk (stripped, no source) into <workdir>/bin/ledgerchk
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1/bin"
"$here/hidden/build.sh" "$here/hidden/src/ledgerchk.c" "$1/bin/ledgerchk"
