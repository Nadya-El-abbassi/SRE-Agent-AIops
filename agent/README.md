# Agent SRE / AIOps

Agent de supervision qui reçoit une alerte sur un service d'inférence ML (`skypulse`, déployé sur Kubernetes), corrèle le contexte, diagnostique la cause avec un LLM, puis suggère ou applique une remédiation selon un niveau d'autonomie, avec garde-fous et journal d'audit.

> **État actuel** : le cœur de l'agent est opérationnel. La collecte du contexte et la vérification finale sont encore simulées (fausses alertes JSON), et les actions sont construites en `dry-run` sans être lancées. Voir la section [Limites actuelles](#limites-actuelles).

---

## 1. Chaîne de traitement
![pipeline:](screens/workflow.png)


| Étape | Rôle |
|---|---|
| `recevoir_alerte` | Enregistre l'arrivée de l'alerte dans la chronologie |
| `collecter_contexte` | Rassemble métriques, logs, `describe`, événements (stub : lit le JSON) |
| `diagnostiquer` | Envoie l'alerte et le contexte au LLM, reçoit cause, confiance, action |
| `decider` | Applique le niveau d'autonomie, la table de risque et le seuil de confiance |
| `attendre_validation` | Demande l'accord d'un opérateur au terminal (refus par défaut) |
| `executer` | Construit la commande `kubectl` en `dry-run` (stub : non lancée) |
| `verifier` | Vérifie le retour à la normale (stub) |
| `rapport` | Produit le rapport d'incident et écrit le journal d'audit |

---

## 2. Structure du dossier

```
agent/
├── agent/
│   ├── __init__.py
│   ├── state.py      # état partagé entre les nœuds
│   ├── nodes.py      # une fonction par étape
│   ├── graph.py      # assemblage LangGraph et branches
│   ├── llm.py        # appel Groq, prompt, validation Pydantic, plan B
│   ├── actions.py    # catalogue d'actions et table de risque
│   └── audit.py      # journal d'audit append-only
├── fake_alerts/
│   ├── oomkilled.json
│   ├── high_error_rate.json
│   └── high_latency.json
├── audit/            # audit.jsonl (ignoré par Git)
├── main.py           # lanceur en ligne de commande
├── requirements.txt
├── .env.example
└── README.md
```

### `agent/state.py`

Définit l'état (`AgentState`) qui circule entre les nœuds. Chaque nœud lit l'état, ajoute son information et le rend.

| Champ | Renseigné par | Contenu |
|---|---|---|
| `alert` | `main.py` | Nom, gravité, labels (pod, deployment, namespace), `fired_at` |
| `context` | `main.py`, `collecter_contexte` | Métriques, logs, describe, événements |
| `autonomy_level` | `main.py` | `suggestion`, `validation` ou `automatique` |
| `diagnosis` | `diagnostiquer`, `decider` | `cause_probable`, `confiance`, `action_proposee`, `risque` |
| `decision` | `decider` | `suggerer`, `attendre_validation` ou `executer` |
| `validation` | `attendre_validation` | `accordee` ou `refusee` |
| `action_result` | `executer` | Commande préparée |
| `verified` | `verifier` | Retour à la normale constaté |
| `report` | `rapport` | Texte du rapport d'incident |
| `timeline` | tous les nœuds | Lignes horodatées pour la chronologie |

### `agent/graph.py`

Relie les nœuds. Deux types de liens :

- `add_edge` : lien fixe (après A, toujours B).
- `add_conditional_edges` : le chemin dépend d'une valeur de l'état. Deux points de branchement : après `decider` (selon `decision`) et après `attendre_validation` (selon `validation`).

---

## 3. Diagnostic par LLM (`agent/llm.py`)

- **Fournisseur** : Groq. **Modèle** : défini par `GROQ_MODEL` dans `.env` (actuellement `openai/gpt-oss-120b`).
- **Entrée** : l'alerte et son contexte, en JSON.
- **Sortie** : un objet JSON strict, validé par Pydantic (`DiagnosisModel`) :

```json
{"cause_probable": "...", "confiance": 0.85, "action_proposee": "rollback", "risque": "moyen"}
```

- **Température 0** pour des réponses reproductibles.
- **Prompt système** : rôle d'ingénieur SRE, liste fermée des actions possibles, interdiction d'inventer des éléments absents du contexte, consigne de baisser la confiance si les indices sont ambigus.
- **Plan B** : si la clé est absente, si l'API échoue ou si la réponse est invalide, l'agent renvoie un diagnostic de repli (`confiance` 0, `action_proposee` `aucune`, `risque` `eleve`). Il ne plante pas et n'agit jamais seul dans ce cas.

> Les modèles gratuits Groq sont retirés régulièrement. Le nom du modèle est dans `.env` pour pouvoir le changer sans toucher au code. Le modèle `llama-3.3-70b-versatile`, utilisé au départ, a été arrêté le 16 août 2026.

---

## 4. Catalogue d'actions et garde-fous (`agent/actions.py`)

Principe : **le LLM propose, le code décide**. Le risque n'est pas celui annoncé par le LLM : il vient d'une table fixe.

