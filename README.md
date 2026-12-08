# CallAI — Assistant Téléphonique Intelligent

Assistant vocal téléphonique automatisé en Python basé sur **Flask**, **Twilio Voice (TwiML)** et **Anthropic Claude**.

L'assistant prend vos appels en votre absence, recueille les informations clés auprès de l'appelant (nom, numéro de rappel, objet de l'appel) dans un français naturel et fluide, puis vous transmet immédiatement un résumé structuré par courriel.

---

## 📁 Architecture du projet

```text
Python_automate/
├── app.py               # Serveur Flask & endpoints Webhooks Twilio (/voice, /gather, /call-status, /)
├── conversation.py      # Gestionnaire d'état en mémoire vive (messages, silences, statuts par CallSid)
├── llm_helper.py        # Intégration Claude (Anthropic) : dialogue interactif, extraction JSON & résumé
├── email_helper.py      # Notification par courriel HTML / texte (SMTP, Resend par défaut) avec archivage local de secours
├── simulate_call.py     # Simulateur d'appels interactif et automatisé (testable en ligne de commande)
├── requirements.txt     # Dépendances Python du projet
├── pytest.ini           # Configuration du framework de test
├── .env.example         # Modèle des variables d'environnement
├── .gitignore           # Fichiers et dossiers exclus du suivi Git
├── tests/               # Suite de tests unitaires et d'intégration
│   ├── test_app.py
│   ├── test_conversation.py
│   ├── test_llm_helper.py
│   └── test_email_helper.py
└── local_emails/        # Copies locales des résumés générés (hors ligne ou échec SMTP)
```

---

## 🚀 Fonctionnalités & Améliorations clés

- **Dialogue naturel guidé** : Pose une question à la fois, s'adapte à ce que l'appelant a déjà dit, et conclut poliment dès que les 3 éléments sont obtenus.
- **Résilience aux silences & bruits** : Détection des silences consécutifs avec relance polie et raccrochage automatique après dépassement du seuil de tolérance (évite les boucles infinies de facturation).
- **Formatage TwiML conforme** : Réponses avec `Content-Type: application/xml` et voix naturelle française québécoise (`Polly.Chantal` / `fr-CA`).
- **Tolérance aux pannes LLM & parsing sécurisé** : Nettoyage automatique des blocs Markdown pour éviter que la voix de synthèse ne lise du JSON à voix haute, et messages de courtoisie de secours en cas d'indisponibilité de l'API.
- **Notification par courriel enrichie** : Messages au format multipart (texte brut + HTML soigné) avec horodatage, numéro d'appel et degré d'urgence.
- **Mode hors-ligne / Archivage local** : Si le serveur SMTP n'est pas configuré, les résumés sont automatiquement enregistrés dans le dossier `local_emails/`.
- **Simulateur d'appel CLI (`simulate_call.py`)** : Permet de tester et valider l'expérience conversationnelle directement dans votre terminal sans dépenser de crédits Twilio ni ouvrir de tunnel ngrok.
- **Suite de tests automatisée (`pytest`)** : 24 tests unitaires couvrant 100% des cas nominaux et d'erreur.

---

## 🛠️ Installation

### 1. Cloner et préparer l'environnement

```bash
cd Python_automate

# Créer un environnement virtuel Python
python3 -m venv venv

# Activer l'environnement
# Linux / macOS :
source venv/bin/activate
# Windows :
venv\Scripts\activate

# Installer les dépendances
pip install -r requirements.txt
```

### 2. Configurer les variables d'environnement

Copiez le fichier d'exemple `.env.example` en `.env` :

```bash
cp .env.example .env
```

Puis ouvrez `.env` et ajustez les paramètres :

```ini
# Clé API Anthropic (https://console.anthropic.com)
ANTHROPIC_API_KEY=sk-ant-api03-...
ANTHROPIC_MODEL=claude-haiku-4-5

# Nom du propriétaire de la ligne
OWNER_NAME=M. Ali

# Paramètres de synthèse vocale Twilio
VOICE_LANGUAGE=fr-CA
VOICE_NAME=Polly.Chantal

# Configuration courriel (Resend par SMTP, connexion SSL sur le port 465)
EMAIL_HOST=smtp.resend.com
EMAIL_PORT=465
EMAIL_USER=resend
EMAIL_PASSWORD=re_votre_cle_api_resend
EMAIL_FROM="Nom <bonjour@votredomaine.ca>"
RECIPIENT_EMAIL=destinataire.du.resume@gmail.com

# Tunnel ngrok (optionnel) : démarré automatiquement si un jeton est fourni
NGROK_AUTHTOKEN=votre_jeton_ngrok
NGROK_URL=https://votre-domaine-reserve.ngrok-free.dev

# Serveur Flask
PORT=5000
DEBUG=False
```

> **Note** : le port 465 utilise une connexion SSL directe (`SMTP_SSL`); les autres ports utilisent STARTTLS. Pour Gmail, utilisez `SMTP_SERVER=smtp.gmail.com`, `SMTP_PORT=587` et un mot de passe d'application. Ne versionnez jamais votre fichier `.env`.

---

## 🧪 Tests & Simulation

### 1. Exécuter les tests unitaires

Pour lancer l'ensemble des tests automatisés :

```bash
pytest -v
```

Tous les tests doivent être au vert (`24 passed`).

### 2. Tester avec le simulateur d'appel (CLI)

Vous pouvez tester l'assistant immédiatement dans votre terminal sans avoir besoin de Twilio :

```bash
# Mode automatique hors-ligne (simulation complète pré-enregistrée)
python simulate_call.py --auto --mock-llm

# Mode interactif hors-ligne (vous dialoguez au clavier sans clé Anthropic)
python simulate_call.py --mock-llm

# Mode interactif réel (utilise votre vraie clé Anthropic définie dans .env)
python simulate_call.py
```

---

## 🌐 Déploiement en développement (Twilio + ngrok)

### 1. Démarrer le serveur Flask

```bash
python app.py
```
Le serveur écoute par défaut sur `http://localhost:5000`. Vous pouvez tester son statut à l'adresse `http://localhost:5000/`.

### 2. Exposer le port avec ngrok

Dans un second terminal :

```bash
ngrok http 5000
```
Copiez l'URL HTTPS générée (ex : `https://xyz123.ngrok-free.app`).

### 3. Configurer les Webhooks sur la console Twilio

1. Rendez-vous sur [console.twilio.com](https://console.twilio.com) > **Phone Numbers** > **Manage** > **Active numbers**.
2. Cliquez sur votre numéro de téléphone.
3. Sous la section **Voice Configuration** :
   - **A CALL COMES IN** : Sélectionner `Webhook`, URL : `https://TON-URL-NGROK.ngrok-free.app/voice`, Méthode : `HTTP POST`.
   - **CALL STATUS CHANGES** : URL : `https://TON-URL-NGROK.ngrok-free.app/call-status`, Méthode : `HTTP POST`.
4. Enregistrez la configuration (**Save configuration**).

Vous pouvez désormais composer votre numéro Twilio : l'assistant décrochera et vous répondra !

---

## 🏭 Mise en production

Pour un déploiement continu et pérenne (sur un VPS, Railway, Render, Fly.io ou Docker) :

### Exécution avec Gunicorn (Serveur WSGI multi-workers)

```bash
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

### Exemple de configuration systemd (`/etc/systemd/system/callai.service`)

```ini
[Unit]
Description=CallAI Voice Assistant
After=network.target

[Service]
User=mr-robot
WorkingDirectory=/home/mr-robot/Python_automate
EnvironmentFile=/home/mr-robot/Python_automate/.env
ExecStart=/home/mr-robot/Python_automate/venv/bin/gunicorn -w 4 -b 127.0.0.1:5000 app:app
Restart=always

[Install]
WantedBy=multi-user.target
```

Activez le service avec :
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now callai
```