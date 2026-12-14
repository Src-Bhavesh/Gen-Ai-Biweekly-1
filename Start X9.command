#!/bin/zsh
set -eu
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo 'Follow the Python setup in README.md before launching.'
  exit 1
fi
exec .venv/bin/python app.py --open
