# Générateur de trafic

`trafic.py` envoie des vols réalistes (6 routes, 4 compagnies) à `POST /predict` à un rythme constant.
Il tourne dans un **Job Kubernetes** : le script est monté depuis le ConfigMap `trafic-script`, avec l'image `python:3.14-slim`, donc aucun build n'est nécessaire.

| Variable | Défaut | Rôle |
|---|---|---|
| `URL` | `http://skypulse-api` | adresse du Service |
| `DUREE_S` | `300` | durée du test (s) |
| `RPS` | `8` | requêtes par seconde visées |

## Lancer

```powershell
kubectl create configmap trafic-script -n sre-demo --from-file=load-test/trafic.py --dry-run=client -o yaml | kubectl apply -f -
kubectl delete job trafic -n sre-demo --ignore-not-found
kubectl apply -f load-test/job-trafic.yaml
kubectl logs -f job/trafic -n sre-demo
```

Toutes les 30 s, le script écrit un bilan JSON des codes HTTP reçus, par exemple `{"200": 238}`.
Pendant une panne, des codes `500` (erreur serveur) ou `0` (service injoignable) apparaissent.
Le Job s'efface 10 min après la fin (`ttlSecondsAfterFinished`).
