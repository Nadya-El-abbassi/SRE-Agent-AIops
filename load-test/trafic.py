"""Générateur de trafic pour skypulse-api (bibliothèque standard uniquement).

Variables d'environnement :
  URL      adresse du service (défaut : http://skypulse-api)
  DUREE_S  durée du test en secondes (défaut : 300)
  RPS      nombre de requêtes par seconde visé (défaut : 8)
  PROFIL   normal (vols proches de l'entraînement) ou derive (vols de nuit, très longs : dérive des données)
"""
import json
import os
import random
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

URL = os.environ.get("URL", "http://skypulse-api").rstrip("/") + "/predict"
DUREE_S = int(os.environ.get("DUREE_S", "300"))
RPS = float(os.environ.get("RPS", "8"))
PROFIL = os.environ.get("PROFIL", "normal")

# (origine, destination, distance en miles, durée prévue en minutes)
ROUTES = [
    ("JFK", "LAX", 2475, 375),
    ("ATL", "ORD", 606, 120),
    ("LAX", "SFO", 337, 85),
    ("ORD", "DFW", 802, 150),
    ("DEN", "PHX", 602, 115),
    ("SEA", "LAS", 867, 150),
]
COMPAGNIES = ["AA", "DL", "UA", "WN"]

# Profil « derive » : longs courriers de nuit, le week-end, d'autres compagnies (entraînement : 826 ± 611 miles)
ROUTES_DERIVE = [
    ("JFK", "SFO", 2586, 385),
    ("BOS", "LAX", 2611, 375),
    ("MIA", "SEA", 2724, 400),
    ("EWR", "SFO", 2565, 380),
    ("ATL", "LAX", 1946, 280),
    ("ORD", "HNL", 4243, 540),
]
COMPAGNIES_DERIVE = ["B6", "NK", "AS", "VX"]


def hhmm_plus(hhmm, minutes):
    """Ajoute des minutes à une heure au format HHMM (ex. 1730 + 375 -> 2345)."""
    total = ((hhmm // 100) * 60 + hhmm % 100 + minutes) % (24 * 60)
    return (total // 60) * 100 + total % 60


def vol_aleatoire():
    if PROFIL == "derive":
        origine, destination, distance, duree = random.choice(ROUTES_DERIVE)
        heure = random.choice([22, 23, 0, 1, 2, 3, 4, 5])
        compagnie, jour = random.choice(COMPAGNIES_DERIVE), random.randint(6, 7)
    else:
        origine, destination, distance, duree = random.choice(ROUTES)
        heure, compagnie, jour = random.randint(6, 21), random.choice(COMPAGNIES), random.randint(1, 7)
    depart = heure * 100 + random.choice([0, 15, 30, 45])
    return {
        "airline": compagnie,
        "origin_airport": origine,
        "destination_airport": destination,
        "day_of_week": jour,
        "scheduled_departure": depart,
        "scheduled_arrival": hhmm_plus(depart, duree),
        "scheduled_time": duree,
        "distance": distance,
    }


def envoyer(vol):
    """Envoie un vol à /predict et renvoie le code HTTP (0 si le service ne répond pas)."""
    requete = urllib.request.Request(URL, json.dumps(vol).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(requete, timeout=5) as reponse:
            return reponse.status
    except urllib.error.HTTPError as erreur:
        return erreur.code
    except OSError:
        return 0


def log(**champs):
    horodatage = datetime.now(UTC).isoformat(timespec="milliseconds")
    print(json.dumps({"ts": horodatage, **champs}), flush=True)


def main():
    log(message="debut", url=URL, duree_s=DUREE_S, rps=RPS, profil=PROFIL)
    codes = {}
    fin = time.monotonic() + DUREE_S
    prochain_bilan = time.monotonic() + 30
    while time.monotonic() < fin:
        debut = time.monotonic()
        code = envoyer(vol_aleatoire())
        codes[code] = codes.get(code, 0) + 1
        if time.monotonic() >= prochain_bilan:
            log(message="bilan", codes=codes)
            prochain_bilan += 30
        time.sleep(max(0.0, 1 / RPS - (time.monotonic() - debut)))
    log(message="fin", codes=codes)


if __name__ == "__main__":
    main()
