# SkyPulse Ops : interface de pilotage

Interface Streamlit pour piloter les expériences du projet sans terminal : injecter une panne, suivre la détection,
réparer avec ou sans agent, consulter Prometheus et Grafana, et présenter les résultats MTTD / MTTR.

## Lancement

Trois terminaux PowerShell, à la racine du dépôt (`.venv` activé) :

| Terminal | Commande | Rôle |
|---|---|---|
| 1 | `while ($true) { kubectl port-forward -n monitoring svc/kps-kube-prometheus-stack-prometheus 9090:9090; Start-Sleep 2 }` | tunnel Prometheus (reconnexion automatique) |
| 2 | `while ($true) { kubectl port-forward -n monitoring svc/kps-grafana 3000:80; Start-Sleep 2 }` | tunnel Grafana |
| 3 | `pip install -r interface/requirements.txt` puis `streamlit run interface/app.py` | l'interface, sur http://localhost:8501 |

Pour afficher Grafana dans l'interface, `allow_embedding: true` est activé dans
`monitoring/values-kube-prometheus-stack.yaml` (puis `helm upgrade`). Se connecter une fois sur http://localhost:3000.

## Pages

| Page | Contenu | Actualisation |
|---|---|---|
| 🛫 Accueil | ciel animé, chiffres clés, schéma détection → réparation (sans / avec agent), tableau des départs des incidents | 10 s |
| ⚡ Pannes | les 5 pannes (`chaos/injecter.py`), Rétablir, Relancer le trafic | au clic |
| 🤖 Agent | diagnostic de l'alerte active, approbation réelle ou dry-run, refus, suivi en direct, journal d'audit et rapports | 3 s pendant l'agent |
| 🚨 Alertes | état des 5 alertes lu dans l'API de Prometheus (INACTIVE, PENDING, FIRING) | 5 s |
| 📈 Supervision | courbes en direct avec le seuil d'alerte, console PromQL, Grafana et Prometheus intégrés | 15 s |
| 📋 Incidents | MTTD / MTTR par panne, toutes les mesures, journal des injections | 30 s |

## Choix techniques

- **Mêmes scripts que le protocole** : les boutons lancent `chaos/injecter.py`, le journal `experiments/incidents.csv`
  reste la source des mesures (`experiments/mesurer.py`).
- **Une seule panne à la fois** : tant que le journal montre une panne non réparée, les boutons « Injecter » sont
  désactivés ; le journal est relu au clic, un double clic n'injecte pas deux pannes.
- **Graphiques sans modèle Plotly partagé** : les parties actualisées tournent en parallèle ; un thème Plotly nommé
  (`plotly_dark`) est un objet global et provoquait `ValueError: Invalid value`. Chaque graphique a son propre modèle vide,
  habillé par `visuels.graphique()`.
- **Agent en arrière-plan** : l'onglet 🤖 Agent lance `agent/main.py prometheus` avec le Python de `agent/.venv`, sans bloquer
  l'interface. L'opératrice voit le diagnostic avant de choisir réel, dry-run ou refus. L'agent refait son diagnostic avant
  d'agir et n'exécute que si l'action et l'alerte sont toujours celles qui ont été approuvées. `agent.kubeconfig` (RBAC
  `sre-agent`) est réservé au sous-processus agent ; les scripts de panne gardent le kubeconfig opérateur.
- **Sécurité** : l'interface écoute seulement sur `localhost` (`.streamlit/config.toml`), car elle lance des commandes
  `kubectl` ; aucune statistique d'usage n'est envoyée. Le mode automatique n'exécute que les actions à faible risque et
  avec une confiance d'au moins 80 %.

## Fichiers

- `app.py` : les onglets et les actions ;
- `donnees.py` : API Prometheus, CSV du journal et des mesures, appels aux scripts ;
- `agent_ihm.py` : diagnostic, approbation, exécution en arrière-plan et historique de l'agent ;
- `visuels.py` : thèmes clair / sombre, animations SVG, cartes, tableaux, habillage des graphiques.
