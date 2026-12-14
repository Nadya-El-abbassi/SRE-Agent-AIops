from typing import TypedDict, Optional, Literal


class Diagnosis(TypedDict):
    cause_probable: str
    confiance: float          # entre 0 et 1
    action_proposee: str      # ex. "rollout_restart", "scale", "rollback", "patch_resources"
    risque: Literal["faible", "moyen", "eleve"]


class AgentState(TypedDict, total=False):
    # Entrée
    alert: dict
    # Contexte collecté
    context: dict
    # Diagnostic
    diagnosis: Diagnosis
    # Décision
    autonomy_level: Literal["suggestion", "validation", "automatique"]
    decision: Literal["suggerer", "attendre_validation", "executer"]
    # Exécution et vérification
    action_result: str
    verified: bool
    # Rapport
    report: str
    validation: Literal["accordee", "refusee"]
    # Chronologie pour le rapport d'incident
    timeline: list[str]
    received_at: float
    diagnosed_at: float
    resolved_at: float
    human_wait_s: float
    metrics: dict
    report_path: str
    collect_mode: Literal["fake", "reel"]
    execution_mode: Literal["dry-run", "reel"]
    action_ok: bool