| Action | Commande (dry-run) | Réversible | Risque |
|---|---|---|---|
| `scale` | `kubectl scale deployment/<dep> --replicas=3 -n <ns>` | oui | faible |
| `rollout_restart` | `kubectl rollout restart deployment/<dep> -n <ns>` | oui | faible |
| `rollback` | `kubectl rollout undo deployment/<dep> -n <ns>` | oui | moyen |
| `patch_resources` | `kubectl set resources deployment/<dep> --limits=memory=1Gi -n <ns>` | oui | moyen |

Garde-fous en place :

- **Liste blanche** : toute action absente du catalogue est refusée (`ValueError`) et classée en risque `eleve`.
- **Dry-run** : toutes les commandes portent `--dry-run=server`.
- **Seuil de confiance** : l'exécution automatique exige une confiance supérieure ou égale à `0.80` (`SEUIL_CONFIANCE_AUTO`).
- **Validation humaine** : refus par défaut (Entrée seule = non, absence de terminal = non).
- **Journal d'audit** : chaque incident est tracé, quelle que soit l'issue.

---

## 5. Les trois niveaux d'autonomie

![pipeline:](screens/comportement.png)
Règle de décision (`decider`) :

1. Si l'action est `aucune` ou si le niveau est `suggestion` : suggérer.
2. Sinon, si le niveau est `automatique`, que le risque du catalogue est `faible` et que la confiance atteint le seuil : exécuter.
3. Sinon : attendre la validation humaine.

Résultats observés avec le vrai LLM, en mode `automatique` :

| Alerte | Action | Risque | Décision |
|---|---|---|---|
| `HighLatencyP95` | `scale` | faible | exécute seul (confiance 80 %) |
| `HighErrorRate` | `rollback` | moyen | attend validation |
| `PodOOMKilled` | `patch_resources` | moyen | attend validation |

---

## 6. Journal d'audit (`agent/audit.py`)

Fichier `audit/audit.jsonl` : **une ligne JSON par incident**, en ajout uniquement.

| Champ | Contenu |
|---|---|
| `horodatage` | Date UTC ISO 8601 |
| `alerte`, `pod` | Alerte traitée et pod concerné |
| `niveau_autonomie` | Niveau utilisé |
| `diagnostic` | Cause, confiance, action, risque |
| `decision` | `suggerer`, `attendre_validation` ou `executer` |
| `validation` | `accordee`, `refusee` ou `null` |
| `operateur` | Utilisateur système ayant validé, `null` sinon |
| `action` | Commande préparée, `null` sinon |

Une exécution automatique se reconnaît à `decision: executer` avec `validation: null` et `operateur: null`.

Le fichier est écrit en UTF-8. Sous PowerShell, le lire avec `Get-Content audit\audit.jsonl -Encoding UTF8` pour éviter les accents mal affichés. Le dossier `audit/` est dans le `.gitignore`.

---

## 7. Fausses alertes (`fake_alerts/`)

Chaque fichier contient `alert` (ce que Prometheus enverrait) et `context` (ce que l'agent collectera plus tard). Elles permettent de développer sans la plateforme.

| Fichier | Scénario | Indices | Action attendue |
|---|---|---|---|
| `oomkilled.json` | Limite mémoire trop basse | `OOMKilled`, code 137, mémoire proche de la limite | `patch_resources` |
| `high_error_rate.json` | Mauvaise version du modèle | 5xx après déploiement v2.1.0, erreur de nombre de features | `rollback` |
| `high_latency.json` | CPU saturé | CPU à 97 %, file d'attente, aucune erreur | `scale` |

---

## 8. Installation et utilisation

```powershell
cd agent
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env        # puis renseigner GROQ_API_KEY
```

Contenu de `.env` (jamais commité) :

```
GROQ_API_KEY=gsk_...
GROQ_MODEL=openai/gpt-oss-120b
```

Lancement : `python main.py <fichier_alerte> <niveau>`

```powershell
python main.py fake_alerts/high_latency.json automatique
python main.py fake_alerts/high_error_rate.json validation
python main.py fake_alerts/oomkilled.json suggestion
```

---

## 9. Limites actuelles

| Élément | État | Prévu |
|---|---|---|
| Collecte du contexte | Lit le fichier JSON | Appels Prometheus, Loki, `kubectl describe` et événements |
| Exécution des actions | Commande construite, non lancée | `subprocess` avec bascule `dry-run` / réel |
| Vérification du retour à la normale | Toujours vrai (stub) | Nouvelle lecture des métriques |
| Validation humaine | Question au terminal | IHM |
| Mesure MTTD/MTTR | Absente | Calcul depuis `fired_at` |
| Rapport d'incident | Texte simple | Rapport complet (chronologie, cause racine, action, temps de résolution) |
| Alertes de test | 3 scénarios | Redémarrages en boucle, dérive des données |

## 10. Dépendances avec la partie plateforme

- **Attendu de la plateforme** : adresse de Prometheus et Loki, noms des métriques et des alertes, compte de service Kubernetes avec son rôle RBAC.
- **Fourni par l'agent** : liste des actions exécutées (`scale`, `rollout restart`, `rollout undo`, `set resources`), à autoriser exactement par le rôle RBAC, sans droit de suppression ni droit au niveau du cluster.
