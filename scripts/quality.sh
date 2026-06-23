#!/bin/bash
# Run all quality checks WITHOUT modifying files.
# Intended for CI and pre-commit verification. Exits non-zero if any check fails.
# Run from the project root.
set -e

echo "==> black: verifying formatting"
uv run black --check .

echo "==> ruff: checking for lint issues"
uv run ruff check .

echo ""
echo "All quality checks passed."
