"""Exécution des actions du catalogue, par kubectl, sans shell."""
import shlex
import subprocess

from .actions import construire_commande


def mode_effectif(state: dict) -> str:
    """'simule' (contexte fichier), 'dry-run' (défaut) ou 'reel'.
    L'exécution réelle exige le drapeau --reel ET un contexte réel."""
    if state.get("collect_mode") != "reel":
        return "simule"
    return "reel" if state.get("execution_mode") == "reel" else "dry-run"


def lancer(action: str, dry_run: bool, timeout: int = 60):
    """Lance la commande du catalogue. Renvoie (succès, commande, sortie)."""
    commande = construire_commande(action, {}, dry_run=dry_run)
    args = shlex.split(commande)
    if args[0] != "kubectl":
        raise ValueError(f"Commande non autorisée : {commande}")
    try:
        r = subprocess.run(args, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        return False, commande, "kubectl introuvable"
    except subprocess.TimeoutExpired:
        return False, commande, "délai dépassé"
    sortie = (r.stdout.strip() or r.stderr.strip())[:300]
    return r.returncode == 0, commande, sortie