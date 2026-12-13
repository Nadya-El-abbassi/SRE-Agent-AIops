# Supervision du service

| Fichier | Rôle |
|---|---|
| `values-kube-prometheus-stack.yaml` | réglages de Prometheus, Alertmanager et Grafana (évaluation toutes les 15 s) |
| `servicemonitor-skypulse.yaml` | Prometheus lit `/metrics` sur le Service `skypulse-api` toutes les 15 s |
| `alertes-skypulse.yaml` | 4 règles d'alerte du service |

## Installer (Minikube)

    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
    helm repo update
    kubectl create namespace monitoring
    helm upgrade --install kps prometheus-community/kube-prometheus-stack --version 96.2.1 -n monitoring -f monitoring/values-kube-prometheus-stack.yaml --wait --timeout 15m
    kubectl apply -f monitoring/servicemonitor-skypulse.yaml -f monitoring/alertes-skypulse.yaml

## Ouvrir les interfaces (un terminal par commande)

    kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090:9090
    kubectl port-forward -n monitoring svc/kps-grafana 3000:80

Prometheus : http://127.0.0.1:9090 (pages Targets et Alerts). Grafana : http://127.0.0.1:3000 (admin / admin).

## Alertes

| Alerte | Condition | Gravité |
|---|---|---|
| HighErrorRate | plus de 5 % de réponses 5xx (hors sondes) pendant 1 min | critical |
| HighLatencyP95 | p95 de /predict au-dessus de 500 ms pendant 1 min | warning |
| PodRestarting | au moins un redémarrage en 5 min | warning |
| PodOOMKilled | arrêt récent dû à un manque de mémoire | critical |

## Tableau de bord Grafana

`dashboard-skypulse.yaml` : ConfigMap avec l'étiquette `grafana_dashboard: "1"`, chargé automatiquement par Grafana (dashboard as code).

    kubectl apply -f monitoring/dashboard-skypulse.yaml

11 panneaux : Pods prêts, taux d'erreurs 5xx, latence p95, alertes actives, requêtes par route, mémoire et CPU par Pod (limite 512 Mi), redémarrages, historique des alertes, part des vols prédits en retard.

## Logs : Loki + Alloy

| Composant | Rôle |
|---|---|
| Loki (chart `grafana/loki` 7.7.0, mode single binary) | stocke les logs, indexés par étiquettes |
| Alloy (chart `grafana/alloy` 1.16.1) | lit les logs des Pods de `sre-demo`, ajoute les étiquettes `namespace`, `pod`, `app`, `container`, `niveau` et les envoie à Loki |
| `datasource-loki.yaml` | ajoute Loki dans Grafana (sidecar, étiquette `grafana_datasource: "1"`) |

### Installation

```powershell
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update
helm upgrade --install loki grafana/loki -n monitoring -f monitoring/values-loki.yaml --version 7.7.0 --wait --timeout 15m
helm upgrade --install alloy grafana/alloy -n monitoring -f monitoring/values-alloy.yaml --version 1.16.1 --wait --timeout 10m
kubectl apply -f monitoring/datasource-loki.yaml
```

Vérification : `kubectl logs -n monitoring deploy/alloy` doit afficher `tailer running` pour chaque Pod `skypulse-api`.

### Requêtes LogQL utiles (Grafana > Explore > Loki)

| Besoin | Requête |
|---|---|
| Tous les logs du service | `{namespace="sre-demo"}` |
| Les prédictions | `{app="skypulse-api"} \| json \| path="/predict"` |
| Les erreurs HTTP | `{app="skypulse-api"} \| json \| status >= 400` |
| Requêtes par minute et par code | `sum by (status) (count_over_time({app="skypulse-api"} \| json \| path!~"/health\|/ready\|/metrics" [1m]))` |

Les routes inconnues sont journalisées avec `path="inconnu"` pour éviter l'explosion de cardinalité.
