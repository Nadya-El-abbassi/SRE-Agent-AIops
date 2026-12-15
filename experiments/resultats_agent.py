"""Construit le tableau des incidents réels de l'agent depuis son journal d'audit.

À lancer depuis la racine du dépôt avec l'environnement Python de l'agent :
    python experiments/resultats_agent.py
"""

import json
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parent.parent
AUDIT = RACINE / "agent" / "audit" / "audit.jsonl"
SORTIE = RACINE / "experiments" / "mesures_agent.csv"

# Actions attendues selon experiments/PROTOCOLE.md.
ATTENDU = {
    "erreurs": "rollback",
    "cpu": "scale",
    "memoire": "rollback",
    "crash": "aucune",
    "derive": "aucune",
}
COLONNES = [
    "horodatage", "scenario", "alerte", "niveau", "action", "action_correcte",
    "confiance", "decision", "mttd_s", "prise_en_charge_s", "diagnostic_s",
    "attente_humaine_s", "mttr_s", "resolu",
]


def lire_incidents_reels() -> list[dict]:
    """Charge uniquement les entrées d'audit produites en mode réel."""
    if not AUDIT.exists():
        raise FileNotFoundError(f"Journal d'audit introuvable : {AUDIT}")

    incidents = []
    with AUDIT.open(encoding="utf-8") as fichier:
        for numero, texte in enumerate(fichier, start=1):
            if not texte.strip():
                continue
            try:
                entree = json.loads(texte)
            except json.JSONDecodeError as erreur:
                raise ValueError(
                    f"JSON invalide dans {AUDIT}, ligne {numero} : {erreur}"
                ) from erreur

            if entree.get("mode_execution") != "reel":
                continue

            diagnostic = entree.get("diagnostic") or {}
            metriques = entree.get("metriques") or {}
            scenario = entree.get("scenario")
            action = diagnostic.get("action_proposee")
            action_attendue = ATTENDU.get(scenario)
            incidents.append({
                "horodatage": entree.get("horodatage"),
                "scenario": scenario,
                "alerte": entree.get("alerte"),
                "niveau": entree.get("niveau_autonomie"),
                "action": action,
                "action_correcte": (
                    action == action_attendue if action_attendue is not None else None
                ),
                "confiance": diagnostic.get("confiance"),
                "decision": entree.get("decision"),
                "mttd_s": metriques.get("mttd_s"),
                "prise_en_charge_s": metriques.get("prise_en_charge_s"),
                "diagnostic_s": metriques.get("temps_diagnostic_s"),
                "attente_humaine_s": metriques.get("attente_humaine_s"),
                "mttr_s": metriques.get("mttr_s"),
                "resolu": metriques.get("resolu"),
            })
    return incidents


def main() -> None:
    incidents = lire_incidents_reels()
    tableau = pd.DataFrame(incidents, columns=COLONNES)
    tableau.to_csv(SORTIE, index=False, encoding="utf-8")

    print(f"{len(tableau)} incident(s) réel(s) -> {SORTIE}\n")
    if tableau.empty:
        print("Aucun incident réel à résumer.")
        return

    tableau["action_correcte"] = tableau["action_correcte"].fillna(False)
    tableau["resolu"] = tableau["resolu"].fillna(False)
    resume = tableau.groupby(["scenario", "niveau"], dropna=False).agg(
        essais=("alerte", "size"),
        actions_correctes=("action_correcte", "sum"),
        mttd_median_s=("mttd_s", "median"),
        diagnostic_median_s=("diagnostic_s", "median"),
        mttr_median_s=("mttr_s", "median"),
        resolus=("resolu", "sum"),
    )
    print(resume.round(1).to_string())


if __name__ == "__main__":
    main()
