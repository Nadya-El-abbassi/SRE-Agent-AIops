from langgraph.graph import StateGraph, START, END

from .state import AgentState
from .nodes import (
    recevoir_alerte,
    collecter_contexte,
    diagnostiquer,
    decider,
    attendre_validation,
    executer,
    verifier,
    rapport,
)


def route_apres_decision(state: AgentState) -> str:
    """Choisit la branche selon la décision prise par le nœud `decider`."""
    return state["decision"]

def route_apres_validation(state: AgentState) -> str:
    return "executer" if state["validation"] == "accordee" else "rapport"


def build_graph():
    g = StateGraph(AgentState)

    # 1. Les nœuds
    g.add_node("recevoir_alerte", recevoir_alerte)
    g.add_node("collecter_contexte", collecter_contexte)
    g.add_node("diagnostiquer", diagnostiquer)
    g.add_node("decider", decider)
    g.add_node("attendre_validation", attendre_validation)
    g.add_node("executer", executer)
    g.add_node("verifier", verifier)
    g.add_node("rapport", rapport)

    # 2. Le chemin commun
    g.add_edge(START, "recevoir_alerte")
    g.add_edge("recevoir_alerte", "collecter_contexte")
    g.add_edge("collecter_contexte", "diagnostiquer")
    g.add_edge("diagnostiquer", "decider")

    # 3. La branche selon la décision
    g.add_conditional_edges(
        "decider",
        route_apres_decision,
        {
            "suggerer": "rapport",                    # suggestion seule : on n'agit pas
            "attendre_validation": "attendre_validation",
            "executer": "executer",
        },
        
    )

    # 4. Après validation, on exécute
    g.add_conditional_edges(
        "attendre_validation",
        route_apres_validation,
        {"executer": "executer", "rapport": "rapport"},
)

    # 5. Fin du parcours
    g.add_edge("executer", "verifier")
    g.add_edge("verifier", "rapport")
    g.add_edge("rapport", END)

    return g.compile()