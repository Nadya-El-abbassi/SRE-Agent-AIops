"""Préparation des variables : utilisée par le notebook ET par l'API (mêmes formules partout)."""
import pandas as pd

CATEGORICAL = ["airline", "origin_airport", "destination_airport"]
NUMERIC = ["day_of_week", "dep_hour", "arr_hour", "is_weekend", "scheduled_time", "distance"]
FEATURES = CATEGORICAL + NUMERIC


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Transforme des vols « bruts » (horaires au format HHMM) en variables pour les modèles."""
    out = pd.DataFrame(index=df.index)
    out["airline"] = df["airline"].astype(str)
    out["origin_airport"] = df["origin_airport"].astype(str)
    out["destination_airport"] = df["destination_airport"].astype(str)
    out["day_of_week"] = df["day_of_week"].astype(int)
    out["dep_hour"] = (df["scheduled_departure"] // 100).clip(0, 23).astype(int)
    out["arr_hour"] = ((df["scheduled_arrival"] // 100) % 24).astype(int)
    out["is_weekend"] = df["day_of_week"].isin([6, 7]).astype(int)
    out["scheduled_time"] = df["scheduled_time"].astype(float)
    out["distance"] = df["distance"].astype(float)
    return out[FEATURES]
