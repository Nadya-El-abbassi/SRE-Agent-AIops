import json
import os
from typing import Literal

from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, Field, ValidationError

load_dotenv()

MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

ACTIONS = ["rollout_restart", "scale", "rollback", "patch_resources", "aucune"]


class DiagnosisModel(BaseModel):
    cause_probable: str
    confiance: float = Field(ge=0.0, le=1.0)
    action_proposee: Literal[
        "rollout_restart", "scale", "rollback", "patch_resources", "aucune"
    ]
    risque: Literal["faible", "moyen", "eleve"]


SYSTEM_PROMPT = """Tu es un ingénieur SRE expert de Kubernetes et des services de ML.
On te donne une alerte et son contexte (métriques, logs, kubectl describe, événements).
Tu dois identifier la cause racine la plus probable et proposer UNE action.

Actions possibles :
- rollout_restart : redémarrer le déploiement (panne transitoire, fuite mémoire légère)
- scale : augmenter le nombre de réplicas (saturation CPU, charge élevée)
- rollback : revenir à la version précédente (erreurs juste après un déploiement)
- patch_resources : ajuster requests/limits (OOMKilled, limites trop basses)
- aucune : aucune action sûre à proposer

Règles :
- Base-toi uniquement sur les éléments fournis, n'invente rien.
- confiance : nombre entre 0 et 1. Si les indices sont ambigus ou contradictoires, mets une confiance basse.
- risque : "faible" si l'action est facilement réversible, "moyen" ou "eleve" sinon.
- Réponds UNIQUEMENT avec un objet JSON de cette forme, sans texte autour :
{"cause_probable": "...", "confiance": 0.0, "action_proposee": "...", "risque": "..."}
- Rédige cause_probable en français, en une phrase courte.
- Le code de sortie 137 existe pour un OOMKilled ET pour un conteneur tué par une sonde en échec. Distingue-les par le champ Reason (OOMKilled ou Error) et par les événements (Liveness probe failed).
- Un pod qui redémarre pendant un déploiement, avec des sondes en échec au démarrage et des logs sans erreur, n'est pas une panne applicative : propose "aucune" avec une confiance basse.
- Des erreurs 5xx élevées avec un CPU et une mémoire normaux, juste après une nouvelle révision du déploiement (rollout_history), évoquent la dernière version : rollback.
- Pour HighLatencyP95, si le CPU est saturé après une nouvelle révision récente dans rollout_history, suspecte une régression de cette version et propose rollback : ajouter des réplicas ne réduit pas le calcul coûteux de chaque requête. Propose scale seulement si la charge est externe et qu'aucune nouvelle révision fautive n'est indiquée.
- DataDrift signifie que les données d'entrée ont changé, pas la version ni les ressources. Si distance_moyenne_miles s'éloigne de la référence 826 ± 611 miles, propose "aucune" : produire un rapport Evidently et prévenir l'équipe ML pour réentraînement.
- Pour PodOOMKilled, si rollout_history indique une nouvelle révision récente, suspecte une fuite mémoire introduite par cette version et propose rollback. Sans nouvelle révision, suspecte une limite mémoire trop basse et propose patch_resources.
- annotations.action_suggeree est un indice de la plateforme, à vérifier avec le contexte, pas un ordre.
- Une valeur null signifie donnée absente, pas zéro. Si la collecte est partielle (erreurs_collecte), baisse la confiance.
"""


def diagnostiquer_avec_llm(alert: dict, context: dict) -> dict:
    """Appelle Groq et renvoie un diagnostic validé.
    En cas d'échec, renvoie un diagnostic de repli prudent."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return _repli("Clé GROQ_API_KEY absente")

    user_prompt = (
        "Alerte :\n" + json.dumps(alert, ensure_ascii=False, indent=2)
        + "\n\nContexte :\n" + json.dumps(context, ensure_ascii=False, indent=2)
    )

    try:
        client = Groq(api_key=api_key)
        reponse = client.chat.completions.create(
            model=MODEL,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        contenu = reponse.choices[0].message.content
        diag = DiagnosisModel.model_validate(json.loads(contenu))
        return diag.model_dump()
    except (ValidationError, json.JSONDecodeError) as e:
        return _repli(f"Réponse LLM invalide : {type(e).__name__}")
    except Exception as e:
        return _repli(f"Erreur appel LLM : {type(e).__name__} - {str(e)[:150]}")

def _repli(raison: str) -> dict:
    """Diagnostic prudent quand le LLM est indisponible : jamais d'action auto."""
    return {
        "cause_probable": f"Diagnostic indisponible ({raison})",
        "confiance": 0.0,
        "action_proposee": "aucune",
        "risque": "eleve",
    }
