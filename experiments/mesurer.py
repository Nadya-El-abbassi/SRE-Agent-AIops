"""Calcule le MTTD et le MTTR de chaque panne à partir du journal et de l'historique des alertes.

Pour chaque injection de experiments/incidents.csv :
  MTTD = première évaluation où l'alerte attendue est FIRING  - heure de l'injection
  MTTR = première évaluation où elle n'est plus FIRING        - heure de l'injection
Une injection faite alors que l'alerte était déjà active est exclue (pas de mesure possible).
Même définition avec ou sans agent : seule la façon de réparer change.

Prérequis : kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090:9090
Usage     : python experiments/mesurer.py --mode sans_agent --depuis 2026-12-15T09:00:00
            ajouter --exclure "2026-12-14T00:10:01=raison" pour écarter un essai non conforme au protocole
Sortie    : tableau dans le terminal + experiments/mesures_<mode>.csv
"""
import argparse
import csv
import itertools
import json
import statistics
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
JOURNAL = DOSSIER / "incidents.csv"
PAS = 5                       # secondes : pas de lecture de l'historique (les règles sont évaluées toutes les 15 s)
FENETRE_MAX = timedelta(minutes=30)
# action qui supprime la cause : retablir (CHAOS_MODE=aucun), ou retour au trafic normal pour la dérive
REPARATION = {"derive": "lancement"}        # pour les autres pannes : "reparation" ; crash : aucune


def date_utc(texte: str) -> datetime:
    date = datetime.fromisoformat(texte)
    return date if date.tzinfo else date.replace(tzinfo=UTC)


def instants_firing(prometheus: str, alerte: str, debut: datetime, fin: datetime) -> list[datetime]:
    """Instants (pas de 5 s) où l'alerte est FIRING, d'après la série ALERTS de Prometheus."""
    requete = f'max(ALERTS{{alertname="{alerte}",alertstate="firing"}})'
    parametres = urllib.parse.urlencode({"query": requete, "start": debut.timestamp(),
                                         "end": fin.timestamp(), "step": PAS})
    with urllib.request.urlopen(f"{prometheus}/api/v1/query_range?{parametres}", timeout=30) as reponse:
        resultat = json.load(reponse)["data"]["result"]
    if not resultat:
        return []
    return [datetime.fromtimestamp(float(t), UTC) for t, _ in resultat[0]["values"]]


def mesurer(prometheus: str, lignes: list[dict], i: int, exclues: dict[str, str]) -> dict:
    injection = lignes[i]
    debut = date_utc(injection["horodatage_utc"])
    maintenant = datetime.now(UTC)
    suivantes = [date_utc(ligne["horodatage_utc"]) for ligne in lignes[i + 1:] if ligne["evenement"] == "injection"]
    fin = min([debut + FENETRE_MAX, maintenant, *suivantes[:1]])
    mesure = {"injection_utc": f"{debut:%Y-%m-%d %H:%M:%S}", "scenario": injection["scenario"],
              "alerte": injection["alerte_attendue"], "mttd_s": "", "mttr_s": "", "reparation_s": "", "statut": ""}

    if f"{debut:%Y-%m-%dT%H:%M:%S}" in exclues:
        mesure["statut"] = f"écartée : {exclues[f'{debut:%Y-%m-%dT%H:%M:%S}']}"
        return mesure
    evenement = REPARATION.get(injection["scenario"], "reparation")
    reparation = None if injection["scenario"] == "crash" else next(
        (date_utc(ligne["horodatage_utc"]) for ligne in lignes[i + 1:]
         if ligne["evenement"] == evenement and debut < date_utc(ligne["horodatage_utc"]) < fin), None)
    if reparation:
        mesure["reparation_s"] = round((reparation - debut).total_seconds())

    instants = instants_firing(prometheus, injection["alerte_attendue"], debut - timedelta(seconds=60), fin)
    if any(t <= debut for t in instants):
        mesure["statut"] = "exclue : alerte déjà active"
        return mesure
    apres = [t for t in instants if t > debut]
    if not apres:
        mesure["statut"] = "non détectée"
        return mesure
    mesure["mttd_s"] = round((apres[0] - debut).total_seconds())
    # fin de l'alerte : premier trou de plus d'un pas dans la série FIRING
    fin_alerte = next((a + timedelta(seconds=PAS) for a, b in itertools.pairwise(apres)
                       if (b - a).total_seconds() > PAS * 1.5), None)
    if fin_alerte is None and apres[-1] < fin - timedelta(seconds=2 * PAS):
        fin_alerte = apres[-1] + timedelta(seconds=PAS)
    if fin_alerte is None:
        encore = fin == maintenant
        mesure["statut"] = "en cours : alerte encore active" if encore else "détectée, pas rétablie dans la fenêtre"
        return mesure
    mesure["mttr_s"] = round((fin_alerte - debut).total_seconds())
    mesure["statut"] = "ok"
    return mesure


def main() -> None:
    parser = argparse.ArgumentParser(description="MTTD / MTTR depuis incidents.csv et Prometheus.")
    parser.add_argument("--mode", default="sans_agent", help="étiquette des mesures : sans_agent ou avec_agent")
    parser.add_argument("--depuis", type=date_utc, help="ignorer les injections avant cette date (UTC)")
    parser.add_argument("--exclure", action="append", default=[], metavar="DATE=RAISON",
                        help="écarter une injection, ex. 2026-12-14T00:10:01=panne modifiée hors journal")
    parser.add_argument("--prometheus", default="http://localhost:9090")
    args = parser.parse_args()
    exclues = dict(e.split("=", 1) for e in args.exclure)

    with JOURNAL.open(encoding="utf-8") as f:
        lignes = list(csv.DictReader(f))
    mesures = [mesurer(args.prometheus, lignes, i, exclues) for i, ligne in enumerate(lignes)
               if ligne["evenement"] == "injection" and ligne["alerte_attendue"]
               and (args.depuis is None or date_utc(ligne["horodatage_utc"]) >= args.depuis)]

    sortie = DOSSIER / f"mesures_{args.mode}.csv"
    with sortie.open("w", newline="", encoding="utf-8") as f:
        ecrivain = csv.DictWriter(f, fieldnames=["mode", *mesures[0]] if mesures else ["mode"])
        ecrivain.writeheader()
        ecrivain.writerows({"mode": args.mode, **m} for m in mesures)

    print(f"{'injection (UTC)':<20} {'scénario':<9} {'alerte':<15} {'MTTD':>6} {'MTTR':>6} {'répar.':>6}  statut")
    for m in mesures:
        print(f"{m['injection_utc']:<20} {m['scenario']:<9} {m['alerte']:<15} {m['mttd_s']!s:>6} "
              f"{m['mttr_s']!s:>6} {m['reparation_s']!s:>6}  {m['statut']}")
    print("\nMoyennes (secondes, mesures « ok » seulement) :")
    for scenario in dict.fromkeys(m["scenario"] for m in mesures):
        ok = [m for m in mesures if m["scenario"] == scenario and m["statut"] == "ok"]
        if ok:
            print(f"  {scenario:<9} n={len(ok)}  MTTD={statistics.mean(m['mttd_s'] for m in ok):6.0f}"
                  f"  MTTR={statistics.mean(m['mttr_s'] for m in ok):6.0f}")
    print(f"\nRésultats : {sortie}")


if __name__ == "__main__":
    main()
