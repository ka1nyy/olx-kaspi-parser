#!/usr/bin/env bash
# Build a program that runs without Python, for the system this script runs on.
set -euo pipefail
cd "$(dirname "$0")/.."

uv run --locked --all-extras --with pyinstaller==6.* pyinstaller tools/app.py \
  --onefile --name olx-kaspi-parser --collect-data olx_kaspi_parser \
  --distpath dist/bin --workpath build --specpath build --log-level WARN

cp LICENSE README.md README.ru.md dist/bin/
case "$(uname -s)" in
  MINGW* | MSYS*) (cd dist/bin && 7z a -bso0 ../olx-kaspi-parser-Windows.zip .) ;;
  *) tar czf "dist/olx-kaspi-parser-$(uname -s)-$(uname -m).tar.gz" -C dist/bin . ;;
esac
