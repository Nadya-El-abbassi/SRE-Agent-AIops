# Agent SRE / AIOps

Agent de supervision du service d'inférence ML `skypulse` sur Kubernetes. Il collecte le contexte d'une alerte, diagnostique sa cause avec un LLM, puis suggère ou exécute une action autorisée selon le niveau d'autonomie choisi.

> **État actuel** : collecte réelle depuis Prometheus et Kubernetes, exécution contrôlée des actions, vérification du rétablissement et calcul des métriques d'incident sont opérationnels. Les alertes JSON permettent aussi de travailler sans cluster.

---

## 1. Chaîne de traitement

![Pipeline de traitement](screens/workflow.png)

| Nœud | Rôle |
|---|---|
| `recevoir_alerte` | Enregistre l'arrivée de l'alerte dans la chronologie. |
| `collecter_contexte` | Lit les métriques Prometheus et le contexte Kubernetes, ou utilise le JSON simulé. |
| `diagnostiquer` | Envoie l'alerte et son contexte au LLM, puis valide sa réponse avec Pydantic. |
| `decider` | Applique le niveau d'autonomie et la table de risque définie dans le code. |
| `attendre_validation` | Demande l'approbation d'un opérateur au terminal ; le refus est la valeur par défaut. |
| `executer` | Lance uniquement une action du catalogue, en dry-run par défaut. |
| `verifier` | En mode réel, attend deux lectures saines consécutives avant de confirmer le rétablissement. |
| `rapport` | Génère un rapport Markdown et ajoute une entrée au journal d'audit. |

## 2. Structure du dossier

```text
agent/
├── agent/
│   ├── state.py                 # état partagé entre les nœuds
│   ├── graph.py                 # assemblage LangGraph et branches
│   ├── nodes.py                 # collecte, diagnostic, décision, exécution, rapport
│   ├── llm.py                   # prompt Groq, validation Pydantic et plan B
│   ├── actions.py               # liste blanche des actions et risques
│   ├── executor.py              # lancement contrôlé de kubectl
│   ├── prometheus_client.py     # alertes et métriques Prometheus
│   ├── kube_client.py           # lecture des pods, événements, logs et historique
│   ├── incidents.py             # corrélation avec experiments/incidents.csv
│   ├── verification.py          # vérification du retour à la normale
│   ├── metrics.py               # MTTD, prise en charge et MTTR
│   ├── reporting.py             # rapports Markdown
│   └── audit.py                 # journal d'audit append-only
├── fake_alerts/                 # scénarios sans cluster, dont data_drift.json
├── audit/                       # audit.jsonl, ignoré par Git
├── reports/                     # rapports Markdown générés
├── dashboard.py                 # tableau de bord Streamlit
├── main.py                      # modes fichier, prometheus et surveiller
├── .env.example                 # modèle de configuration sans secret
└── requirements.txt
```

Le graphe LangGraph partage un `AgentState` entre les nœuds. Après le diagnostic, il suggère, attend une validation ou exécute une action selon la décision calculée.

## 3. Diagnostic par LLM

- **Fournisseur** : Groq ; modèle configurable avec `GROQ_MODEL`.
- **Entrée** : alerte et contexte en JSON.
- **Sortie** : objet JSON strict validé par Pydantic, avec cause, confiance, action et risque.
- **Plan B** : en l'absence de clé, en cas d'échec API ou de réponse invalide, l'agent propose `aucune` et n'agit pas.
- **Règles métier** : DataDrift conduit à ne pas redémarrer le service et à conseiller un rapport Evidently ; un OOMKilled après une nouvelle révision suggère un rollback, sinon un ajustement des ressources.

Le prompt demande au modèle de s'appuyer uniquement sur les éléments fournis et de réduire sa confiance lorsque la collecte est partielle ou ambiguë. Le risque final est imposé par le catalogue, pas par le LLM.

## 4. Actions et garde-fous

| Action | Effet | Risque | Dry-run |
|---|---|---|---|
| `scale` | Passe le déploiement à trois réplicas. | faible | `kubectl scale` avec `--dry-run=server` |
| `rollout_restart` | Redémarre le déploiement. | faible | Patch serveur équivalent, pas la commande de redémarrage elle-même. |
| `rollback` | Revient à la révision précédente. | moyen | `kubectl rollout undo` avec `--dry-run=server` |
| `patch_resources` | Augmente la limite mémoire à 1 GiB. | moyen | `kubectl set resources` avec `--dry-run=server` |

Garde-fous :

- Liste blanche : seule une action du catalogue peut être lancée.
- Le dry-run serveur est le mode par défaut.
- Le mode réel demande `--reel` et une approbation humaine pour les actions qui l'exigent.
- L'exécution automatique est limitée aux actions à faible risque et à une confiance d'au moins `0.80`.
- Le rôle Kubernetes `sre-agent` restreint les ressources, les verbes et le namespace accessibles.
- Chaque traitement est ajouté au journal d'audit.

## 5. Niveaux d'autonomie

