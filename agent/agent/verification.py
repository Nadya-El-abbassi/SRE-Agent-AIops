"""Vérification du retour à la normale après une action réelle."""
import os
import time

from .kube_client import lister_pods
from .prometheus_client import lire_metriques


SEUILS = {
    "HighErrorRate": ("error_rate_5xx", 0.05),
    "HighLatencyP95": ("latency_p95_ms", 500),
}


def _lecture(alerte: str, redemarrages_avant: int | None):
    """Renvoie (sain, détail, total des redémarrages)."""
    if alerte in SEUILS:
        cle, seuil = SEUILS[alerte]
        valeur = lire_metriques().get(cle)
        sain = valeur is not None and valeur < seuil
        return sain, f"{cle} = {valeur}", None

    pods = lister_pods()
    total = sum(pod["redemarrages"] for pod in pods)
    prets = sum(pod["pret"] for pod in pods)
    sain = bool(pods) and prets == len(pods) and redemarrages_avant is not None \
        and total <= redemarrages_avant
    return sain, f"{prets}/{len(pods)} pods prêts, {total} redémarrage(s)", total


def attendre_retour_normale(alerte: str, delai_max: int | None = None, pas: int = 15):
    """Attend deux lectures saines consécutives, au plus pendant dix minutes."""
    delai_max = delai_max or int(os.getenv("SRE_VERIF_TIMEOUT", "600"))
    debut = time.monotonic()
    premier_ok = None
    redemarrages = None
    detail = "aucune lecture"

    while time.monotonic() - debut < delai_max:
        time.sleep(pas)
        try:
            sain, detail, redemarrages = _lecture(alerte, redemarrages)
        except Exception as erreur:
            sain = False
            detail = f"lecture impossible ({type(erreur).__name__})"

        if not sain:
            premier_ok = None
        elif premier_ok is None:
            premier_ok = time.time()
        else:
            return True, detail, premier_ok

    return False, detail, None
