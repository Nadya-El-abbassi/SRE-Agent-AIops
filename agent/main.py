import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from agent.graph import build_graph  # noqa: E402


def alerte_reelle():
    """Alerte la plus grave (puis la plus ancienne) parmi celles qui sont actives."""
    from agent.prometheus_client import lire_alertes_actives
    alertes = lire_alertes_actives()
    if not alertes:
        return None, 0
    gravite = {"critical": 0, "warning": 1}
    alertes.sort(key=lambda a: (gravite.get(a["severity"], 9), a["fired_at"] or ""))
    return alertes[0], len(alertes)


def main():
    # Usage : python main.py <fichier_alerte.json | prometheus> [niveau] [--reel]
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    reel = "--reel" in sys.argv[1:]
    source = args[0] if len(args) > 0 else "fake_alerts/oomkilled.json"
    niveau = args[1] if len(args) > 1 else "validation"

    if reel:
        if source == "prometheus":
            print("⚠ MODE RÉEL : les actions approuvées seront exécutées sur le cluster.")
        else:
            print("Le drapeau --reel est ignoré avec un fichier simulé : rien ne sera lancé.")

    if source == "prometheus":
        try:
            alerte, nombre = alerte_reelle()
        except Exception as e:
            sys.exit(f"Prometheus injoignable ({type(e).__name__}). "
                     "Le port-forward est-il actif sur le port 9090 ?")
        if alerte is None:
            print("Aucune alerte active : rien à traiter.")
            return
        print(f"{nombre} alerte(s) active(s). Traitement de : {alerte['name']}")
        etat = {"alert": alerte, "context": {}, "collect_mode": "reel"}
    else:
        data = json.loads(Path(source).read_text(encoding="utf-8"))
        etat = {"alert": data["alert"], "context": data["context"], "collect_mode": "fake"}

    etat.update(autonomy_level=niveau, timeline=[], received_at=time.time(),
                execution_mode="reel" if reel else "dry-run")

    resultat = build_graph().invoke(etat)
    print(resultat["report"])
    print(f"\nRapport sauvegardé : {resultat.get('report_path')}")


if __name__ == "__main__":
    main()