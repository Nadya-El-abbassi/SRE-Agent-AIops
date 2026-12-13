# Service d'inférence : prédiction des retards de vols

API FastAPI qui sert deux modèles scikit-learn entraînés sur *2015 Flight Delays* (Kaggle).
Données : voir `docs/donnees.md`.

- **Régression** : minutes de retard au départ.
- **Classification** : probabilité d'un retard de 15 minutes ou plus.

| Chemin | Rôle |
|---|---|
| `entrainement.ipynb` | entraîne, évalue et sauvegarde les modèles |
| `api/features.py` | préparation des variables (notebook + API) |
| `api/main.py` | l'API : `/health`, `/model`, `/predict` |
| `models/` | modèles entraînés et scores (`metadata.json`) |
| `tests/` | tests de l'API |
| `data/flights.csv` | données (non versionnées) |

## Installer (PowerShell, racine du dépôt)

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r service\requirements.txt -r service\requirements-dev.txt

## Tester et lancer (dans le dossier service)

    ruff check api tests
    python -m pytest -q
    uvicorn api.main:app --port 8000

Documentation interactive : http://127.0.0.1:8000/docs

## Réentraîner (optionnel)

Placer `flights.csv` dans `service/data/`, puis :

    jupyter nbconvert --to notebook --execute --inplace entrainement.ipynb
## Docker

    docker build -t skypulse-api:dev service
    docker run --rm -p 8002:8000 skypulse-api:dev

Image publiée automatiquement à chaque fusion dans main :
`ghcr.io/nadya-el-abbassi/sre-agent-aiops/service:<commit>` et `:latest`.