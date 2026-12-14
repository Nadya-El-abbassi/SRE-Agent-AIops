"""Lecture seule du cluster Kubernetes : pods, describe, événements, logs."""
import json
import os
import re
import subprocess

from dotenv import load_dotenv

load_dotenv()

NAMESPACE = os.getenv("SRE_NAMESPACE", "sre-demo")
DEPLOYMENT = os.getenv("SRE_DEPLOYMENT", "skypulse-api")
CONTENEUR = os.getenv("SRE_CONTAINER", "api")
SELECTEUR = os.getenv("SRE_SELECTOR", "app=skypulse-api")

_NOM_VALIDE = re.compile(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
# Lignes de sondes et de métriques : du bruit pour un diagnostic
_BRUIT = ('"path": "/health"', '"path": "/ready"', '"path": "/metrics"')


def _utile(ligne: str) -> bool:
    return not any(b in ligne for b in _BRUIT)


def _masquer_chaos(texte: str) -> str:
    """Retire les indices qui trahissent la panne injectée (évaluation équitable).
    1) on anonymise les causes de changement : la révision reste visible ;
    2) on supprime les variables d'environnement CHAOS_* du describe."""
    texte = re.sub(r"CHAOS_MODE=\w+", "changement de configuration", texte)
    return "\n".join(l for l in texte.splitlines() if "CHAOS_" not in l)


def _kubectl(*args, timeout=20):
    """Lance kubectl (sans shell). Renvoie (succès, sortie)."""
    try:
        r = subprocess.run(["kubectl", *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        return False, "kubectl introuvable"
    except subprocess.TimeoutExpired:
        return False, "kubectl : délai dépassé"
    if r.returncode != 0:
        return False, r.stderr.strip()[:300]
    return True, r.stdout.strip()


def lister_pods() -> list:
    ok, sortie = _kubectl("get", "pods", "-n", NAMESPACE, "-l", SELECTEUR, "-o", "json")
    if not ok:
        return []
    try:
        items = json.loads(sortie)["items"]
    except (json.JSONDecodeError, KeyError):
        return []
    pods = []
    for p in items:
        c = (p["status"].get("containerStatuses") or [{}])[0]
        dernier = c.get("lastState", {}).get("terminated", {})
        pods.append({
            "nom": p["metadata"]["name"],
            "phase": p["status"].get("phase"),
            "pret": c.get("ready", False),
            "redemarrages": c.get("restartCount", 0),
            "attente": c.get("state", {}).get("waiting", {}).get("reason"),
            "dernier_arret": dernier.get("reason"),
            "code_sortie": dernier.get("exitCode"),
        })
    return pods


def choisir_pod_suspect(pods: list):
    """Le pod non prêt, sinon celui qui a le plus redémarré."""
    if not pods:
        return None
    return max(pods, key=lambda p: (not p["pret"], p["redemarrages"]))


def decrire_pod(pod: str) -> str:
    """kubectl describe, réduit à ce qui sert au diagnostic : conteneur et événements."""
    if not _NOM_VALIDE.match(pod):
        return "nom de pod invalide"
    ok, sortie = _kubectl("describe", "pod", pod, "-n", NAMESPACE)
    if not ok:
        return f"[describe indisponible] {sortie}"
    conteneurs, evenements, section = [], [], None
    for ligne in sortie.splitlines():
        if ligne.startswith("Containers:"):
            section = "c"
        elif ligne.startswith("Conditions:"):
            section = None
        elif ligne.startswith("Events:"):
            section = "e"
        if section == "c":
            conteneurs.append(ligne)
        elif section == "e":
            evenements.append(ligne)
    return _masquer_chaos(
        "\n".join(conteneurs)[:2500] + "\n" + "\n".join(evenements)[-2000:]).strip()


def lire_evenements(nb: int = 15) -> list:
    ok, sortie = _kubectl("get", "events", "-n", NAMESPACE, "--sort-by=.lastTimestamp")
    if not ok:
        return [f"[événements indisponibles] {sortie}"]
    return sortie.splitlines()[-nb:]


def lire_logs(pod: str, precedents: bool = False, nb: int = 200) -> list:
    if not _NOM_VALIDE.match(pod):
        return []
    args = ["logs", pod, "-n", NAMESPACE, "-c", CONTENEUR, f"--tail={nb}"]
    if precedents:
        args.append("--previous")
    ok, sortie = _kubectl(*args)
    if not ok:
        return [f"[logs indisponibles] {sortie}"]
    return [ligne[:300] for ligne in sortie.splitlines()]


def historique_deploiement() -> str:
    ok, sortie = _kubectl("rollout", "history", f"deployment/{DEPLOYMENT}", "-n", NAMESPACE)
    return _masquer_chaos(sortie) if ok else f"[historique indisponible] {sortie}"


def collecter_contexte_cluster() -> dict:
    """Contexte d'incident côté Kubernetes, tailles limitées pour le LLM."""
    pods = lister_pods()
    suspect = choisir_pod_suspect(pods)
    ctx = {
        "pods": pods,
        "pod_examine": suspect["nom"] if suspect else None,
        "events": lire_evenements(),
        "rollout_history": historique_deploiement(),
    }
    if suspect:
        nom = suspect["nom"]
        logs = lire_logs(nom)
        ctx["describe"] = decrire_pod(nom)
        utiles = [l for l in logs if _utile(l)]
        ctx["logs"] = utiles[-20:]
        ctx["logs_erreurs"] = [l for l in utiles if '"ERROR"' in l][-10:]
        if suspect["redemarrages"] > 0:
            ctx["logs_avant_redemarrage"] = lire_logs(nom, precedents=True, nb=20)
    return ctx