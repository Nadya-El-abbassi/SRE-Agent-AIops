from datetime import datetime, timezone
from .state import AgentState
from .llm import diagnostiquer_avec_llm
from .actions import risque_de, construire_commande, SEUIL_CONFIANCE_AUTO
from .audit import ecrire_audit
import time
from .metrics import calculer_metriques, formater
from .reporting import sauver_rapport
from .kube_client import collecter_contexte_cluster
from .prometheus_client import lire_metriques


def _log(state: AgentState, message: str) -> list[str]:
    """Ajoute une ligne horodatée à la chronologie."""
    now = datetime.now(timezone.utc).strftime("%H:%M:%S")
    return state.get("timeline", []) + [f"[{now}] {message}"]


def recevoir_alerte(state: AgentState) -> dict:
    nom = state["alert"]["name"]
    return {"timeline": _log(state, f"Alerte reçue : {nom}")}


def collecter_contexte(state: AgentState) -> dict:
    if state.get("collect_mode") != "reel":
        return {
            "context": state.get("context", {}),
            "timeline": _log(state, "Contexte collecté (fichier simulé)"),
        }

    contexte, erreurs = {}, []
    try:
        contexte["metrics"] = lire_metriques()
    except Exception as e:
        erreurs.append(f"métriques : {type(e).__name__}")
    try:
        contexte.update(collecter_contexte_cluster())
    except Exception as e:
        erreurs.append(f"kubectl : {type(e).__name__}")
    if erreurs:
        contexte["erreurs_collecte"] = erreurs

    message = "Contexte collecté (Prometheus et kubectl)"
    if erreurs:
        message += " : PARTIEL, " + ", ".join(erreurs)
    return {"context": contexte, "timeline": _log(state, message)}


def diagnostiquer(state: AgentState) -> dict:
    diagnosis = diagnostiquer_avec_llm(state["alert"], state.get("context", {}))
    return {
        "diagnosis": diagnosis,
        "timeline": _log(
            state,
            f"Diagnostic LLM : {diagnosis['cause_probable']} "
            f"(confiance {diagnosis['confiance']:.0%}, action {diagnosis['action_proposee']})",
        ),
        "diagnosed_at": time.time(),
    }

def decider(state: AgentState) -> dict:
    niveau = state.get("autonomy_level", "validation")
    diag = state["diagnosis"]
    action = diag["action_proposee"]

    # Le risque vient du catalogue, pas du LLM
    risque = risque_de(action)
    diag = {**diag, "risque": risque}

    if action == "aucune" or niveau == "suggestion":
        decision = "suggerer"
        raison = "pas d'action ou suggestion seule"
    elif (niveau == "automatique" and risque == "faible"
          and diag["confiance"] >= SEUIL_CONFIANCE_AUTO):
        decision = "executer"
        raison = f"risque {risque}, confiance suffisante"
    else:
        decision = "attendre_validation"
        raison = f"risque {risque}, confiance {diag['confiance']:.0%}"

    return {
        "diagnosis": diag,
        "decision": decision,
        "timeline": _log(state, f"Décision : {decision} (niveau {niveau}, {raison})"),
    }

def attendre_validation(state: AgentState) -> dict:
    diag = state["diagnosis"]
    action = diag["action_proposee"]
    commande = construire_commande(action, state["alert"], dry_run=True)

    print("\n=== VALIDATION HUMAINE REQUISE ===")
    print(f"Cause     : {diag['cause_probable']}")
    print(f"Confiance : {diag['confiance']:.0%}")
    print(f"Action    : {action} (risque {diag['risque']})")
    print(f"Commande  : {commande}")

    debut = time.time()
    try:
        reponse = input("Approuver cette action ? [o/N] : ").strip().lower()
    except EOFError:
        reponse = ""          # pas de terminal interactif : on refuse par prudence
    attente = time.time() - debut

    accordee = reponse in ("o", "oui", "y", "yes")
    return {
        "validation": "accordee" if accordee else "refusee",
        "human_wait_s": attente,
        "timeline": _log(
            state,
            f"Validation humaine : {'ACCORDÉE' if accordee else 'REFUSÉE'} "
            f"(après {attente:.1f} s)",
        ),
    }
def executer(state: AgentState) -> dict:
    action = state["diagnosis"]["action_proposee"]
    commande = construire_commande(action, state["alert"], dry_run=True)
    return {
        "action_result": f"[dry-run] {commande}",
        "timeline": _log(state, f"Action préparée (dry-run) : {commande}"),
    }

def verifier(state: AgentState) -> dict:
    # STUB : plus tard, on re-interroge Prometheus.
    return {
        "verified": True,
        "timeline": _log(state, "Retour à la normale vérifié (stub)"),
        "resolved_at": time.time(),
    }


def rapport(state: AgentState) -> dict:
    diag = state["diagnosis"]
    alert = state["alert"]

    if state.get("validation") == "refusee":
        action = f"Refusée par l'opérateur : {diag['action_proposee']} non exécutée"
    elif "action_result" in state:
        action = state["action_result"]
    else:
        action = f"Suggestion seule : {diag['action_proposee']} (non exécutée)"

    m = calculer_metriques(state)

    lignes = [
        f"# Rapport d'incident : {alert['name']}",
        "",
        "## Résumé",
        f"- Gravité : {alert.get('severity', 'inconnue')}",
        f"- Pod : {alert.get('labels', {}).get('pod', 'inconnu')}",
        f"- Niveau d'autonomie : {state.get('autonomy_level')}",
        f"- Décision : {state.get('decision')}",
        "",
        "## Cause racine",
        f"- Cause probable : {diag['cause_probable']}",
        f"- Confiance : {diag['confiance']:.0%}",
        f"- Risque de l'action (catalogue) : {diag['risque']}",
        "",
        "## Action",
        f"- {action}",
        "",
        "## Métriques",
        f"- MTTD (panne → alerte) : {formater(m['mttd_s'])}",
        f"- Temps de diagnostic de l'agent : {formater(m['temps_diagnostic_s'])}",
        f"- Attente humaine : {formater(m['attente_humaine_s'])}",
        f"- Temps de traitement total : {formater(m['temps_traitement_s'])}",
        f"- MTTR (panne → résolution) : {formater(m['mttr_s'])}",
        f"- Résolu : {'oui' if m['resolu'] else 'non'}",
        "",
        "## Chronologie",
        *[f"- {ligne}" for ligne in state.get("timeline", [])],
    ]
    texte = "\n".join(lignes)

    chemin = sauver_rapport(texte, alert)
    ecrire_audit({**state, "metriques": m})
    return {"report": texte, "metrics": m, "report_path": str(chemin)}