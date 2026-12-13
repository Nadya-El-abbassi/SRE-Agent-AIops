import time

from fastapi.testclient import TestClient

from api import chaos
from api.main import app

client = TestClient(app)
VOL = {"airline": "AA", "origin_airport": "JFK", "destination_airport": "LAX", "day_of_week": 5,
       "scheduled_departure": 1730, "scheduled_arrival": 2045, "scheduled_time": 375, "distance": 2475}


def test_sans_variable_aucune_panne(monkeypatch):
    monkeypatch.delenv("CHAOS_MODE", raising=False)
    assert chaos.mode() == "aucun"
    assert client.post("/predict", json=VOL).status_code == 200


def test_mode_inconnu_ignore(monkeypatch):
    monkeypatch.setenv("CHAOS_MODE", "nimporte")
    assert chaos.mode() == "aucun"


def test_mode_erreurs_renvoie_500_et_compte(monkeypatch):
    monkeypatch.setenv("CHAOS_MODE", "erreurs")
    monkeypatch.setattr(chaos, "TAUX_ERREUR", 1.0)
    assert client.post("/predict", json=VOL).status_code == 500
    assert 'http_requests_total{method="POST",path="/predict",status="500"}' in client.get("/metrics").text


def test_mode_cpu_ralentit(monkeypatch):
    monkeypatch.setenv("CHAOS_MODE", "cpu")
    monkeypatch.setattr(chaos, "CPU_S", 0.05)
    debut = time.perf_counter()
    assert client.post("/predict", json=VOL).status_code == 200
    assert time.perf_counter() - debut >= 0.05


def test_mode_memoire_garde_la_memoire(monkeypatch):
    monkeypatch.setenv("CHAOS_MODE", "memoire")
    monkeypatch.setattr(chaos, "FUITE_MO", 0.01)
    avant = len(chaos._fuite)
    client.post("/predict", json=VOL)
    client.post("/predict", json=VOL)
    assert len(chaos._fuite) == avant + 2
