"""Injection de pannes horodatée pour skypulse-api (à lancer depuis la racine du dépôt).

  python chaos/injecter.py crash      tue le processus d'un Pod            -> PodRestarting
  python chaos/injecter.py erreurs    version qui renvoie 30 % d'erreurs   -> HighErrorRate
  python chaos/injecter.py cpu        version qui sature le CPU            -> HighLatencyP95
  python chaos/injecter.py memoire    version avec fuite mémoire           -> PodOOMKilled
  python chaos/injecter.py derive     trafic de vols très différents       -> DataDrift
  python chaos/injecter.py retablir   réparation manuelle : CHAOS_MODE=aucun
  python chaos/injecter.py trafic     (re)lance le trafic normal pendant 15 min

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
RACINE = Path(__file__).resolve().parent.parent
JOURNAL = RACINE / "experiments" / "incidents.csv"
JOB_TRAFIC = RACINE / "load-test" / "job-trafic.yaml"
ALERTE_ATTENDUE = {"crash": "PodRestarting", "erreurs": "HighErrorRate", "cpu": "HighLatencyP95",
                   "memoire": "PodOOMKilled", "derive": "DataDrift", "retablir": "", "trafic": ""}


def maintenant() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def kubectl(*args: str, tolerer: bool = False, entree: str | None = None) -> str:
    resultat = subprocess.run(["kubectl", "-n", NAMESPACE, *args], input=entree, capture_output=True,
                              text=True, encoding="utf-8", check=False)  # code de retour vérifié juste après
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


def lancer_trafic(scenario: str, profil: str, duree_s: int = 900) -> None:
    """Remplace le Job de trafic par un nouveau, avec le profil et la durée voulus."""
    # le script du Job vient d'un ConfigMap : on le remet à jour à partir de load-test/trafic.py
    configmap = kubectl("create", "configmap", "trafic-script", f"--from-file={RACINE / 'load-test' / 'trafic.py'}",
                        "--dry-run=client", "-o", "yaml")
    kubectl("apply", "-f", "-", entree=configmap)
    texte = JOB_TRAFIC.read_text(encoding="utf-8")
    texte = texte.replace('value: "300"', f'value: "{duree_s}"').replace("value: normal", f"value: {profil}")
    kubectl("delete", "job", "trafic", "--ignore-not-found")
    noter(scenario, "injection" if scenario == "derive" else "lancement", f"PROFIL={profil} DUREE_S={duree_s}")
    kubectl("apply", "-f", "-", entree=texte)


def main() -> None:
    parser = argparse.ArgumentParser(description="Injecte une panne et la note dans le journal.")
    parser.add_argument("scenario", choices=sorted(ALERTE_ATTENDUE))
    scenario = parser.parse_args().scenario
    if scenario == "crash":
        crash()
    elif scenario == "retablir":
        changer_mode("retablir", "aucun")
    elif scenario in ("derive", "trafic"):
        lancer_trafic(scenario, "derive" if scenario == "derive" else "normal")
    else:
        changer_mode(scenario, scenario)


if __name__ == "__main__":
    main()
