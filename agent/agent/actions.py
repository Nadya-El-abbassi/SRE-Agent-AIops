"""Catalogue d'actions : la seule liste d'actions que l'agent a le droit d'exécuter."""
import os

ACTIONS = {
    "scale": {
        "description": "Augmenter le nombre de réplicas",
        "risque": "faible",
        "reversible": True,
        "commande": "kubectl scale deployment/{dep} --replicas=3 -n {ns}",
    },
    "rollout_restart": {
        "description": "Redémarrer le déploiement",
        "risque": "faible",
        "reversible": True,
        "commande": "kubectl rollout restart deployment/{dep} -n {ns}",
        "commande_dry_run": (
            "kubectl patch deployment/{dep} -n {ns} --dry-run=server "
            "-p '{{\"spec\":{{\"template\":{{\"metadata\":{{\"annotations\":"
            "{{\"restartedAt\":\"dry-run\"}}}}}}}}}}'"
        ),
    },
    "rollback": {
        "description": "Revenir à la version précédente",
        "risque": "moyen",
        "reversible": True,
        "commande": "kubectl rollout undo deployment/{dep} -n {ns}",
    },
    "patch_resources": {
        "description": "Augmenter la limite mémoire",
        "risque": "moyen",
        "reversible": True,
        "commande": "kubectl set resources deployment/{dep} --limits=memory=1Gi -n {ns}",
    },
}

SEUIL_CONFIANCE_AUTO = 0.80


def risque_de(action: str) -> str:
    """Risque défini par le catalogue. Action inconnue = risque élevé."""
    if action in ACTIONS:
        return ACTIONS[action]["risque"]
    return "eleve"


def construire_commande(action: str, alert: dict, dry_run: bool = True) -> str:
    """Construit la commande kubectl. Refuse toute action hors catalogue."""
    if action not in ACTIONS:
        raise ValueError(f"Action non autorisée : {action}")
    entree = ACTIONS[action]
    modele = entree["commande_dry_run"] if dry_run and "commande_dry_run" in entree \
        else entree["commande"]
    cmd = modele.format(
        dep=os.getenv("SRE_DEPLOYMENT", "skypulse-api"),
        ns=os.getenv("SRE_NAMESPACE", "sre-demo"),
    )
    if dry_run and "commande_dry_run" not in entree:
        cmd += " --dry-run=server"
    return cmd
