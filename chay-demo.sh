#!/bin/sh
# macOS, Linux: sh chay-demo.sh
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/vericross ] || { echo "Cài đặt lần đầu, mất vài phút..."; python3 -m venv .venv && .venv/bin/pip install -q ".[camera]" || exit 1; }
exec .venv/bin/python -m vericross menu
