#!/usr/bin/env bash
# Offline build: compiles src/main + src/test with kotlinc and runs every test class with JUnit 4.
#   ./build.sh          compile and run all tests
#   ./build.sh compile  compile only
set -euo pipefail
cd "$(dirname "$0")"
CP=$(ls libs/*.jar | tr '\n' ':')
rm -rf out
mkdir -p out
echo "compiling..."
kotlinc src/main/kotlin src/test/kotlin -cp "$CP" -d out/classes -jvm-target 21 -nowarn
[ "${1:-}" = compile ] && exit 0
classes=$(cd src/test/kotlin && grep -rl --include='*.kt' '@Test' . | sed -e 's|^\./||' -e 's|\.kt$||' -e 's|/|.|g' | sort)
kotlin -cp "out/classes:$CP" org.junit.runner.JUnitCore $classes
