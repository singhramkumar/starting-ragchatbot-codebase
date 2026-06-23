#!/bin/bash
# Auto-format the codebase: sort imports, apply autofixes, then format with black.
# Run from the project root.
set -e

# Apply ruff autofixes (import sorting, etc.). Ruff exits non-zero when issues
# remain that it cannot fix automatically; that must not stop black from running,
# so we tolerate a non-zero exit here. Remaining issues are surfaced by lint.sh.
echo "==> ruff: applying autofixes and sorting imports"
uv run ruff check --fix . || true

echo "==> black: formatting code"
uv run black .

echo "Done. Code formatted."
