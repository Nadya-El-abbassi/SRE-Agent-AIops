"""Rapport de dérive des données (Evidently) : vols d'entraînement vs vols reçus par l'API.

Référence : un échantillon des vols d'entraînement (service/data/flights.csv, mois 1 à 8), lu en local,
            ou (--ref-debut/--ref-fin) une période de trafic sain relue dans Loki.
Courant   : les entrées des prédictions, relues dans Loki (lignes JSON message="prediction").

Prérequis : kubectl port-forward -n monitoring svc/loki 3100:3100   (dans un terminal dédié)
Usage     : python drift/rapport_derive.py --debut 2026-12-14T12:43:00 --fin 2026-12-14T12:49:00
            python drift/rapport_derive.py --minutes 10      (les 10 dernières minutes)
            python drift/rapport_derive.py --debut ... --fin ... --ref-debut ... --ref-fin ...
Sortie    : experiments/derive_<heure>_vs_<référence>.html + résumé dans le terminal.
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request
import warnings
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
from evidently import DataDefinition, Dataset, Report
from evidently.presets import DataDriftPreset

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "service"))
# import après sys.path : mêmes formules que l'API
from api.features import CATEGORICAL, NUMERIC, build_features

warnings.filterwarnings("ignore")  # avertissements numériques de scipy, sans effet sur le résultat

DONNEES = RACINE / "service" / "data" / "flights.csv"
SORTIE = RACINE / "experiments"
MOIS_ENTRAINEMENT = [1, 2, 3, 4, 5, 6, 7, 8]
COLONNES = ["MONTH", "DAY_OF_WEEK", "AIRLINE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT", "SCHEDULED_DEPARTURE",
            "SCHEDULED_ARRIVAL", "SCHEDULED_TIME", "DISTANCE", "CANCELLED", "DIVERTED"]


def reference(n: int = 5000) -> pd.DataFrame:
    """Échantillon des vols d'entraînement, préparé comme dans le notebook."""
    if not DONNEES.exists():
        sys.exit(f"Données d'entraînement introuvables : {DONNEES}")
    morceaux = [m.sample(frac=0.01, random_state=i) for i, m in enumerate(
        pd.read_csv(DONNEES, usecols=COLONNES, chunksize=500_000,
                    dtype={"ORIGIN_AIRPORT": str, "DESTINATION_AIRPORT": str}))]
    vols = pd.concat(morceaux, ignore_index=True)
    vols.columns = vols.columns.str.lower()
    vols = vols[(vols.cancelled == 0) & (vols.diverted == 0) & vols.month.isin(MOIS_ENTRAINEMENT)]
    vols = vols.dropna(subset=["scheduled_time"])
    return build_features(vols.sample(min(n, len(vols)), random_state=42)).reset_index(drop=True)


def courant(loki: str, debut: datetime, fin: datetime) -> pd.DataFrame:
    """Entrées des prédictions entre debut et fin, lues dans Loki."""
    parametres = urllib.parse.urlencode({
        "query": '{app="skypulse-api"} | json | message="prediction"',
        "start": int(debut.timestamp() * 1e9), "end": int(fin.timestamp() * 1e9),
        "limit": 5000, "direction": "backward"})
    with urllib.request.urlopen(f"{loki}/loki/api/v1/query_range?{parametres}", timeout=30) as reponse:
        flux = json.load(reponse)["data"]["result"]
    lignes = [json.loads(ligne) for f in flux for _, ligne in f["values"]]
    if not lignes:
        sys.exit("Aucune prédiction trouvée dans Loki pour cette période (trafic lancé ? port-forward actif ?).")
    return build_features(pd.DataFrame(lignes)).reset_index(drop=True)


def date_utc(texte: str) -> datetime:
    date = datetime.fromisoformat(texte)
    return date if date.tzinfo else date.replace(tzinfo=UTC)


def main() -> None:
    parser = argparse.ArgumentParser(description="Rapport Evidently : entraînement vs trafic reçu.")
    parser.add_argument("--debut", type=date_utc, help="début de la période (UTC), ex. 2026-12-14T12:43:00")
    parser.add_argument("--fin", type=date_utc, help="fin de la période (UTC)")
    parser.add_argument("--minutes", type=int, default=10, help="sans --debut : les N dernières minutes")
    parser.add_argument("--ref-debut", type=date_utc, help="référence = trafic Loki à partir de cette date (UTC)")
    parser.add_argument("--ref-fin", type=date_utc, help="fin de la période de référence (UTC)")
    parser.add_argument("--loki", default="http://localhost:3100")
    args = parser.parse_args()
    fin = args.fin or datetime.now(UTC)
    debut = args.debut or fin - timedelta(minutes=args.minutes)

    definition = DataDefinition(numerical_columns=NUMERIC, categorical_columns=CATEGORICAL)
    if args.ref_debut:
        ref, source = courant(args.loki, args.ref_debut, args.ref_fin or debut), "trafic sain (Loki)"
    else:
        ref, source = reference(), "entraînement"
    cur = courant(args.loki, debut, fin)
    resultat = Report([DataDriftPreset()]).run(reference_data=Dataset.from_pandas(ref, data_definition=definition),
                                                current_data=Dataset.from_pandas(cur, data_definition=definition))

    SORTIE.mkdir(exist_ok=True)
    fichier = SORTIE / f"derive_{debut:%Y%m%d_%H%M}_vs_{'trafic' if args.ref_debut else 'entrainement'}.html"
    resultat.save_html(str(fichier))
    print(f"Période (UTC)   : {debut:%Y-%m-%d %H:%M} -> {fin:%H:%M}")
    print(f"Vols comparés   : {len(ref)} ({source}) vs {len(cur)} (reçus)")
    for metrique in resultat.dict()["metrics"]:
        nom, valeur = metrique["metric_name"], metrique["value"]
        if nom.startswith("DriftedColumnsCount"):
            print(f"Colonnes en dérive : {valeur['count']:.0f} sur {len(NUMERIC) + len(CATEGORICAL)} "
                  f"({valeur['share']:.0%})")
        elif nom.startswith("ValueDrift"):
            config = metrique["config"]
            # p-value : dérive si < seuil ; distance (Wasserstein, Jensen-Shannon) : dérive si >= seuil
            derive = valeur < config["threshold"] if "p_value" in config["method"] else valeur >= config["threshold"]
            print(f"  {config['column']:<20} {'DÉRIVE' if derive else 'ok':<7} {config['method']:<28} = {valeur:.3f}")
    print(f"Rapport : {fichier}")


if __name__ == "__main__":
    main()
