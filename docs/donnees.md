# Données : 2015 Flight Delays and Cancellations

Ce document décrit le jeu de données utilisé pour entraîner les modèles du service d'inférence (`service/`) : sa provenance, son contenu, sa qualité, et la façon dont nous le préparons.

## 1. Source

| | |
|---|---|
| Nom | *2015 Flight Delays and Cancellations* |
| Fournisseur | Kaggle, jeu `usdot/flight-delays` (données du U.S. Department of Transportation) |
| Période | Année 2015, janvier à décembre |
| Fichier utilisé | `flights.csv` (les fichiers `airlines.csv` et `airports.csv` ne sont pas utilisés) |
| Taille | 5 819 079 vols, 31 colonnes, 592 Mo |
| Granularité | Une ligne = un vol intérieur américain |

## 2. Récupérer les données

Le fichier n'est **pas versionné** : il dépasse la limite de 100 Mo de GitHub. Le dossier `data/` est ignoré par `.gitignore`.

1. Télécharger le jeu sur Kaggle : <https://www.kaggle.com/datasets/usdot/flight-delays>, ou en ligne de commande : `kaggle datasets download -d usdot/flight-delays`.
2. Placer `flights.csv` dans `service/data/flights.csv`.

Le jeton Kaggle (`kaggle.json`) est un secret : il ne doit jamais être commité.

## 3. Dictionnaire des colonnes

Rôle : **variable** = entrée du modèle, **cible** = ce que l'on prédit, **filtre** = sert à sélectionner les lignes, **exclue** = non utilisée.

| Colonne | Description | Rôle |
|---|---|---|
| `YEAR` | Année (toujours 2015) | exclue |
| `MONTH` | Mois (1–12) | filtre et découpage train/test |
| `DAY` | Jour du mois | exclue |
| `DAY_OF_WEEK` | Jour de la semaine (1 = lundi, 7 = dimanche) | variable |
| `AIRLINE` | Code de la compagnie (14 compagnies, ex. `AA`, `DL`) | variable |
| `FLIGHT_NUMBER` | Numéro de vol | exclue |
| `TAIL_NUMBER` | Immatriculation de l'avion | exclue |
| `ORIGIN_AIRPORT` | Code IATA de l'aéroport de départ | variable |
| `DESTINATION_AIRPORT` | Code IATA de l'aéroport d'arrivée | variable |
| `SCHEDULED_DEPARTURE` | Heure de départ prévue (HHMM) | variable |
| `DEPARTURE_TIME` | Heure de départ réelle | exclue (fuite) |
| `DEPARTURE_DELAY` | Retard au départ en minutes (négatif = en avance) | **cible** |
| `TAXI_OUT` | Temps de roulage au départ | exclue (fuite) |
| `WHEELS_OFF` | Heure de décollage | exclue (fuite) |
| `SCHEDULED_TIME` | Durée de vol prévue (minutes) | variable |
| `ELAPSED_TIME` | Durée réelle | exclue (fuite) |
| `AIR_TIME` | Temps en vol | exclue (fuite) |
| `DISTANCE` | Distance (miles) | variable |
| `WHEELS_ON` | Heure d'atterrissage | exclue (fuite) |
| `TAXI_IN` | Temps de roulage à l'arrivée | exclue (fuite) |
| `SCHEDULED_ARRIVAL` | Heure d'arrivée prévue (HHMM) | variable |
| `ARRIVAL_TIME` | Heure d'arrivée réelle | exclue (fuite) |
| `ARRIVAL_DELAY` | Retard à l'arrivée | exclue (fuite) |
| `DIVERTED` | 1 si le vol a été dérouté | filtre |
| `CANCELLED` | 1 si le vol a été annulé | filtre |
| `CANCELLATION_REASON` | Motif d'annulation (A–D) | exclue |
| `AIR_SYSTEM_DELAY`, `SECURITY_DELAY`, `AIRLINE_DELAY`, `LATE_AIRCRAFT_DELAY`, `WEATHER_DELAY` | Répartition du retard par cause | exclue (fuite) |

**Pourquoi exclure les colonnes « fuite » ?** Elles ne sont connues qu'après le départ. Le service prédit le retard *avant* le départ : il ne doit utiliser que des informations disponibles au moment de la réservation.

## 4. Qualité des données

