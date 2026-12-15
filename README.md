# SRE Agent AIOps

Agent IA de supervision qui surveille un service d'inférence ML sur Kubernetes,
diagnostique les incidents et propose ou applique une remédiation.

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

### 2.1 DÃ©tection d'anomalies et AIOps

Les systÃ¨mes AIOps exploitent les mÃ©triques, journaux et Ã©vÃ©nements produits par les services pour repÃ©rer des comportements anormaux et aider Ã  localiser les incidents. Pour les sÃ©ries temporelles, les approches vont des seuils et mÃ©thodes statistiques aux mÃ©thodes supervisÃ©es, semi-supervisÃ©es et non supervisÃ©es. Les approches multivariÃ©es peuvent aussi exploiter les relations entre plusieurs mÃ©triques. Le choix dÃ©pend du bruit, de la saisonnalitÃ©, de la disponibilitÃ© des incidents Ã©tiquetÃ©s et du coÃ»t des faux positifs ([survey sur la dÃ©tection d'anomalies temporelles en AIOps](https://arxiv.org/abs/2308.00393)).

### 2.2 Agents LLM pour les opÃ©rations

Les systÃ¨mes traditionnels automatisent souvent des tÃ¢ches sÃ©parÃ©es, comme la dÃ©tection, la corrÃ©lation ou la localisation d'une cause. Les agents fondÃ©s sur des LLM visent Ã  enchaÃ®ner la collecte du contexte, l'analyse et la proposition d'une action. AIOpsLab illustre cette Ã©volution : son banc d'essai dÃ©ploie des microservices, injecte des pannes, produit de la tÃ©lÃ©mÃ©trie et permet d'Ã©valuer des agents sur le cycle d'incident ([Chen et al., AIOpsLab](https://www.microsoft.com/en-us/research/uploads/prod/2024/10/arxiv_AIOpsLab.pdf)).

### 2.3 Risques et contrÃ´les

Cette autonomie prÃ©sente toutefois un risque opÃ©rationnel. Un LLM peut produire une explication erronÃ©e ou choisir un outil inadaptÃ© ; si l'agent dÃ©tient trop de permissions ou peut agir sans contrÃ´le, une erreur de diagnostic peut modifier la disponibilitÃ© du service. OWASP classe notamment l'autonomie, les outils et les permissions excessifs parmi les causes d'Â« excessive agency Â» ([OWASP GenAI Security Project](https://genai.owasp.org/llm2026/llm032026-excessive-agency/)). Le projet adopte donc une autonomie progressive, une approbation humaine pour les actions Ã  risque et des permissions Kubernetes minimales.

## 3. Architecture de l'agent

L'agent surveille le service d'infÃ©rence `skypulse` sur Kubernetes. Prometheus fournit les alertes et les mÃ©triques ; le client Kubernetes collecte l'Ã©tat des pods, les Ã©vÃ©nements, les journaux et l'historique des ReplicaSets. Un graphe LangGraph orchestre huit Ã©tapes : rÃ©ception de l'alerte, collecte du contexte, diagnostic, dÃ©cision, validation Ã©ventuelle, exÃ©cution, vÃ©rification du rÃ©tablissement et rapport.

Le diagnostic est produit par un LLM Groq Ã  partir d'un contexte structurÃ©. La rÃ©ponse est validÃ©e par Pydantic avant d'Ãªtre transmise au nÅ“ud de dÃ©cision. L'agent accepte une alerte JSON de dÃ©monstration, traite les alertes actuellement actives dans Prometheus, ou surveille Prometheus en continu. Le journal d'audit et les rapports Markdown conservent les dÃ©cisions et rÃ©sultats.

## 4. Garde-fous opÃ©rationnels

Les garde-fous combinent plusieurs contrÃ´les indÃ©pendants :

- **Catalogue fermÃ©** : le modÃ¨le choisit une action connue ; le code construit la commande Kubernetes autorisÃ©e.
- **Risque dÃ©terministe** : le niveau de risque est imposÃ© par le catalogue, indÃ©pendamment de la rÃ©ponse du modÃ¨le.
- **Dry-run par dÃ©faut** : les changements peuvent Ãªtre prÃ©visualisÃ©s cÃ´tÃ© serveur sans modifier le cluster.
- **Validation humaine** : les actions Ã  risque moyen ou Ã©levÃ© demandent un accord explicite ; le refus est le comportement par dÃ©faut.
- **Permissions minimales** : le compte `sre-agent` est limitÃ© au namespace `sre-demo` et au dÃ©ploiement autorisÃ© ; il ne peut pas supprimer de pods ou de ressources.
- **VÃ©rification et audit** : en mode rÃ©el, le systÃ¨me attend deux lectures saines consÃ©cutives et Ã©crit les dÃ©cisions dans un journal append-only.

Cette conception rejoint les recommandations de sÃ©curitÃ© des agents : rÃ©duire les fonctions, les permissions et l'autonomie Ã  ce qui est nÃ©cessaire ([OWASP, Excessive Agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/)).

## 5. Diagnostic et stratÃ©gie de remÃ©diation

Le modÃ¨le reÃ§oit les signaux collectÃ©s et retourne une cause probable, un niveau de confiance, une action parmi le catalogue et une justification. Les rÃ¨gles du prompt relient les symptÃ´mes aux scÃ©narios testÃ©s : erreurs 5xx aprÃ¨s une rÃ©vision, latence, redÃ©marrages de pods, dÃ©passement mÃ©moire et dÃ©rive des donnÃ©es. Lorsque les donnÃ©es sont insuffisantes, ou lorsqu'une dÃ©rive relÃ¨ve de l'Ã©quipe ML, l'agent peut recommander de ne pas modifier le cluster.

Le LLM ne dÃ©cide pas seul de l'exÃ©cution : le nÅ“ud de dÃ©cision applique le niveau d'autonomie, la confiance minimale et le risque codÃ© ; l'exÃ©cuteur contrÃ´le encore la commande. Cette sÃ©paration est importante, car une rÃ©ponse fluide du modÃ¨le ne constitue pas une preuve de cause racine. En exploitation, un agent doit pouvoir escalader une situation inconnue Ã  un humain ; Google dÃ©crit aussi des niveaux d'autonomie oÃ¹ les actions critiques restent soumises Ã  une approbation SRE ([Google, AI engineering for reliable operations](https://sre.google/resources/practices-and-processes/ai-engineering-reliable-operations/)).

## 6. Ã‰valuation et mesures

Les essais utilisent des scÃ©narios de panne injectÃ©s dans un cluster Minikube et des alertes Prometheus. Le MTTD est calculÃ© entre l'injection et la premiÃ¨re Ã©valuation oÃ¹ l'alerte attendue est active ; le MTTR va de l'injection au retour confirmÃ© sous les seuils de service. Le mÃªme historique Prometheus et le mÃªme protocole sont utilisÃ©s avec et sans agent afin de rendre la comparaison cohÃ©rente. Le script `experiments/mesurer.py` calcule les mesures de rÃ©fÃ©rence ; `experiments/resultats_agent.py` rÃ©sume les traitements consignÃ©s dans le journal d'audit.

Le journal actuel contient des passages de dÃ©monstration et de mise au point, en plus des essais du protocole. Son rÃ©sumÃ© brut ne constitue donc pas encore une comparaison finale Ã  3 essais par scÃ©nario. Les rÃ©sultats dÃ©finitifs devront Ãªtre produits Ã  partir d'essais identifiÃ©s et conformes, puis comparÃ©s Ã  la rÃ©fÃ©rence sans agent.

| ScÃ©nario | Mesure Ã  prÃ©senter | RÃ©sultat final |
|---|---|---|
| Erreurs 5xx | MTTD, MTTR, action correcte | Ã€ complÃ©ter avec les essais retenus |
| CPU / latence | MTTD, MTTR, action correcte | Ã€ complÃ©ter avec les essais retenus |
| MÃ©moire / OOMKilled | MTTD, MTTR, action correcte | Ã€ complÃ©ter avec les essais retenus |
| RedÃ©marrage de pod | MTTD, observation de l'auto-rÃ©tablissement | Ã€ complÃ©ter avec les essais retenus |
| DÃ©rive des donnÃ©es | MTTD, absence d'action et escalade | Ã€ complÃ©ter avec les essais retenus |

Le MTTD dÃ©pend principalement des fenÃªtres et dÃ©lais configurÃ©s dans Prometheus ; le bÃ©nÃ©fice attendu de l'agent porte surtout sur le diagnostic, la dÃ©cision et le dÃ©lai de remÃ©diation aprÃ¨s dÃ©clenchement de l'alerte.

## 7. Discussion et limites

- Les incidents sont connus et injectÃ©s dans un environnement Minikube de dÃ©monstration ; ces rÃ©sultats ne prouvent pas le comportement en production.
- Les rÃ¨gles Prometheus dÃ©terminent une partie importante du MTTD et peuvent retarder le dÃ©clenchement pour Ã©viter les alertes transitoires.
- Le diagnostic LLM reste probabiliste. Des donnÃ©es manquantes ou contradictoires peuvent produire une cause incertaine ou une action inadaptÃ©e.
- L'approbation humaine ajoute un dÃ©lai, mais permet de conserver le contrÃ´le des opÃ©rations sensibles.
- Le protocole de mesure doit exclure les essais oÃ¹ l'alerte Ã©tait dÃ©jÃ  active ou oÃ¹ plusieurs pannes se chevauchaient.
- Le modÃ¨le dÃ©pend d'un service externe et de la disponibilitÃ© de sa version ; le plan de secours de l'agent doit rester conservateur.

La gestion d'incident SRE repose aussi sur des rÃ´les clairs, un partage de contexte et une prise en charge structurÃ©e, pas uniquement sur une action automatique ([Google SRE, Being on-call](https://sre.google/sre-book/being-on-call/)).

## 8. Conclusion

Ce projet montre qu'un agent LLM peut relier alertes, mÃ©triques et contexte Kubernetes pour proposer une remÃ©diation encadrÃ©e. Il met Ã©galement en Ã©vidence que l'automatisation seule ne suffit pas : les commandes doivent Ãªtre limitÃ©es, les changements risquÃ©s validÃ©s et le retour Ã  la normale vÃ©rifiÃ©. La conclusion quantitative sur une rÃ©duction du MTTR devra s'appuyer sur le tableau final comparant les mÃªmes scÃ©narios avec et sans agent ; le MTTD, lui, reflÃ¨te d'abord les rÃ¨gles de dÃ©tection Prometheus.

