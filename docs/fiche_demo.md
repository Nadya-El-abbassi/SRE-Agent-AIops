# Fiche de démonstration : Agent SRE / AIOps

Démo en direct de 5 minutes, puis questions. Plan B : la vidéo `docs/demo_skypulse_ops.mp4` (2 min 10).

## 1. Préparation (15 min avant)

Dans 4 terminaux PowerShell, depuis la racine du dépôt :

```powershell
# 1. Cluster
minikube start
kubectl get pods -n sre-demo                       # 2 Pods Running
kubectl get pods -n monitoring                     # tout doit être Running

# 2. Prometheus (laisser tourner)
while ($true) { kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090:9090; Start-Sleep 2 }

# 3. Grafana (laisser tourner)
while ($true) { kubectl port-forward -n monitoring svc/kps-grafana 3000:80; Start-Sleep 2 }

# 4. Interface
streamlit run interface/app.py
```

Puis, dans l'interface :

1. Onglet **Alertes** : les 5 règles sont `INACTIVE`.
2. Onglet **Pannes** : clic sur **Relancer le trafic normal**, puis attendre **3 minutes** (ligne de base).
3. Onglet **Supervision** : la latence p95 est sous la ligne de seuil.

Si un port est déjà pris : `Get-NetTCPConnection -LocalPort 9090 | ForEach-Object { Stop-Process -Id $_.OwningProcess }`.

## 2. Déroulé (5 min)

| Temps | Qui | Écran | À dire |
|---|---|---|---|
| 0:00 | Doha | Accueil | Le service SkyPulse prédit les retards de vols ; il tourne sur Kubernetes, supervisé par Prometheus, Grafana et Loki. |
| 0:40 | Doha | Pannes | 5 pannes contrôlées, un clic lance `chaos/injecter.py` et note l'heure dans le journal. Une seule panne à la fois. |
| 0:50 | Doha | Pannes → **CPU** | On injecte une saturation CPU : 0,6 s de calcul inutile par requête. |
| 1:10 | Doha | Supervision | La latence p95 monte au-dessus de 500 ms. |
| 1:50 | Doha | Alertes | `HighLatencyP95` passe en PENDING, puis FIRING après 1 min : c'est le MTTD (≈ 2 min). |
| 2:30 | Nadya | Terminal agent | L'agent lit l'alerte, collecte le contexte, le LLM propose une action avec un niveau de confiance ; en mode validation, il attend notre accord. |
| 3:30 | Nadya | Terminal agent | Rapport d'incident généré et ligne d'audit. Dry-run par défaut, droits RBAC minimaux. |
| 4:00 | Doha | Pannes → **Rétablir** | Réparation, puis retour à `INACTIVE` et latence normale. |
| 4:30 | Doha | Incidents | Résultats sans agent : MTTD 20 à 220 s, MTTR 248 à 745 s, dont 24 à 284 s de réaction humaine : c'est ce que l'agent réduit. |

Commande de l'agent (terminal de Nadya, avec son kubeconfig) :

```powershell
$env:KUBECONFIG = (Resolve-Path agent.kubeconfig).Path
cd agent; python main.py prometheus validation
```

Après la démo : `Remove-Item Env:KUBECONFIG`.

## 3. Si quelque chose ne marche pas

| Problème | Réaction |
|---|---|
| Interface : « connection error » | Le tunnel 9090 est tombé : la boucle `while` le relance en 2 s. |
| Boutons Injecter grisés | Une panne est déjà active (Rétablir) ou le trafic est arrêté (Relancer le trafic). |
| L'alerte ne monte pas | Vérifier le trafic dans Supervision ; attendre la fin de la fenêtre de 2 min. |
| Groq indisponible | Le plan B de l'agent propose « aucune » : le montrer, c'est un garde-fou. |
| Rien ne marche | Lancer la vidéo `docs/demo_skypulse_ops.mp4`. |

## 4. Questions probables

**Pourquoi l'agent ne réduit-il pas le MTTD ?**
Le MTTD dépend des règles Prometheus : la fenêtre (2 ou 5 min) et la durée `for` (1 ou 2 min) évitent les fausses alertes. L'agent agit après l'alerte : il réduit la réaction humaine (24 à 284 s sans agent).

**Pourquoi un catalogue fermé d'actions ?**
Le LLM ne génère jamais de commande : il choisit une action dans une liste blanche, et le code construit la commande. Le risque est fixé par le catalogue, pas par le modèle (OWASP, « excessive agency »).

**Que se passe-t-il si le LLM se trompe ?**
Quatre barrières : action prise uniquement dans le catalogue, dry-run par défaut, validation humaine pour les risques moyens, et RBAC qui refuse tout le reste (14 tests, dont `delete pod` et `get secrets` refusés).

**Quand l'agent agit-il seul ?**
En mode automatique, seulement si l'action est à risque faible (scale, restart) et la confiance ≥ 0,80. Sinon il demande une validation.

**Comment mesurez-vous le MTTD et le MTTR ?**
`experiments/mesurer.py` croise le journal horodaté des injections avec la série `ALERTS` de Prometheus (pas de 5 s, précision ≈ ±15 s). MTTD : injection → FIRING. MTTR : injection → alerte éteinte. Les essais hors protocole sont exclus, avec la raison écrite.

**Pourquoi le MTTR du crash est-il de 305 s alors qu'il n'y a pas de coupure ?**
Le second réplica continue de servir. Les 305 s viennent de la fenêtre de 5 min de la règle PodRestarting.

**Comment détectez-vous la dérive des données ?**
En ligne : la distance moyenne des vols reçus dépasse 1 450 miles (moyenne d'entraînement + 1 écart-type). Hors ligne : Evidently compare les entrées lues dans Loki aux données d'entraînement : 9 variables sur 9 en dérive, et 0 sur 9 pour le témoin sain.

**Pourquoi ne pas redémarrer le service en cas de dérive ?**
La panne est dans les données, pas dans le service : un redémarrage ou un rollback ne change rien. L'agent escalade à l'équipe ML (annotation `action_suggeree` de la règle).

**Comment se fait le déploiement ?**
CI : lint, tests, image publiée sur GHCR (tag = SHA du commit). CD : déploiement dans un cluster jetable (kind) avec les mêmes manifestes, tests de fumée, tests RBAC et rollback. Puis `k8s/deployer.ps1` sur Minikube.

**Quelles sont les limites ?**
Minikube à un nœud, une seule opératrice, 1 à 2 essais par panne : des ordres de grandeur, pas une étude statistique. Le diagnostic du LLM reste probabiliste.

**Qui a fait quoi ?**
Doha : service, CI/CD, Kubernetes, supervision, pannes et dérive, RBAC, mesures sans agent, interface. Nadya : agent (LangGraph, LLM, actions, garde-fous, audit, rapports), mesures avec agent. Chaque bloc a sa branche et sa Pull Request relue par l'autre.
