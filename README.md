# SRE Agent AIOps

Agent IA de supervision qui surveille un service d'inférence ML sur Kubernetes,
diagnostique les incidents et propose ou applique une remédiation.

**Équipe** : Doha Khiar (service, CI/CD, Kubernetes, supervision, pannes, RBAC, mesures sans agent, interface) ·
Nadya El abbassi (agent SRE : LangGraph, LLM, actions, garde-fous, audit, mesures avec agent).
Module Cloud & IA, Pr. AMEKSA, 3ACI, 2026.

## Livrables

| Livrable | Où |
|---|---|
| Rapport final (PDF, Word) | [`docs/rapport_final_agent_sre.pdf`](docs/rapport_final_agent_sre.pdf) |
| Vidéo de démonstration | [`docs/demo_skypulse_ops.mp4`](docs/demo_skypulse_ops.mp4), [`docs/demo_utilisation_interface.mp4`](docs/demo_utilisation_interface.mp4) |
| Fiche de démo et questions | [`docs/fiche_demo.md`](docs/fiche_demo.md) |
| Service d'inférence instrumenté | [`service/`](service/) |
| CI / CD | [`.github/workflows/`](.github/workflows/) |
| Kubernetes et RBAC de l'agent | [`k8s/`](k8s/) |
| Supervision (Prometheus, Grafana, Loki) | [`monitoring/`](monitoring/) |
| Injection de pannes et dérive | [`chaos/`](chaos/), [`load-test/`](load-test/), [`drift/`](drift/) |
| Agent SRE | [`agent/`](agent/) |
| Interface SkyPulse Ops | [`interface/`](interface/) |
| Mesures MTTD / MTTR | [`experiments/`](experiments/) |

## Résultats sans agent (référence)

| Panne | MTTD moyen | Réaction humaine | MTTR moyen |
|---|---|---|---|
| crash | 20 s | (auto) | 305 s |
| erreurs | 105 s | 24 s | 248 s |
| cpu | 120 s | 137 s | 360 s |
| memoire | 95 s | 177 s | 305 s |
| derive | 220 s | 284 s | 745 s |

7 essais valides du 13 au 15/12/2026, calculés par `experiments/mesurer.py` à partir de la série `ALERTS` de Prometheus.

## Démarrage rapide

```powershell
minikube start
kubectl apply -f k8s/                       # service + RBAC de l'agent
# supervision : voir monitoring/README.md (Helm)
kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090:9090
streamlit run interface/app.py              # interface SkyPulse Ops
python -m venv agent\.venv; agent\.venv\Scripts\python -m pip install -r agent\requirements.txt
```

## 1. Contexte : SRE et AIOps

Cette partie présente le métier de SRE, ses concepts clés, puis l'évolution
vers l'IA agentique, qui est le cœur de notre projet.

### 1.1 Que fait concrètement un ingénieur SRE ?

<p align="center">
  <img src="docs/images/01-sre-metier.png" alt="Le métier d'ingénieur SRE" width="700">
  <br>
  <em>Figure 1 : Les activités d'un ingénieur SRE</em>
</p>

Le **SRE (Site Reliability Engineering)** applique les méthodes du génie
logiciel à l'exploitation des systèmes, afin de garantir des services
fiables, disponibles et performants. Cette approche est née chez Google.

Lors d'un incident, le travail est largement manuel : lire les métriques,
fouiller les logs, formuler une hypothèse, agir. C'est cette charge que notre agent cherche à réduire.

### 1.2 Les concepts fondamentaux du SRE

<p align="center">
  <img src="docs/images/02-sre-concepts.png" alt="Concepts fondamentaux du SRE" width="700">
  <br>
  <em>Figure 2 : SLI, SLO, MTTD, MTTR et cycle de vie d'un incident</em>
</p>

