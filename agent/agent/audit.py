import getpass
import json
from datetime import datetime, timezone
from pathlib import Path

AUDIT_FILE = Path(__file__).resolve().parent.parent / "audit" / "audit.jsonl"


def ecrire_audit(state: dict) -> None:
    """Ajoute une ligne au journal d'audit (jamais de modification des lignes passées)."""
    AUDIT_FILE.parent.mkdir(exist_ok=True)
    entree = {
        "horodatage": datetime.now(timezone.utc).isoformat(),
        "alerte": state["alert"]["name"],
        "pod": state["alert"].get("labels", {}).get("pod")
            or (state.get("context") or {}).get("pod_examine"),
        "niveau_autonomie": state.get("autonomy_level"),
        "diagnostic": state.get("diagnosis"),
        "decision": state.get("decision"),
        "validation": state.get("validation"),
        "operateur": getpass.getuser() if state.get("validation") else None,
        "action": state.get("action_result"),
        "metriques": state.get("metriques"),
        "mode_execution": state.get("mode_execution"),
        "scenario": state["alert"].get("scenario"),
        "fault_started_at": state["alert"].get("fault_started_at"),
    }
    with AUDIT_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entree, ensure_ascii=False) + "\n")
