#!/usr/bin/env bash
# =====================================================================
# CallAI - Script de démarrage rapide
# =====================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Vérification de l'environnement virtuel
if [ ! -d "venv" ]; then
    echo "⚙️  Création de l'environnement virtuel venv..."
    python3 -m venv venv
    venv/bin/pip install -r requirements.txt
fi

PYTHON="venv/bin/python"

# Vérification du fichier .env
if [ ! -f ".env" ]; then
    echo "⚠️  Fichier .env absent. Création à partir de .env.example..."
    cp .env.example .env
fi

# Lancement du serveur avec diagnostic automatique
"$PYTHON" app.py