| Concept | Définition |
|---|---|
| **SLI** | Indicateur mesuré (ex. latence p95, taux d'erreur) |
| **SLO** | Objectif visé sur un SLI (ex. 99 % des requêtes sous 200 ms) |
| **SLA** | Engagement contractuel envers le client |
| **Error budget** | Marge d'erreur tolérée avant de geler les nouveautés |
| **MTTD** | Temps moyen de **détection** d'un incident |
| **MTTR** | Temps moyen de **résolution** d'un incident |

Un incident suit toujours le même cycle : **détection → diagnostic →
remédiation → vérification → post-mortem**. Il s'appuie sur les trois
piliers de l'observabilité : **métriques, logs et traces** (auxquels
s'ajoutent les événements Kubernetes).

> **MTTD et MTTR sont les deux indicateurs que nous mesurons dans ce projet.**

### 1.3 De l'IA classique à l'IA agentique en SRE

<p align="center">
  <img src="docs/images/03-ia-classique-agentique.png" alt="SRE classique, assisté par IA, agentique" width="700">
  <br>
  <em>Figure 3 : Du SRE classique au SRE agentique</em>
</p>



L'autonomie de l'agent apporte de nouveaux risques (erreurs du LLM, actions
destructrices). Nous les encadrons par quatre garde-fous obligatoires :
**dry-run, validation humaine, permissions minimales (RBAC) et journal d'audit**.

**En résumé :** l'approche agentique promet de réduire le MTTD et le MTTR,
à condition d'encadrer l'autonomie de l'agent.

---

## 2. État de l'art

### 2.1 Détection d'anomalies et AIOps

Les systèmes AIOps exploitent les métriques, journaux et événements produits par les services pour repérer des comportements anormaux et aider à localiser les incidents. Pour les séries temporelles, les approches vont des seuils et méthodes statistiques aux méthodes supervisées, semi-supervisées et non supervisées. Les approches multivariées peuvent aussi exploiter les relations entre plusieurs métriques. Le choix dépend du bruit, de la saisonnalité, de la disponibilité des incidents étiquetés et du coût des faux positifs ([survey sur la détection d'anomalies temporelles en AIOps](https://arxiv.org/abs/2308.00393)).

### 2.2 Agents LLM pour les opérations

Les systèmes traditionnels automatisent souvent des tâches séparées, comme la détection, la corrélation ou la localisation d'une cause. Les agents fondés sur des LLM visent à enchaîner la collecte du contexte, l'analyse et la proposition d'une action. AIOpsLab illustre cette évolution : son banc d'essai déploie des microservices, injecte des pannes, produit de la télémétrie et permet d'évaluer des agents sur le cycle d'incident ([Chen et al., AIOpsLab](https://www.microsoft.com/en-us/research/uploads/prod/2024/10/arxiv_AIOpsLab.pdf)).

### 2.3 Risques et contrôles

Cette autonomie présente toutefois un risque opérationnel. Un LLM peut produire une explication erronée ou choisir un outil inadapté ; si l'agent détient trop de permissions ou peut agir sans contrôle, une erreur de diagnostic peut modifier la disponibilité du service. OWASP classe notamment l'autonomie, les outils et les permissions excessifs parmi les causes d'« excessive agency » ([OWASP GenAI Security Project](https://genai.owasp.org/llm2026/llm032026-excessive-agency/)). Le projet adopte donc une autonomie progressive, une approbation humaine pour les actions à risque et des permissions Kubernetes minimales.

## 3. Architecture de l'agent

L'agent surveille le service d'inférence `skypulse` sur Kubernetes. Prometheus fournit les alertes et les métriques ; le client Kubernetes collecte l'état des pods, les événements, les journaux et l'historique des ReplicaSets. Un graphe LangGraph orchestre huit étapes : réception de l'alerte, collecte du contexte, diagnostic, décision, validation éventuelle, exécution, vérification du rétablissement et rapport.

Le diagnostic est produit par un LLM Groq à partir d'un contexte structuré. La réponse est validée par Pydantic avant d'être transmise au nœud de décision. L'agent accepte une alerte JSON de démonstration, traite les alertes actuellement actives dans Prometheus, ou surveille Prometheus en continu. Le journal d'audit et les rapports Markdown conservent les décisions et résultats.

## 4. Garde-fous opérationnels

Les garde-fous combinent plusieurs contrôles indépendants :

- **Catalogue fermé** : le modèle choisit une action connue ; le code construit la commande Kubernetes autorisée.
- **Risque déterministe** : le niveau de risque est imposé par le catalogue, indépendamment de la réponse du modèle.
- **Dry-run par défaut** : les changements peuvent être prévisualisés côté serveur sans modifier le cluster.
- **Validation humaine** : les actions à risque moyen ou élevé demandent un accord explicite ; le refus est le comportement par défaut.
- **Permissions minimales** : le compte `sre-agent` est limité au namespace `sre-demo` et au déploiement autorisé ; il ne peut pas supprimer de pods ou de ressources.
- **Vérification et audit** : en mode réel, le système attend deux lectures saines consécutives et écrit les décisions dans un journal append-only.

Cette conception rejoint les recommandations de sécurité des agents : réduire les fonctions, les permissions et l'autonomie à ce qui est nécessaire ([OWASP, Excessive Agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/)).

## 5. Diagnostic et stratégie de remédiation

Le modèle reçoit les signaux collectés et retourne une cause probable, un niveau de confiance, une action parmi le catalogue et une justification. Les règles du prompt relient les symptômes aux scénarios testés : erreurs 5xx après une révision, latence, redémarrages de pods, dépassement mémoire et dérive des données. Lorsque les données sont insuffisantes, ou lorsqu'une dérive relève de l'équipe ML, l'agent peut recommander de ne pas modifier le cluster.

Le LLM ne décide pas seul de l'exécution : le nœud de décision applique le niveau d'autonomie, la confiance minimale et le risque codé ; l'exécuteur contrôle encore la commande. Cette séparation est importante, car une réponse fluide du modèle ne constitue pas une preuve de cause racine. En exploitation, un agent doit pouvoir escalader une situation inconnue à un humain ; Google décrit aussi des niveaux d'autonomie où les actions critiques restent soumises à une approbation SRE ([Google, AI engineering for reliable operations](https://sre.google/resources/practices-and-processes/ai-engineering-reliable-operations/)).

## 6. Évaluation et mesures

Les essais utilisent des scénarios de panne injectés dans un cluster Minikube et des alertes Prometheus. Le MTTD est calculé entre l'injection et la première évaluation où l'alerte attendue est active ; le MTTR va de l'injection au retour confirmé sous les seuils de service. Le même historique Prometheus et le même protocole sont utilisés avec et sans agent afin de rendre la comparaison cohérente. Le script `experiments/mesurer.py` calcule les mesures de référence ; `experiments/resultats_agent.py` résume les traitements consignés dans le journal d'audit.

Les essais non conformes au protocole (alerte déjà active, pannes superposées, trafic absent) sont exclus avec leur raison écrite (`--exclure`). Les résultats retenus sont :

| Scénario | Sans agent (opératrice) | Avec agent | Action de l'agent |
|---|---|---|---|
| Erreurs 5xx (mauvaise version) | MTTD 105 s · réparation 129 s · MTTR 248 s | réparation 124 s après le début du trafic (essai du 15/12, 10:45) | rollback réel, action correcte |
| CPU / latence | MTTD 120 s · réparation 257 s · MTTR 360 s | diagnostic et proposition en mode validation | rollback si régression de version, sinon scale |
| Mémoire / OOMKilled | MTTD 95 s · réparation 272 s · MTTR 305 s | proposition testée sur alerte simulée | patch_resources (limite 1 Gi) ou rollback |
| Redémarrage de Pod | MTTD 20 s · MTTR 305 s (auto-réparation Kubernetes) | aucune action nécessaire | « aucune » : Kubernetes relance le Pod |
| Dérive des données | MTTD 220 s · MTTR 745 s | escalade à l'équipe ML, sans action sur le cluster | « aucune » + rapport Evidently |

Sur la panne « erreurs », l'agent égale l'opératrice attentive (124 s contre 129 s) avec l'action correcte. Le détail des essais, la méthode et la discussion sont dans le [rapport final](docs/rapport_final_agent_sre.pdf) (chapitres 12 et 13).

Le MTTD dépend principalement des fenêtres et délais configurés dans Prometheus ; le bénéfice attendu de l'agent porte surtout sur le diagnostic, la décision et le délai de remédiation après déclenchement de l'alerte.

## 7. Discussion et limites

- Les incidents sont connus et injectés dans un environnement Minikube de démonstration ; ces résultats ne prouvent pas le comportement en production.
- Les règles Prometheus déterminent une partie importante du MTTD et peuvent retarder le déclenchement pour éviter les alertes transitoires.
- Le diagnostic LLM reste probabiliste. Des données manquantes ou contradictoires peuvent produire une cause incertaine ou une action inadaptée.
- L'approbation humaine ajoute un délai, mais permet de conserver le contrôle des opérations sensibles.
- Le protocole de mesure doit exclure les essais où l'alerte était déjà active ou où plusieurs pannes se chevauchaient.
- Le modèle dépend d'un service externe et de la disponibilité de sa version ; le plan de secours de l'agent doit rester conservateur.

La gestion d'incident SRE repose aussi sur des rôles clairs, un partage de contexte et une prise en charge structurée, pas uniquement sur une action automatique ([Google SRE, Being on-call](https://sre.google/sre-book/being-on-call/)).

## 8. Conclusion

Ce projet montre qu'un agent LLM peut relier alertes, métriques et contexte Kubernetes pour proposer une remédiation encadrée. Il met également en évidence que l'automatisation seule ne suffit pas : les commandes doivent être limitées, les changements risqués validés et le retour à la normale vérifié. La conclusion quantitative sur une réduction du MTTR devra s'appuyer sur le tableau final comparant les mêmes scénarios avec et sans agent ; le MTTD, lui, reflète d'abord les règles de détection Prometheus.

