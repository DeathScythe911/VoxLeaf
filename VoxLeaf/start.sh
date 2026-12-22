#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
python -m uvicorn voxleaf.main:app --reload --host 127.0.0.1 --port 8000