| Constat | Volume | Traitement |
|---|---|---|
| Vols annulés | 89 884 (1,5 %) | retirés : pas de retard de départ |
| Vols déroutés | 15 187 (0,3 %) | retirés |
| `DEPARTURE_DELAY` manquant | 86 153 | retirés (presque tous des vols annulés) |
| Octobre : codes d'aéroports numériques (ex. `10397`) au lieu des codes IATA | 486 165 vols | mois exclu |
| Départs en avance (retard négatif) | — | ramenés à 0 pour la régression |
| Retards extrêmes | — | plafonnés à 300 min (5 h) |

Après filtrage des annulés et déroutés, il reste **5 714 008 vols effectués**. Parmi eux, **18,4 %** partent avec 15 minutes de retard ou plus (classes déséquilibrées), et le retard moyen au départ est de 9,3 minutes (les départs en avance comptent en négatif).

Vols par mois :

| Mois | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Vols (milliers) | 470 | 429 | 504 | 485 | 497 | 504 | 521 | 511 | 465 | 486 | 468 | 479 |

## 5. Préparation pour l'entraînement

Le notebook `service/entrainement.ipynb` applique les étapes suivantes :

1. **Échantillon** : 5 % des vols, tirés par morceaux de 500 000 lignes (le fichier entier ne tient pas confortablement en mémoire).
2. **Filtres** : vols annulés, déroutés, sans retard renseigné, et mois d'octobre retirés.
3. **Variables** (calculées par `service/api/features.py`, partagé avec l'API pour garantir les mêmes formules) :

| Variable | Calcul |
|---|---|
| `airline`, `origin_airport`, `destination_airport` | colonnes d'origine, encodées en one-hot (catégories de moins de 30 vols regroupées) |
| `day_of_week` | colonne d'origine |
| `dep_hour` | `SCHEDULED_DEPARTURE // 100` |
| `arr_hour` | `(SCHEDULED_ARRIVAL // 100) % 24` |
| `is_weekend` | 1 si samedi ou dimanche |
| `scheduled_time`, `distance` | colonnes d'origine, standardisées |

4. **Deux cibles** :
   - régression : `DEPARTURE_DELAY` borné entre 0 et 300 minutes ;
   - classification : 1 si `DEPARTURE_DELAY` ≥ 15 minutes (définition officielle d'un vol en retard aux États-Unis).
5. **Découpage temporel** : entraînement sur janvier–août, test sur septembre, novembre et décembre. Un découpage aléatoire mélangerait des vols du même jour dans les deux ensembles et surestimerait la qualité du modèle.

## 6. Résultats actuels

Valeurs enregistrées dans `service/models/metadata.json` (jeu de test) :

| Modèle | Métriques |
|---|---|
| Régression Ridge | MAE 16,8 min · RMSE 31,3 min · R² 0,00 |
| Régression logistique (classes équilibrées) | Rappel 0,61 · Précision 0,22 · F1 0,33 · ROC AUC 0,63 |

Les variables connues avant le départ expliquent mal le nombre exact de minutes de retard (R² proche de 0). En revanche, le classifieur repère environ 6 retards sur 10. Pour ce projet, le modèle sert surtout de **charge de travail réaliste** à superviser : sa qualité prédictive n'est pas l'objet principal.

## 7. Contrat d'entrée de l'API

Correspondance entre le corps JSON de `POST /predict` et les colonnes du jeu de données :

| Champ JSON | Colonne | Contrainte |
|---|---|---|
| `airline` | `AIRLINE` | texte |
| `origin_airport` | `ORIGIN_AIRPORT` | texte (code IATA) |
| `destination_airport` | `DESTINATION_AIRPORT` | texte (code IATA) |
| `day_of_week` | `DAY_OF_WEEK` | 1 à 7 |
| `scheduled_departure` | `SCHEDULED_DEPARTURE` | HHMM, 0 à 2359 |
| `scheduled_arrival` | `SCHEDULED_ARRIVAL` | HHMM, 0 à 2359 |
| `scheduled_time` | `SCHEDULED_TIME` | > 0 |
| `distance` | `DISTANCE` | > 0 |

Un code de compagnie ou d'aéroport inconnu ne provoque pas d'erreur : l'encodeur l'ignore (`handle_unknown="ignore"`).
