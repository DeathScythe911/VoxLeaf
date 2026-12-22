#!/bin/sh
set -eu
# Review costs, provision server and configure DOMAIN before running.
docker compose config --quiet
docker compose build --pull
docker compose run --rm --no-deps app python scripts/download-local-models.py
docker compose up -d --wait
