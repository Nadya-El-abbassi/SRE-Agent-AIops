from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)
VOL = {"airline": "AA", "origin_airport": "JFK", "destination_airport": "LAX", "day_of_week": 5,
       "scheduled_departure": 1730, "scheduled_arrival": 2045, "scheduled_time": 375, "distance": 2475}


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_predict():
    r = client.post("/predict", json=VOL)
    assert r.status_code == 200
    body = r.json()
    assert 0 <= body["retard_predit_min"] <= 300
    assert 0 <= body["probabilite_retard_15min"] <= 1


def test_heure_invalide_refusee():
    r = client.post("/predict", json={**VOL, "scheduled_departure": 2500})
    assert r.status_code == 422