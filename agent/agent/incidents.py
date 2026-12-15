"""Lecture et mise à jour du journal des incidents injectés par chaos/."""
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path


JOURNAL = Path(__file__).resolve().parents[2] / "experiments" / "incidents.csv"
ENTETE = ["horodatage_utc", "scenario", "evenement", "alerte_attendue", "details"]
AGE_MAX = timedelta(minutes=30)


def _date(texte: str | None):
    if not texte:
        return None
    date = datetime.fromisoformat(texte.replace("Z", "+00:00"))
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    return date.astimezone(timezone.utc)


def derniere_injection(nom_alerte: str, heure_alerte: str | None = None):
    """Retourne l'injection la plus récente associée à l'alerte, si elle est récente."""
    if not JOURNAL.exists():
        return None

    limite = _date(heure_alerte) or datetime.now(timezone.utc)
    candidates = []
    with JOURNAL.open(encoding="utf-8", newline="") as fichier:
        for ligne in csv.DictReader(fichier):
            if (ligne.get("evenement") != "injection"
                    or ligne.get("alerte_attendue") != nom_alerte):
                continue
            heure = _date(ligne.get("horodatage_utc"))
            if heure and heure <= limite and limite - heure <= AGE_MAX:
                candidates.append((heure, ligne))

    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def noter_reparation_agent(scenario: str | None, alerte: str, details: str) -> None:
    """Ajoute au journal une action de réparation exécutée avec succès par l'agent."""
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    nouveau = not JOURNAL.exists()
    with JOURNAL.open("a", newline="", encoding="utf-8") as fichier:
        ecrivain = csv.writer(fichier)
        if nouveau:
            ecrivain.writerow(ENTETE)
        ecrivain.writerow([
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            scenario or "inconnu",
            "reparation",
            alerte,
            f"agent : {details}",
        ])
