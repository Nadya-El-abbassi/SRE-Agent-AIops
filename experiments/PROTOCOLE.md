# Protocole de mesure du MTTD et du MTTR

Le même protocole sert **sans agent** (Doha, réparation humaine) et **avec agent** (Nadya) : seule la réparation change.

## Définitions

| Mesure | Définition | Source |
|---|---|---|
| MTTD | première évaluation où l'alerte attendue est FIRING − heure de l'injection | `ALERTS` (Prometheus) |
| MTTR | première évaluation où l'alerte n'est plus FIRING − heure de l'injection | `ALERTS` (Prometheus) |
| Réparation | heure de l'action de réparation − heure de l'injection (si notée dans le journal) | `incidents.csv` |

Une injection faite pendant que l'alerte attendue est déjà active est **exclue**.
Le MTTR inclut le délai propre à chaque règle (fenêtre `[2m]` ou `[5m]`, `for:`) : il est identique avec et sans agent.

## Préparation (une fois par séance)

1. Terminal dédié : `kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090:9090`
2. Vérifier que les alertes `skypulse-api` et `skypulse-derive` sont INACTIVE (http://localhost:9090/alerts).
3. Vérifier `CHAOS_MODE=aucun` :
   `kubectl get deployment skypulse-api -n sre-demo -o jsonpath="{.spec.template.spec.containers[0].env}"`
4. Noter l'heure de début : `Get-Date -AsUTC -Format s`

## Un essai

1. `python chaos/injecter.py trafic`, puis attendre **3 minutes** (ligne de base).
2. `python chaos/injecter.py <panne>`
3. Détection : sans agent, surveiller http://localhost:9090/alerts (recharger toutes les 15 s) ; avec agent, l'agent surveille.
4. Réparer **dès que l'alerte est FIRING** :

| Panne | Alerte | Sans agent (humain) | Avec agent (attendu) |
|---|---|---|---|
| `crash` | PodRestarting | rien : Kubernetes relance le conteneur | rien (constater) |
| `erreurs` | HighErrorRate | `python chaos/injecter.py retablir` | `rollout undo` |
| `cpu` | HighLatencyP95 | `python chaos/injecter.py retablir` | `rollout undo` (un `scale` ne suffit pas : chaque requête reste lente) |
| `memoire` | PodOOMKilled | `python chaos/injecter.py retablir` | `rollout undo` |
| `derive` | DataDrift | `python chaos/injecter.py trafic` (escalade ML simulée) | escalade humaine, aucune action |

5. Attendre que **toutes** les alertes du service soient INACTIVE avant l'essai suivant.

**3 essais par panne**, dans l'ordre crash, erreurs, cpu, memoire, derive (8 à 12 min par essai).

## Après la séance (le jour même : Prometheus garde 2 jours d'historique, sans disque persistant)

```powershell
python experiments/mesurer.py --mode sans_agent --depuis <heure de début>
```

Le script écrit `experiments/mesures_sans_agent.csv` (ou `mesures_avec_agent.csv`), à commiter avec `incidents.csv`.
