# Dérive des données

Deux niveaux de détection :

| Niveau | Outil | Quand |
|---|---|---|
| En direct | métrique `vol_distance_miles` + alerte `DataDrift` (`monitoring/alerte-derive.yaml`) | distance moyenne sur 5 min > 1450 miles (entraînement : 826 ± 611) |
| En détail | `rapport_derive.py` (Evidently) | compare les 9 variables du modèle, après une alerte |

## Utilisation

```powershell
pip install -r drift/requirements.txt          # evidently 0.7 exige pandas < 3
kubectl port-forward -n monitoring svc/loki 3100:3100
python drift/rapport_derive.py --debut 2026-12-14T12:43:00 --fin 2026-12-14T12:49:00                       # vs entraînement
python drift/rapport_derive.py --debut ... --fin ... --ref-debut 2026-12-14T12:36:30 --ref-fin 2026-12-14T12:40:30   # vs trafic sain
```

- Référence « entraînement » : échantillon de 5 000 vols de `service/data/flights.csv` (mois 1 à 8), lu en local et jamais commité.
- Référence « trafic sain » : une période sans incident relue dans Loki.
- Les rapports HTML sont écrits dans `experiments/` (ignorés par Git, environ 4 Mo chacun).

Résultat du 14/12 : dérive (12:43–12:49) vs trafic sain → 9 colonnes sur 9 ; trafic sain vs trafic sain (témoin) → 0 sur 9.

Réparation : pas de redémarrage ni de rollback, la version n'est pas en cause. Prévenir l'équipe ML (réentraînement).
