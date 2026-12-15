from datetime import datetime


def _parse(ts):
    """Convertit une date ISO 8601 en secondes (epoch). None si absente."""
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def calculer_metriques(state: dict) -> dict:
    alert = state["alert"]
    fired = _parse(alert.get("fired_at"))
    fault = _parse(alert.get("fault_started_at"))

    mttd = None
    if fired is not None and fault is not None and fired >= fault:
        mttd = fired - fault

    recu = state.get("received_at")
    diagnostique = state.get("diagnosed_at")
    resolu_a = state.get("resolved_at")

    temps_diagnostic = diagnostique - recu if (recu and diagnostique) else None
    traitement = resolu_a - recu if (recu and resolu_a) else None
    if state.get("collect_mode") == "reel":
        # Mesure directe : panne -> rétablissement, délai de prise en charge inclus.
        mttr = resolu_a - fault if resolu_a and fault is not None and resolu_a >= fault else None
        prise_en_charge = recu - fired if recu and fired is not None else None
    else:
        # En simulation, l'agent est supposé recevoir l'alerte dès son déclenchement.
        mttr = mttd + traitement if mttd is not None and traitement is not None else None
        prise_en_charge = None

    return {
        "mttd_s": mttd,
        "prise_en_charge_s": prise_en_charge,
        "temps_diagnostic_s": temps_diagnostic,
        "attente_humaine_s": state.get("human_wait_s", 0.0),
        "temps_traitement_s": traitement,
        "mttr_s": mttr,
        "resolu": resolu_a is not None,
    }


def formater(secondes) -> str:
    return "n/a" if secondes is None else f"{secondes:.1f} s"
