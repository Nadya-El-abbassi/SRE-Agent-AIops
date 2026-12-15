# Déploiement Kubernetes du service

| Fichier | Rôle |
|---|---|
| `00-namespace.yaml` | namespace `sre-demo` |
| `01-deployment.yaml` | 2 Pods, sondes `/health` et `/ready`, limites CPU et mémoire, mise à jour progressive |
| `02-service.yaml` | adresse fixe `skypulse-api.sre-demo` (port 80 vers 8000) |

L'image vient de GHCR, publiée par la CI sur `main` (tag = SHA du commit).

## Déploiement continu (CD)

1. **CI** (`.github/workflows/ci.yml`) : lint, tests, puis image publiée sur GHCR.
2. **CD** (`.github/workflows/cd.yml`) : après une CI verte sur `main`, l'image est déployée dans un
   cluster de recette jetable (kind, dans le runner GitHub) avec ces manifestes, puis testée :
   `rollout status`, `/health`, `/ready`, `/predict`, `/metrics`, les 14 tests RBAC de l'agent et un `rollout undo`.
3. **Production (Minikube)** : le cluster du PC n'est pas joignable depuis GitHub (et ouvrir le PC à un
   runner serait un risque). Une fois le CD vert, on déploie la même image :

       .\k8s\deployer.ps1            # dernier commit de main
       .\k8s\deployer.ps1 <sha>      # un commit précis

   Le script fait `kubectl set image`, attend le `rollout status` et revient en arrière tout seul si les Pods ne deviennent pas prêts.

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

## RBAC de l'agent SRE

`03-rbac-agent.yaml` crée l'identité `sre-agent` (ServiceAccount), son rôle et le lien entre les deux, **uniquement dans `sre-demo`**.
Les droits suivent exactement le catalogue de l'agent (`agent/README.md`) : ni plus, ni moins.

| Autorisé | Pour |
|---|---|
| `pods`, `events` : get, list | `get pods`, `describe pod`, `get events` |
| `pods/log` : get | `logs` (et `--previous`) |
| `replicasets` : get, list | `rollout history`, `rollout undo` |
| `deployments` **skypulse-api** : get, patch | `rollout restart`, `rollout undo`, `set resources` |
| `deployments/scale` **skypulse-api** : get, patch | `scale` |

Refusé : suppression, création, `exec`, secrets, autre Deployment, autre namespace, ressources du cluster.
Le mode `--dry-run=server` de l'agent demande les mêmes droits que l'action réelle.

```powershell
kubectl apply -f k8s/03-rbac-agent.yaml
.\k8s\verifier-rbac-agent.ps1          # 14 tests kubectl auth can-i : 14/14 conformes
.\k8s\kubeconfig-agent.ps1             # crée agent.kubeconfig (jeton de 24 h, exclu de Git)
$env:KUBECONFIG = "$PWD\agent.kubeconfig"   # lancer l'agent avec cette identité
Remove-Item Env:KUBECONFIG                  # revenir à l'accès administrateur
```