1. `suggestion` : affiche une recommandation sans exécuter d'action.
2. `validation` : demande l'approbation de l'opérateur.
3. `automatique` : exécute seulement une action à faible risque avec une confiance suffisante.

`aucune` conduit toujours à une suggestion, sans commande Kubernetes.

## 6. Audit et métriques

`audit/audit.jsonl` reçoit une ligne JSON par incident. Les entrées comprennent notamment l'alerte, le diagnostic, la décision, la validation, l'action, le mode d'exécution, le scénario d'injection et les métriques.

Les rapports sont écrits dans `reports/`. Les temps sont définis ainsi :

- **MTTD** : injection de la panne → première détection Prometheus (`activeAt`, début de l'état pending).
- **Prise en charge** : `activeAt` → lancement de l'agent. Cette durée inclut le délai `for` de la règle Prometheus.
- **MTTR réel** : injection de la panne → retour à la normale confirmé.

Le temps de rétablissement réel est confirmé par deux lectures saines successives, espacées de 15 secondes, avec une limite de dix minutes. Les seuils sont 5 % pour le taux 5xx et 500 ms pour le p95. Pour les alertes de pods, les pods doivent être prêts et les redémarrages ne doivent pas augmenter.

Les injections horodatées par `chaos/injecter.py` sont corrélées à `experiments/incidents.csv`. Les réparations réelles réussies par l'agent y sont également ajoutées.

## 7. Alertes simulées

| Fichier | Scénario | Réponse attendue |
|---|---|---|
| `fake_alerts/high_error_rate.json` | Erreurs 5xx après un déploiement | `rollback` |
| `fake_alerts/high_latency.json` | Saturation CPU | `scale` |
| `fake_alerts/oomkilled.json` | Limite mémoire atteinte | `patch_resources`, sauf nouvelle révision récente |
| `fake_alerts/data_drift.json` | Dérive des données d'entrée | `aucune` et conseil Evidently/équipe ML |

## 8. Installation et utilisation

Dans PowerShell :

```powershell
cd agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Renseigne `GROQ_API_KEY` dans `.env`. Ne committe jamais `.env` ni `agent.kubeconfig`.

Variables facultatives : `GROQ_MODEL`, `PROMETHEUS_URL`, `SRE_NAMESPACE`, `SRE_DEPLOYMENT`, `SRE_CONTAINER`, `SRE_SELECTOR` et `SRE_VERIF_TIMEOUT` (délai de vérification, 600 secondes par défaut).

Exemples depuis `agent/` :

```powershell
python main.py fake_alerts/high_latency.json automatique
python main.py fake_alerts/data_drift.json validation
python main.py prometheus validation                 # dry-run par défaut
python main.py prometheus validation --reel          # exécution réelle après approbation
python main.py surveiller validation --reel           # surveillance toutes les 15 s
```

Pour les alertes réelles, laisse Prometheus accessible, par exemple avec un port-forward dans un terminal séparé :

```powershell
kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090:9090
```

### Utiliser l'identité RBAC de l'agent

Depuis la racine du dépôt, avec le kubeconfig administrateur :

```powershell
kubectl apply -f k8s/03-rbac-agent.yaml
.\k8s\verifier-rbac-agent.ps1
.\k8s\kubeconfig-agent.ps1
```

Le dernier script crée `agent.kubeconfig` avec un jeton valable 24 heures. Dans le terminal dédié à l'agent :

```powershell
$env:KUBECONFIG = (Resolve-Path ..\agent.kubeconfig).Path
cd agent
.\.venv\Scripts\Activate.ps1
python main.py prometheus validation
```

Garde un terminal administrateur séparé pour appliquer les manifests et exécuter les scripts de chaos ; le compte `sre-agent` ne possède pas ces droits.

## 9. Limites actuelles

- La validation humaine se fait au terminal, pas dans le tableau de bord.
- Le mode surveillance traite une alerte à la fois et la déduplique par nom et `fired_at`.
- Le dry-run de `rollout_restart` valide un patch équivalent, pas la commande de redémarrage elle-même.
- Le MTTD dépend d'abord des fenêtres et délais `for` configurés dans Prometheus.
- Le LLM peut se tromper ; les contrôles de risque, l'approbation et le RBAC limitent l'effet d'une erreur.
- Les essais ont été réalisés sur Minikube et des pannes injectées ; ils ne remplacent pas une validation en production.

## 10. Dépendances avec la plateforme

La partie plateforme fournit Kubernetes, Prometheus, les règles d'alerte, les métriques du service, Loki et le compte de service. Le rôle `sre-agent` est limité à `sre-demo` : il peut lire les pods, événements, logs et ReplicaSets, et modifier le seul déploiement `skypulse-api` ainsi que son sous-ressource `scale`. Il ne peut ni supprimer de pods, ni gérer les secrets, ni agir dans un autre namespace ou au niveau du cluster.

Le script `k8s/verifier-rbac-agent.ps1` vérifie les droits attendus et interdits. Le kubeconfig dédié est local, ignoré par Git, et son jeton expire après 24 heures.
