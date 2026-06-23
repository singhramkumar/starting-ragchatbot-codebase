#!/bin/bash
# Lint the codebase without modifying files (reports issues only).
# Run from the project root.
set -e

echo "==> ruff: checking for lint issues"
uv run ruff check .

echo "Lint check passed."
