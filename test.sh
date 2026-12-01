#!/usr/bin/env bash
# =====================================================================
# CallAI - Lancement des tests unitaires
# =====================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

venv/bin/pytest -v
