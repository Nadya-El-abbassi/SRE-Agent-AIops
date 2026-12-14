"""Injection de pannes horodatée pour skypulse-api (à lancer depuis la racine du dépôt).

  python chaos/injecter.py crash      tue le processus d'un Pod            -> PodRestarting
  python chaos/injecter.py erreurs    version qui renvoie 30 % d'erreurs   -> HighErrorRate
  python chaos/injecter.py cpu        version qui sature le CPU            -> HighLatencyP95
  python chaos/injecter.py memoire    version avec fuite mémoire           -> PodOOMKilled
  python chaos/injecter.py retablir   réparation manuelle : CHAOS_MODE=aucun

Chaque action est ajoutée au journal experiments/incidents.csv avec son heure UTC :
c'est l'heure de départ qui sert à calculer le MTTD et le MTTR.
"""
import argparse
import csv
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

NAMESPACE = "sre-demo"
DEPLOIEMENT = "deployment/skypulse-api"
CONTENEUR = "api"
JOURNAL = Path(__file__).resolve().parent.parent / "experiments" / "incidents.csv"
ALERTE_ATTENDUE = {"crash": "PodRestarting", "erreurs": "HighErrorRate", "cpu": "HighLatencyP95",
                   "memoire": "PodOOMKilled", "retablir": ""}


def maintenant() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def kubectl(*args: str, tolerer: bool = False) -> str:
    resultat = subprocess.run(["kubectl", "-n", NAMESPACE, *args], capture_output=True, text=True)
    if resultat.returncode != 0 and not tolerer:
        sys.exit(f"kubectl {' '.join(args)} a échoué :\n{resultat.stderr.strip()}")
    return resultat.stdout.strip()


def noter(scenario: str, evenement: str, details: str = "") -> None:
    """Ajoute une ligne au journal (et crée le fichier avec son en-tête s'il n'existe pas)."""
    JOURNAL.parent.mkdir(exist_ok=True)
    nouveau = not JOURNAL.exists()
    with JOURNAL.open("a", newline="", encoding="utf-8") as f:
        ecrivain = csv.writer(f)
        if nouveau:
            ecrivain.writerow(["horodatage_utc", "scenario", "evenement", "alerte_attendue", "details"])
        ecrivain.writerow([maintenant(), scenario, evenement, ALERTE_ATTENDUE[scenario], details])
    print(f"{maintenant()}  {scenario:<9} {evenement:<13} {details}")


def crash() -> None:
    pod = kubectl("get", "pods", "-l", "app=skypulse-api", "-o", "jsonpath={.items[0].metadata.name}")
    noter("crash", "injection", f"pod={pod}")
    # SIGTERM au processus principal (PID 1) : le conteneur s'arrête, Kubernetes le redémarre
    kubectl("exec", pod, "--", "python", "-c", "import os, signal; os.kill(1, signal.SIGTERM)", tolerer=True)


def changer_mode(scenario: str, mode: str) -> None:
    """Déploie une nouvelle version avec CHAOS_MODE=mode (une révision de plus dans l'historique)."""
    patch = {
        "metadata": {"annotations": {"kubernetes.io/change-cause": f"CHAOS_MODE={mode}"}},
        "spec": {"template": {"spec": {"containers": [
            {"name": CONTENEUR, "env": [{"name": "CHAOS_MODE", "value": mode}]}]}}},
    }
    noter(scenario, "injection" if scenario != "retablir" else "reparation", f"CHAOS_MODE={mode}")
    kubectl("patch", DEPLOIEMENT, "--type", "strategic", "-p", json.dumps(patch))
    kubectl("rollout", "status", DEPLOIEMENT, "--timeout=180s")
    noter(scenario, "deploye", f"CHAOS_MODE={mode}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Injecte une panne et la note dans le journal.")
    parser.add_argument("scenario", choices=sorted(ALERTE_ATTENDUE))
    scenario = parser.parse_args().scenario
    if scenario == "crash":
        crash()
    elif scenario == "retablir":
        changer_mode("retablir", "aucun")
    else:
        changer_mode(scenario, scenario)


if __name__ == "__main__":
    main()
