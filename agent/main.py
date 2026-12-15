import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from agent.graph import build_graph  # noqa: E402
from agent.incidents import derniere_injection  # noqa: E402


PAS_SURVEILLANCE_S = 15


def alerte_reelle():
    """Alerte la plus grave (puis la plus ancienne) parmi celles qui sont actives."""
    from agent.prometheus_client import lire_alertes_actives

    alertes = lire_alertes_actives()
    if not alertes:
        return None, 0
    gravite = {"critical": 0, "warning": 1}
    alertes.sort(key=lambda alerte: (gravite.get(alerte["severity"], 9), alerte["fired_at"] or ""))
    return alertes[0], len(alertes)


def completer_avec_injection(alerte: dict) -> None:
    """Ajoute l'heure de la panne depuis le journal des injections."""
    injection = derniere_injection(alerte["name"], alerte["fired_at"])
    if injection:
        alerte["fault_started_at"] = injection["horodatage_utc"]
        alerte["scenario"] = injection["scenario"]
        print(f"Panne injectée à {injection['horodatage_utc']} "
              f"(scénario {injection['scenario']})")
    else:
        print("Aucune injection récente trouvée dans experiments/incidents.csv : "
              "MTTD et MTTR seront n/a.")


def traiter(etat: dict, niveau: str, reel: bool) -> None:
    etat.update(
        autonomy_level=niveau,
        timeline=[],
        received_at=time.time(),
        execution_mode="reel" if reel else "dry-run",
    )
    resultat = build_graph().invoke(etat)
    print(resultat["report"])
    print(f"\nRapport sauvegardé : {resultat.get('report_path')}")


def surveiller(niveau: str, reel: bool) -> None:
    """Interroge Prometheus en boucle et ne traite chaque alerte qu'une fois."""
    print(f"Surveillance de Prometheus toutes les {PAS_SURVEILLANCE_S} s "
          "(Ctrl+C pour arrêter)")
    deja_traitees = set()
    while True:
        try:
            alerte, nombre = alerte_reelle()
        except Exception as erreur:
            print(f"Prometheus injoignable ({type(erreur).__name__}), nouvel essai "
                  f"dans {PAS_SURVEILLANCE_S} s")
            alerte, nombre = None, 0

        if alerte:
            identifiant = (alerte["name"], alerte["fired_at"])
            if identifiant not in deja_traitees:
                deja_traitees.add(identifiant)
                print(f"\n{nombre} alerte(s) active(s). Traitement de : {alerte['name']}")
                completer_avec_injection(alerte)
                traiter({"alert": alerte, "context": {}, "collect_mode": "reel"}, niveau, reel)
        time.sleep(PAS_SURVEILLANCE_S)


def main():
    # Usage : python main.py <fichier.json | prometheus | surveiller> [niveau] [--reel]
    args = [argument for argument in sys.argv[1:] if not argument.startswith("--")]
    reel = "--reel" in sys.argv[1:]
    source = args[0] if args else "fake_alerts/oomkilled.json"
    niveau = args[1] if len(args) > 1 else "validation"
    source_reelle = source in ("prometheus", "surveiller")

    if reel:
        if source_reelle:
            print("⚠ MODE RÉEL : les actions approuvées seront exécutées sur le cluster.")
        else:
            print("Le drapeau --reel est ignoré avec un fichier simulé : rien ne sera lancé.")

    if source == "surveiller":
        try:
            surveiller(niveau, reel)
        except KeyboardInterrupt:
            print("\nSurveillance arrêtée.")
        return

    if source == "prometheus":
        try:
            alerte, nombre = alerte_reelle()
        except Exception as erreur:
            sys.exit(f"Prometheus injoignable ({type(erreur).__name__}). "
                     "Le port-forward est-il actif sur le port 9090 ?")
        if alerte is None:
            print("Aucune alerte active : rien à traiter.")
            return
        print(f"{nombre} alerte(s) active(s). Traitement de : {alerte['name']}")
        completer_avec_injection(alerte)
        etat = {"alert": alerte, "context": {}, "collect_mode": "reel"}
    else:
        donnees = json.loads(Path(source).read_text(encoding="utf-8"))
        etat = {"alert": donnees["alert"], "context": donnees["context"],
                "collect_mode": "fake"}

    traiter(etat, niveau, reel)


if __name__ == "__main__":
    main()
