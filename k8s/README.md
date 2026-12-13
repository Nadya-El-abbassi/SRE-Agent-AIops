# Déploiement Kubernetes du service

| Fichier | Rôle |
|---|---|
| `00-namespace.yaml` | namespace `sre-demo` |
| `01-deployment.yaml` | 2 Pods, sondes `/health` et `/ready`, limites CPU et mémoire, mise à jour progressive |
| `02-service.yaml` | adresse fixe `skypulse-api.sre-demo` (port 80 vers 8000) |

L'image vient de GHCR, publiée par le CD (tag = commit).

## Déployer (Minikube)

    minikube start
    kubectl apply -f k8s/
    kubectl rollout status deployment/skypulse-api -n sre-demo
    kubectl port-forward -n sre-demo svc/skypulse-api 8003:80

Puis http://127.0.0.1:8003/docs

## Commandes utiles

    kubectl get all -n sre-demo
    kubectl logs -n sre-demo deployment/skypulse-api --tail=20
    kubectl top pods -n sre-demo
    kubectl rollout history deployment/skypulse-api -n sre-demo
    kubectl rollout undo deployment/skypulse-api -n sre-demo
