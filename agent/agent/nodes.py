from datetime import datetime, timezone
from .state import AgentState


def _log(state: AgentState, message: str) -> list[str]:
    """Ajoute une ligne horodatée à la chronologie."""
    now = datetime.now(timezone.utc).strftime("%H:%M:%S")
    return state.get("timeline", []) + [f"[{now}] {message}"]


def recevoir_alerte(state: AgentState) -> dict:
    nom = state["alert"]["name"]
    return {"timeline": _log(state, f"Alerte reçue : {nom}")}


def collecter_contexte(state: AgentState) -> dict:
    # STUB : plus tard, appels réels à Prometheus, Loki, kubectl.
    # Pour l'instant on réutilise le contexte du fichier JSON.
    context = state.get("context", {})
    return {
        "context": context,
        "timeline": _log(state, "Contexte collecté (stub)"),
    }


def diagnostiquer(state: AgentState) -> dict:
    # STUB : plus tard, appel au LLM avec sortie structurée.
    diagnosis = {
        "cause_probable": "Limite mémoire trop basse (OOMKilled)",
        "confiance": 0.87,
        "action_proposee": "patch_resources",
        "risque": "faible",
    }
    return {
        "diagnosis": diagnosis,
        "timeline": _log(state, f"Diagnostic : {diagnosis['cause_probable']} "
                                f"(confiance {diagnosis['confiance']:.0%})"),
    }


def decider(state: AgentState) -> dict:
    # STUB simple : on applique le niveau d'autonomie choisi.
    niveau = state.get("autonomy_level", "validation")
    diag = state["diagnosis"]

    if niveau == "suggestion":
        decision = "suggerer"
    elif niveau == "automatique" and diag["risque"] == "faible":
        decision = "executer"
    else:
        decision = "attendre_validation"

    return {
        "decision": decision,
        "timeline": _log(state, f"Décision : {decision} (niveau {niveau})"),
    }


def attendre_validation(state: AgentState) -> dict:
    # STUB : on simule une validation humaine accordée.
    return {"timeline": _log(state, "Validation humaine reçue (simulée)")}


def executer(state: AgentState) -> dict:
    # STUB : plus tard, vraie action kubectl en dry-run d'abord.
    action = state["diagnosis"]["action_proposee"]
    return {
        "action_result": f"[dry-run] {action} simulé",
        "timeline": _log(state, f"Action exécutée : {action} (dry-run)"),
    }


def verifier(state: AgentState) -> dict:
    # STUB : plus tard, on re-interroge Prometheus.
    return {
        "verified": True,
        "timeline": _log(state, "Retour à la normale vérifié (stub)"),
    }


def rapport(state: AgentState) -> dict:
    diag = state["diagnosis"]
    if "action_result" in state:
        action = state["action_result"]
    else:
        action = f"Suggestion seule : {diag['action_proposee']} (non exécutée)"

    lignes = [
        f"# Rapport d'incident : {state['alert']['name']}",
        f"- Cause probable : {diag['cause_probable']}",
        f"- Confiance : {diag['confiance']:.0%}",
        f"- Action : {action}",
        "",
        "## Chronologie",
        *state.get("timeline", []),
    ]
    return {"report": "\n".join(lignes)}