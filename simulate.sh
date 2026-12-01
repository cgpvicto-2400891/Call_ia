#!/usr/bin/env bash
# =====================================================================
# CallAI - Lancement du simulateur d'appel
# =====================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PYTHON="venv/bin/python"

echo "Sélectionnez le mode de test :"
echo "1) Simulation automatique hors-ligne (démo rapide sans clé)"
echo "2) Simulation interactive hors-ligne (dialogue au clavier sans clé)"
echo "3) Simulation interactive réelle (avec votre clé Anthropic du .env)"
read -rp "Votre choix [1/2/3] (défaut 1) : " CHOIX

case "$CHOIX" in
    2)
        "$PYTHON" simulate_call.py --mock-llm
        ;;
    3)
        "$PYTHON" simulate_call.py
        ;;
    *)
        "$PYTHON" simulate_call.py --auto --mock-llm
        ;;
esac
