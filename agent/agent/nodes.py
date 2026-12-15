from datetime import datetime, timezone
from .state import AgentState
from .llm import diagnostiquer_avec_llm
from .actions import risque_de, construire_commande, SEUIL_CONFIANCE_AUTO
from .audit import ecrire_audit
import os
import time
from .metrics import calculer_metriques, formater
from .reporting import sauver_rapport
from .kube_client import collecter_contexte_cluster
from .prometheus_client import lire_metriques
from .executor import lancer, mode_effectif
from .verification import attendre_retour_normale
from .incidents import noter_reparation_agent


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
    mode_exec = mode_effectif(state)
    commande = construire_commande(action, state["alert"], dry_run=(mode_exec != "reel"))

    print("\n=== VALIDATION HUMAINE REQUISE ===")
    print(f"Cause     : {diag['cause_probable']}")
    print(f"Confiance : {diag['confiance']:.0%}")
    print(f"Action    : {action} (risque {diag['risque']})")
    print(f"Commande  : {commande}")
    print(f"Mode      : {mode_exec}")

    decision_ihm = os.getenv("SRE_VALIDATION")
    if decision_ihm:
        # L'interface transmet l'approbation déjà donnée pour une action et une alerte précises.
        approuvee = os.getenv("SRE_ACTION_APPROUVEE", "")
        alerte_approuvee = os.getenv("SRE_ALERTE_APPROUVEE", "")
        firing_approuve = os.getenv("SRE_FIRED_AT_APPROUVE", "")
        meme_alerte = (alerte_approuvee == state["alert"].get("name", "")
                       and firing_approuve == str(state["alert"].get("fired_at") or ""))
        accordee = decision_ihm == "accordee" and approuvee == action and meme_alerte
        attente = float(os.getenv("SRE_ATTENTE_HUMAINE_S", "0") or 0)
        origine = "interface"
        if decision_ihm == "accordee" and not accordee:
            origine = "interface, alerte ou action différente de celle approuvée"
    else:
        debut = time.time()
        try:
            reponse = input("Approuver cette action ? [o/N] : ").strip().lower()
        except EOFError:
            reponse = ""          # pas de terminal interactif : on refuse par prudence
        attente = time.time() - debut
        accordee = reponse in ("o", "oui", "y", "yes")
        origine = "terminal"
    return {
        "validation": "accordee" if accordee else "refusee",
        "human_wait_s": attente,
        "timeline": _log(
            state,
            f"Validation humaine : {'ACCORDÉE' if accordee else 'REFUSÉE'} "
            f"({origine}, après {attente:.1f} s)",
        ),
    }
def executer(state: AgentState) -> dict:
    action = state["diagnosis"]["action_proposee"]
    mode = mode_effectif(state)

    if mode == "simule":
        commande = construire_commande(action, state["alert"], dry_run=True)
        return {
            "action_result": f"[simulé] {commande}",
            "action_ok": True,
            "timeline": _log(state, f"Action simulée (contexte fichier) : {commande}"),
        }

    ok, commande, sortie = lancer(action, dry_run=(mode == "dry-run"))
    if ok and mode == "reel":
        noter_reparation_agent(
            state["alert"].get("scenario"), state["alert"]["name"], commande
        )
    etiquette = "dry-run serveur" if mode == "dry-run" else "RÉEL"
    verdict = "OK" if ok else "ÉCHEC"
    return {
        "action_result": f"[{etiquette}] {commande} → {verdict} : {sortie}",
        "action_ok": ok,
        "timeline": _log(state, f"Action {etiquette} : {commande} → {verdict}"),
    }

def verifier(state: AgentState) -> dict:
    if not state.get("action_ok", True):
        return {
            "verified": False,
            "timeline": _log(state, "Action en échec : retour à la normale non vérifié"),
        }
    mode = mode_effectif(state)
    if mode == "simule":
        return {
            "verified": True,
            "timeline": _log(state, "Retour à la normale supposé (contexte fichier)"),
            "resolved_at": time.time(),
        }
    if mode == "dry-run":
        return {
            "verified": False,
            "timeline": _log(state, "Dry-run : le cluster n'a pas changé, rien à vérifier"),
        }

    nom = state["alert"]["name"]
    retabli, detail, heure = attendre_retour_normale(nom)
    if retabli:
        return {
            "verified": True,
            "resolved_at": heure,
            "timeline": _log(state, f"Retour à la normale constaté ({detail})"),
        }
    return {
        "verified": False,
        "timeline": _log(state, f"Pas de retour à la normale dans le délai ({detail})"),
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
        f"- Pod : {alert.get('labels', {}).get('pod') or state.get('context', {}).get('pod_examine') or 'inconnu'}",
        f"- Mode d'exécution : {mode_effectif(state)}",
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
        *([f"- Suite conseillée : python drift/rapport_derive.py --debut "
           f"{(alert.get('fault_started_at') or '')[:19]} --minutes 10, "
           "puis prévenir l'équipe ML"] if alert["name"] == "DataDrift" else []),
        "",
        "## Métriques",
        f"- MTTD (panne → première détection Prometheus) : {formater(m['mttd_s'])}",
        f"- Prise en charge (alerte → agent) : {formater(m['prise_en_charge_s'])}",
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
    ecrire_audit({**state, "metriques": m, "mode_execution": mode_effectif(state)})
    return {"report": texte, "metrics": m, "report_path": str(chemin)}
