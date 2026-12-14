"""API de prédiction des retards de vols.

Lancer depuis le dossier service :  uvicorn api.main:app --port 8000
Documentation interactive :        http://127.0.0.1:8000/docs
Métriques Prometheus :             http://127.0.0.1:8000/metrics
"""
import json
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from api import chaos
from api.features import build_features

MODELS = Path(__file__).resolve().parent.parent / "models"
regression = joblib.load(MODELS / "regression.joblib")
classification = joblib.load(MODELS / "classification.joblib")
metadata = json.loads((MODELS / "metadata.json").read_text(encoding="utf-8"))

app = FastAPI(title="Prédiction des retards de vols")

# --- Logs JSON : une ligne par événement, lisible par Loki et par l'agent ------------------
logger = logging.getLogger("service")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler(sys.stdout))
logger.propagate = False


def log_json(niveau: str, message: str, **champs):
    """Écrit une ligne JSON : date, niveau, message et champs utiles."""
    ligne = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
             "niveau": niveau, "message": message, **champs}
    logger.info(json.dumps(ligne, ensure_ascii=False))


# --- Métriques Prometheus ---------------------------------------------------------------
REQUETES = Counter("http_requests_total", "Nombre de requêtes HTTP", ["method", "path", "status"])
LATENCE = Histogram("http_request_duration_seconds", "Durée des requêtes HTTP (secondes)", ["method", "path"],
                    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5))
PREDICTIONS = Counter("predictions_total", "Nombre de prédictions renvoyées", ["en_retard"])
# Distribution d'une entrée du modèle : si elle s'éloigne de l'entraînement (826 ± 611 miles), il y a dérive
DISTANCE = Histogram("vol_distance_miles", "Distance des vols reçus par /predict (miles)",
                     buckets=(250, 500, 750, 1000, 1500, 2000, 2500, 3000, 5000))


@app.middleware("http")
async def mesurer(request: Request, call_next):
    """Mesure chaque requête : durée, route et code de réponse, puis écrit un log JSON."""
    debut = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        duree = time.perf_counter() - debut
        route = request.scope.get("route")
        path = route.path if route else "inconnu"
        REQUETES.labels(request.method, path, str(status)).inc()
        LATENCE.labels(request.method, path).observe(duree)
        log_json("ERROR" if status >= 500 else "INFO", "requete", method=request.method, path=path,
                 status=status, duree_ms=round(duree * 1000, 1))


class Vol(BaseModel):
    airline: str = Field(..., examples=["AA"])
    origin_airport: str = Field(..., examples=["JFK"])
    destination_airport: str = Field(..., examples=["LAX"])
    day_of_week: int = Field(..., ge=1, le=7, examples=[5], description="1 = lundi ... 7 = dimanche")
    scheduled_departure: int = Field(..., ge=0, le=2359, examples=[1730], description="Heure HHMM")
    scheduled_arrival: int = Field(..., ge=0, le=2359, examples=[2045], description="Heure HHMM")
    scheduled_time: float = Field(..., gt=0, examples=[375], description="Durée prévue (minutes)")
    distance: float = Field(..., gt=0, examples=[2475], description="Distance (miles)")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Sonde Kubernetes : prêt à recevoir du trafic seulement si les modèles sont chargés."""
    if regression is None or classification is None:
        return JSONResponse({"status": "pas pret"}, status_code=503)
    return {"status": "pret"}


@app.get("/metrics")
def metrics():
    """Page lue par Prometheus."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/model")
def model_info():
    return metadata


@app.post("/predict")
def predict(vol: Vol):
    if chaos.appliquer():
        return JSONResponse({"detail": "erreur interne simulée (chaos)"}, status_code=500)
    X = build_features(pd.DataFrame([vol.model_dump()]))
    retard = float(regression.predict(X)[0])
    proba = float(classification.predict_proba(X)[0, 1])
    en_retard = proba >= 0.5
    PREDICTIONS.labels(str(en_retard).lower()).inc()
    DISTANCE.observe(vol.distance)
    # Entrées + sortie du modèle : Loki les garde, le rapport Evidently les compare à l'entraînement
    log_json("INFO", "prediction", **vol.model_dump(), probabilite=round(proba, 3), en_retard=en_retard)
    return {
        "retard_predit_min": round(min(max(retard, 0), 300), 1),
        "probabilite_retard_15min": round(proba, 3),
        "en_retard": en_retard,
    }
