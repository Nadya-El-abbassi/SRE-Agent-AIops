"""Accès aux données : alertes Prometheus, journal des incidents, mesures, scripts du projet."""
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


def python_projet() -> str:
    """Préfère un Python du dépôt aux environnements d'autres projets qui lanceraient Streamlit."""
    candidats = (
        RACINE / ".venv" / "Scripts" / "python.exe",
        RACINE / "agent" / ".venv" / "Scripts" / "python.exe",
        RACINE / ".venv" / "bin" / "python",
        RACINE / "agent" / ".venv" / "bin" / "python",
    )
    return str(next((p for p in candidats if p.exists()), Path(sys.executable)))


def lancer(*commande: str, dossier: Path = RACINE, env: dict | None = None) -> str:
    """Lance un script du projet avec le Python de l'environnement et renvoie sa sortie."""
    environnement = (env or os.environ).copy()
    environnement["PYTHONIOENCODING"] = "utf-8"
    environnement["PYTHONUTF8"] = "1"
    try:
        r = subprocess.run([python_projet(), *commande], cwd=dossier, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                           timeout=240, check=False, stdin=subprocess.DEVNULL, env=environnement)
    except subprocess.TimeoutExpired as erreur:
        sortie = erreur.stdout or ""
        if isinstance(sortie, bytes):
            sortie = sortie.decode("utf-8", errors="replace")
        detail = str(sortie).strip() or "Le script n'a produit aucune sortie avant le délai."
        return f"ÉCHEC : délai maximal de 240 s dépassé.\n{detail}"
    sortie = (r.stdout or "").strip()
    if r.returncode != 0:
        detail = sortie or "aucun détail fourni par le script"
        return f"ÉCHEC (code {r.returncode}) :\n{detail}"
    return sortie


def injecter(scenario: str) -> str:
    # L'injection est une action opérateur ; elle ne doit pas hériter de l'identité RBAC
    # restreinte réservée au sous-processus de réparation autonome de l'agent.
    environnement = os.environ.copy()
    if Path(environnement.get("KUBECONFIG", "")).name.lower() == "agent.kubeconfig":
        environnement.pop("KUBECONFIG", None)
    if scenario == "crash":
        controle = subprocess.run(
            ["kubectl", "auth", "can-i", "create", "pods/exec", "-n", "sre-demo"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
            env=environnement,
        )
        if controle.returncode != 0 or controle.stdout.strip().lower() != "yes":
            detail = controle.stdout.strip() or "permission requise : create pods/exec dans sre-demo"
            return f"ÉCHEC : le kubeconfig opérateur ne peut pas injecter Crash.\n{detail}"
    return lancer("chaos/injecter.py", scenario, env=environnement)


def agent(niveau: str = "suggestion") -> str:
    """Agent de Nadya sur l'alerte active, en dry-run (aucune action réelle sur le cluster)."""
    if not (RACINE / "agent" / "main.py").exists():
        return "Agent introuvable (agent/main.py)."
    return lancer("main.py", "prometheus", niveau, dossier=RACINE / "agent")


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
