import json
import sys
from pathlib import Path
import time

from agent.graph import build_graph


def main():
    # Usage : python main.py [fichier_alerte] [niveau_autonomie]
    chemin = Path(sys.argv[1] if len(sys.argv) > 1 else "fake_alerts/oomkilled.json")
    niveau = sys.argv[2] if len(sys.argv) > 2 else "validation"

    data = json.loads(chemin.read_text(encoding="utf-8"))

    etat_initial = {
        "alert": data["alert"],
        "context": data["context"],
        "autonomy_level": niveau,
        "timeline": [],
        "received_at": time.time(),
        
    }

    graphe = build_graph()
    resultat = graphe.invoke(etat_initial)

    print(resultat["report"])
    print(f"\nRapport sauvegardé : {resultat['report_path']}")


if __name__ == "__main__":
    main()