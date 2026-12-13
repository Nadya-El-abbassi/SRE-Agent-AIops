"""API de prédiction des retards de vols.

Lancer depuis le dossier service :  uvicorn api.main:app --port 8000
Documentation interactive :        http://127.0.0.1:8000/docs
"""
import json
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, Field

from api.features import build_features

MODELS = Path(__file__).resolve().parent.parent / "models"
regression = joblib.load(MODELS / "regression.joblib")
classification = joblib.load(MODELS / "classification.joblib")
metadata = json.loads((MODELS / "metadata.json").read_text(encoding="utf-8"))

app = FastAPI(title="Prédiction des retards de vols")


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


@app.get("/model")
def model_info():
    return metadata


@app.post("/predict")
def predict(vol: Vol):
    X = build_features(pd.DataFrame([vol.model_dump()]))
    retard = float(regression.predict(X)[0])
    proba = float(classification.predict_proba(X)[0, 1])
    return {
        "retard_predit_min": round(min(max(retard, 0), 300), 1),
        "probabilite_retard_15min": round(proba, 3),
        "en_retard": proba >= 0.5,
    }