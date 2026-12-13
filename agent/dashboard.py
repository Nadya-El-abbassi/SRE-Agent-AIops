import json
from pathlib import Path

import pandas as pd
import streamlit as st

AUDIT_FILE = Path(__file__).parent / "audit" / "audit.jsonl"

st.set_page_config(page_title="Agent SRE - Tableau de bord", layout="wide")
st.title("Agent SRE / AIOps : incidents et décisions")


def charger_audit() -> pd.DataFrame:
    """Lit audit.jsonl (une ligne JSON par incident) et renvoie un tableau."""
    if not AUDIT_FILE.exists():
        return pd.DataFrame()

    lignes = []
    with AUDIT_FILE.open(encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if not ligne:
                continue
            try:
                e = json.loads(ligne)
            except json.JSONDecodeError:
                continue  # ligne abîmée : on l'ignore

            diag = e.get("diagnostic") or {}
            m = e.get("metriques") or {}
            confiance = diag.get("confiance")
            lignes.append({
                "Horodatage": e.get("horodatage"),
                "Alerte": e.get("alerte"),
                "Pod": e.get("pod"),
                "Autonomie": e.get("niveau_autonomie"),
                "Cause probable": diag.get("cause_probable"),
                "Confiance (%)": round(confiance * 100) if confiance is not None else None,
                "Action proposée": diag.get("action_proposee"),
                "Risque": diag.get("risque"),
                "Décision": e.get("decision"),
                "Validation": e.get("validation"),
                "Opérateur": e.get("operateur"),
                "MTTD (s)": m.get("mttd_s"),
                "Attente humaine (s)": m.get("attente_humaine_s"),
                "MTTR (s)": m.get("mttr_s"),
                "Résolu": m.get("resolu"),
            })
    return pd.DataFrame(lignes)


df = charger_audit()

if df.empty:
    st.info("Aucun incident dans le journal. Lance l'agent : "
            "`python main.py fake_alerts/high_latency.json automatique`")
    st.stop()

# Les plus récents d'abord
df = df.sort_values("Horodatage", ascending=False).reset_index(drop=True)

# --- Chiffres clés ---
mttr_moyen = df["MTTR (s)"].dropna().mean()
col1, col2, col3, col4 = st.columns(4)
col1.metric("Incidents traités", len(df))
col2.metric("Résolus", int(df["Résolu"].fillna(False).sum()))
col3.metric("Exécutions automatiques",
            int(((df["Décision"] == "executer") & (df["Validation"].isna())).sum()))
col4.metric("MTTR moyen", "n/a" if pd.isna(mttr_moyen) else f"{mttr_moyen:.1f} s")

# --- Tableau des incidents ---
st.subheader("Incidents et décisions de l'agent")
st.dataframe(df, use_container_width=True, hide_index=True)

# --- Graphiques ---
st.subheader("Analyse")
g1, g2 = st.columns(2)

with g1:
    st.markdown("**Temps moyen par niveau d'autonomie (s)**")
    resolus = df[df["Résolu"] == True]
    if resolus.empty:
        st.info("Aucun incident résolu pour le moment.")
    else:
        moyennes = resolus.groupby("Autonomie")[
            ["MTTR (s)", "Attente humaine (s)"]
        ].mean().round(1)
        st.bar_chart(moyennes)
        st.caption("Nombre d'incidents résolus par niveau : "
                   + ", ".join(f"{k} = {v}" for k, v in
                               resolus["Autonomie"].value_counts().items()))

with g2:
    st.markdown("**Décisions de l'agent**")
    st.bar_chart(df["Décision"].value_counts())

# --- Lecteur de rapport ---
st.subheader("Rapport d'un incident")
REPORTS_DIR = Path(__file__).parent / "reports"
fichiers = sorted(REPORTS_DIR.glob("*.md"), reverse=True) if REPORTS_DIR.exists() else []

if not fichiers:
    st.info("Aucun rapport sauvegardé. Lance l'agent pour en générer un.")
else:
    choix = st.selectbox("Choisir un rapport", fichiers, format_func=lambda p: p.name)
    st.markdown(choix.read_text(encoding="utf-8"))

st.caption(f"Sources : {AUDIT_FILE} et {REPORTS_DIR}")