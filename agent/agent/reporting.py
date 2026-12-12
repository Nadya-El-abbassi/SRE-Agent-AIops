from datetime import datetime, timezone
from pathlib import Path

REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"


def sauver_rapport(texte: str, alert: dict) -> Path:
    """Écrit le rapport dans reports/ et renvoie son chemin."""
    REPORTS_DIR.mkdir(exist_ok=True)
    horodatage = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    chemin = REPORTS_DIR / f"{horodatage}_{alert['name']}.md"
    chemin.write_text(texte, encoding="utf-8")
    return chemin