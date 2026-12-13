"""Mode panne (chaos engineering) pour les expériences du projet.

La panne est choisie par la variable d'environnement CHAOS_MODE :
  aucun    (défaut) service normal
  erreurs  une partie des prédictions renvoie une erreur 500   -> alerte HighErrorRate
  cpu      chaque prédiction fait un calcul inutile             -> alerte HighLatencyP95
  memoire  chaque prédiction garde de la mémoire sans la rendre -> alerte PodOOMKilled
"""
import os
import random
import time

MODES = {"aucun", "erreurs", "cpu", "memoire"}
TAUX_ERREUR = float(os.environ.get("CHAOS_TAUX_ERREUR", "0.3"))  # part des requêtes en erreur
CPU_S = float(os.environ.get("CHAOS_CPU_S", "0.2"))  # secondes de calcul par requête
FUITE_MO = float(os.environ.get("CHAOS_FUITE_MO", "1"))  # mégaoctets gardés par requête

_fuite: list[bytes] = []  # la mémoire « perdue » : jamais vidée


def mode() -> str:
    """Panne active ; une valeur inconnue est ignorée."""
    valeur = os.environ.get("CHAOS_MODE", "aucun").strip().lower()
    return valeur if valeur in MODES else "aucun"


def appliquer() -> bool:
    """Applique la panne active. Renvoie True si la requête doit échouer."""
    panne = mode()
    if panne == "erreurs":
        return random.random() < TAUX_ERREUR
    if panne == "cpu":
        fin = time.perf_counter() + CPU_S
        while time.perf_counter() < fin:
            pass
    elif panne == "memoire":
        _fuite.append(b"\x01" * int(FUITE_MO * 1024 * 1024))
    return False
