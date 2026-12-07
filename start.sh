#!/bin/sh
# First boot on an empty volume: start from the card data shipped in seed/ (the daily job refreshes it).
set -e
mkdir -p data
if [ ! -f data/cards.sqlite ]; then
  echo "no card data yet: unpacking seed/cards-seed.sqlite.gz"
  gunzip -c seed/cards-seed.sqlite.gz > data/cards.sqlite
fi
exec python -m uvicorn --app-dir . game.server:app --host 0.0.0.0 --port "${PORT:-8000}"
