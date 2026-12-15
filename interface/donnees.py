"""Accès aux données : alertes Prometheus, journal des incidents, mesures, scripts du projet."""
import importlib.util
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parent.parent
PROMETHEUS = "http://localhost:9090"
GRAFANA = "http://localhost:3000"
ALERTES_PROJET = ["HighErrorRate", "HighLatencyP95", "PodRestarting", "PodOOMKilled", "DataDrift"]


def alertes() -> dict[str, dict] | None:
    """État de chaque alerte du projet (firing / pending / inactive) ; None si Prometheus est injoignable."""
    try:
        with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/alerts", timeout=3) as r:
            actives = json.load(r)["data"]["alerts"]
    except OSError:
        return None
    etat = {nom: {"etat": "inactive", "depuis": None} for nom in ALERTES_PROJET}
    for a in actives:
        nom = a["labels"].get("alertname")
        if nom in etat and etat[nom]["etat"] != "firing":
            etat[nom] = {"etat": a["state"], "depuis": a.get("activeAt")}
    return etat


def journal() -> pd.DataFrame:
    fichier = RACINE / "experiments" / "incidents.csv"
    return pd.read_csv(fichier) if fichier.exists() else pd.DataFrame()


def mesures() -> pd.DataFrame:
    """Mesures sans agent et avec agent réunies (les fichiers absents sont ignorés)."""
    tables = [pd.read_csv(f) for f in sorted((RACINE / "experiments").glob("mesures_*_agent.csv"))]
    return pd.concat(tables, ignore_index=True) if tables else pd.DataFrame()


def lancer(*commande: str, dossier: Path = RACINE, python: str = sys.executable) -> str:
    """Lance un script du projet et renvoie sa sortie (UTF-8 forcé : accents et emojis passent sous Windows)."""
    r = subprocess.run([python, *commande], cwd=dossier, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180, check=False, stdin=subprocess.DEVNULL,
                       env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    return (r.stdout + r.stderr).strip()


def injecter(scenario: str) -> str:
    return lancer("chaos/injecter.py", scenario)


def agent(niveau: str = "suggestion") -> str:
    """Agent de Nadya sur l'alerte active, en dry-run (aucune action réelle sur le cluster)."""
    dossier = RACINE / "agent"
    if not (dossier / "main.py").exists():
        return "Agent introuvable (agent/main.py)."
    # environnement propre à l'agent (ses versions ne gênent pas l'interface ni Evidently), sinon celui de l'interface
    for python in (dossier / ".venv" / "Scripts" / "python.exe", dossier / ".venv" / "bin" / "python"):
        if python.exists():
            return lancer("main.py", "prometheus", niveau, dossier=dossier, python=str(python))
    if importlib.util.find_spec("langgraph") is None:
        return ("Agent non installé sur ce poste. Dans PowerShell, à la racine du dépôt :\n"
                "  python -m venv agent\\.venv\n"
                "  agent\\.venv\\Scripts\\python -m pip install -r agent\\requirements.txt\n"
                "  Copy-Item agent\\.env.example agent\\.env   # puis GROQ_API_KEY=... (sans clé : plan B « aucune »)")
    return lancer("main.py", "prometheus", niveau, dossier=dossier)


# Graphiques en direct : mêmes requêtes que le tableau de bord Grafana, avec le seuil de l'alerte associée
SANS_SONDES = 'namespace="sre-demo", path!~"/health|/ready|/metrics"'
PANNEAUX = [
    {"titre": "Latence p95 de /predict (s)", "seuil": 0.5, "etiquette": None,
     "requete": ('histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket'
                 '{namespace="sre-demo", path="/predict"}[2m])))')},
    {"titre": "Taux d'erreurs 5xx", "seuil": 0.05, "etiquette": None,
     "requete": (f'(sum(rate(http_requests_total{{{SANS_SONDES}, status=~"5.."}}[2m])) or vector(0))'
                 f' / sum(rate(http_requests_total{{{SANS_SONDES}}}[2m]))')},
    {"titre": "Mémoire par Pod (Mi)", "seuil": 512, "etiquette": "pod",
     "requete": 'sum by (pod) (container_memory_working_set_bytes{namespace="sre-demo", container="api"}) / 1048576'},
    {"titre": "Distance moyenne des vols (miles)", "seuil": 1450, "etiquette": None,
     "requete": ('sum(rate(vol_distance_miles_sum{namespace="sre-demo"}[5m]))'
                 ' / sum(rate(vol_distance_miles_count{namespace="sre-demo"}[5m]))')},
]


def serie(requete: str, minutes: int = 30, etiquette: str | None = None) -> pd.DataFrame | None:
    """Historique d'une requête PromQL (une ligne par point) ; None si Prometheus est injoignable ou la requête invalide."""
    fin = pd.Timestamp.now(tz="UTC")
    parametres = urllib.parse.urlencode({"query": requete, "start": (fin - pd.Timedelta(minutes=minutes)).timestamp(),
                                         "end": fin.timestamp(), "step": 15})
    try:
        with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{parametres}", timeout=5) as r:
            resultats = json.load(r)["data"]["result"]
    except (OSError, KeyError, ValueError):
        return None
    lignes = [{"temps": pd.Timestamp(float(t), unit="s", tz="UTC"),
               "serie": res["metric"].get(etiquette, "valeur") if etiquette else
               (", ".join(f"{k}={v}" for k, v in res["metric"].items()) or "valeur"),
               "valeur": float(v)}
              for res in resultats for t, v in res["values"] if v not in ("NaN", "+Inf", "-Inf")]
    return pd.DataFrame(lignes, columns=["temps", "serie", "valeur"])


def panne_active() -> tuple[str, str] | None:
    """Panne en cours d'après le journal : (scénario, heure UTC), ou None si le service est rétabli.

    Une injection ouvre une panne ; « reparation » (retablir) la ferme ; pour la dérive, c'est la relance
    du trafic normal qui la ferme. Le crash ne reste pas actif : Kubernetes relance le Pod tout seul.
    """
    active = None
    for ligne in journal().itertuples():
        if ligne.evenement == "injection" and ligne.scenario != "crash":
            active = (ligne.scenario, str(ligne.horodatage_utc)[11:19])
        else:
            fin_derive = active and active[0] == "derive" and ligne.evenement == "lancement" and "normal" in str(ligne.details)
            if ligne.evenement == "reparation" or fin_derive:
                active = None
    return active


def trafic_actif() -> bool | None:
    """Le trafic de fond tourne-t-il ? (requêtes /predict dans la dernière minute) ; None si Prometheus est injoignable."""
    df = serie('sum(rate(http_requests_total{namespace="sre-demo", path="/predict"}[1m]))', minutes=2)
    if df is None:
        return None
    return bool(not df.empty and df["valeur"].iloc[-1] > 0)
