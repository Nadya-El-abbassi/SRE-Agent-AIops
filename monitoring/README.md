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
