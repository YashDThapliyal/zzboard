#!/bin/sh
# Hand-label the gold set with yes/no answers. Re-run to resume. Then: ./label.sh agreement
cd "$(dirname "$0")"
if [ "$1" = "agreement" ]; then
  exec uv run python scripts/label.py agreement --out labels/agreement.md
fi
exec uv run python scripts/label.py verify
