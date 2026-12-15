import json
from pathlib import Path

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).parent
AUDIT_FILE = BASE_DIR / "audit" / "audit.jsonl"
REPORTS_DIR = BASE_DIR / "reports"

st.set_page_config(
    page_title="SRE Agent | Observabilité",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root { --ink:#e8eef8; --muted:#9aa9bf; --line:rgba(148,163,184,.15); --accent:#67e8d3; }
    .stApp { background:linear-gradient(135deg,#0a101b 0%,#101a2b 55%,#0c1421 100%); color:var(--ink); }
    html, body, [class*="css"] { font-family:Inter,ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif; }
    h1,h2,h3 { letter-spacing:-.035em; }
    .block-container { max-width:1560px; padding-top:2rem; padding-bottom:3rem; }
    section[data-testid="stSidebar"] { background:rgba(9,15,25,.96); border-right:1px solid var(--line); }
    .hero { position:relative; overflow:hidden; padding:1.55rem 1.7rem; border:1px solid rgba(148,163,184,.17); border-radius:18px; margin-bottom:1.35rem; background:linear-gradient(115deg,rgba(20,36,55,.96),rgba(14,24,39,.78)); box-shadow:0 18px 45px rgba(0,0,0,.16); }
    .hero:after { content:''; position:absolute; width:260px; height:260px; right:-90px; top:-150px; border-radius:50%; background:rgba(45,212,191,.12); filter:blur(5px); }
    .eyebrow { color:var(--accent); text-transform:uppercase; font-size:.69rem; font-weight:750; letter-spacing:.17em; }
    .hero-title { color:#f4f7fc; font-size:1.9rem; font-weight:760; letter-spacing:-.045em; margin:.42rem 0 .32rem; }
    .hero-sub { color:#a6b4c9; font-size:.94rem; }
    .hero-meta { position:relative; z-index:1; margin-top:.9rem; color:#9eafc6; font-size:.78rem; }
    div[data-testid="stMetric"] { min-height:128px; background:linear-gradient(150deg,rgba(24,38,59,.92),rgba(15,24,39,.92)); border:1px solid var(--line); padding:1.05rem 1.15rem; border-radius:15px; box-shadow:0 12px 28px rgba(0,0,0,.13); }
    div[data-testid="stMetricLabel"] { color:#a7b5c9; font-weight:600; font-size:.84rem; }
    div[data-testid="stMetricValue"] { color:#f3f7fd; font-weight:730; letter-spacing:-.04em; }
    div[data-testid="stMetricDelta"] { font-size:.76rem; }
    div[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:13px; overflow:hidden; }
    div[data-testid="stPlotlyChart"] { border:1px solid var(--line); border-radius:14px; background:rgba(17,27,43,.62); padding:.4rem; }
    .section-label { color:#eef3fa; font-size:1.06rem; font-weight:700; letter-spacing:-.02em; margin:.2rem 0 .75rem; }
    .status-pill { display:inline-block; border:1px solid rgba(103,232,211,.23); color:#9af0df; background:rgba(45,212,191,.08); padding:.3rem .62rem; border-radius:99px; font-size:.74rem; font-weight:650; }
    div[data-testid="stVerticalBlockBorderWrapper"] { border-color:var(--line); border-radius:14px; background:rgba(15,24,39,.42); }
    button[kind="secondary"] { border-color:var(--line); }
    footer { visibility:hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)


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
                continue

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

with st.sidebar:
    st.markdown("<div class='eyebrow'>SRE · AIOps</div>", unsafe_allow_html=True)
    st.markdown("## Vue d’ensemble")
    st.caption("Surveillance des incidents et des décisions de l’agent")
    if st.button("↻  Actualiser les données", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.divider()
    st.markdown("### Filtres")

if df.empty:
    st.markdown(
        "<div class='hero'><div class='eyebrow'>Centre de contrôle</div>"
        "<div class='hero-title'>Observabilité des incidents</div>"
        "<div class='hero-sub'>Suivez les alertes, les décisions de l’agent et les temps de résolution.</div></div>",
        unsafe_allow_html=True,
    )
    st.info("Aucun incident dans le journal. Lance l’agent : `python main.py fake_alerts/high_latency.json automatique`")
    st.stop()

# Les événements les plus récents apparaissent en premier.
df["Horodatage"] = pd.to_datetime(df["Horodatage"], errors="coerce", utc=True)
df = df.sort_values("Horodatage", ascending=False).reset_index(drop=True)

with st.sidebar:
    autonomies = sorted(df["Autonomie"].dropna().astype(str).unique())
    decisions = sorted(df["Décision"].dropna().astype(str).unique())
    choix_autonomie = st.multiselect("Niveau d’autonomie", autonomies, default=autonomies)
    choix_decision = st.multiselect("Décision", decisions, default=decisions)
    recherche = st.text_input("Rechercher", placeholder="Alerte, pod ou cause…")
    dates = df["Horodatage"].dropna()
    if not dates.empty:
        debut, fin = st.date_input(
            "Période",
            value=(dates.min().date(), dates.max().date()),
            min_value=dates.min().date(),
            max_value=dates.max().date(),
        )

filtered = df[df["Autonomie"].astype(str).isin(choix_autonomie) & df["Décision"].astype(str).isin(choix_decision)]
if recherche.strip():
    colonnes_recherche = ["Alerte", "Pod", "Cause probable"]
    masque = filtered[colonnes_recherche].fillna("").astype(str).apply(
        lambda colonne: colonne.str.contains(recherche.strip(), case=False, regex=False)
    ).any(axis=1)
    filtered = filtered[masque]
if "debut" in locals() and "fin" in locals():
    filtered = filtered[filtered["Horodatage"].dt.date.between(debut, fin)]

st.markdown(
    "<div class='hero'><div class='eyebrow'>Centre de contrôle · SRE</div>"
    "<div class='hero-title'>Observabilité des incidents</div>"
    "<div class='hero-sub'>Suivez les alertes, les décisions de l’agent et les temps de résolution.</div>"
    f"<div class='hero-meta'><span class='status-pill'>● Journal chargé</span>&nbsp;&nbsp; {len(filtered)} incident(s) dans la vue</div></div>",
    unsafe_allow_html=True,
)

if filtered.empty:
    st.info("Aucun incident ne correspond aux filtres sélectionnés.")
    st.stop()

mttr_moyen = filtered["MTTR (s)"].dropna().mean()
resolution = int(filtered["Résolu"].fillna(False).astype(bool).sum())
execution_auto = int(((filtered["Décision"] == "executer") & filtered["Validation"].isna()).sum())

k1, k2, k3, k4 = st.columns(4)
k1.metric("Incidents affichés", f"{len(filtered):,}".replace(",", " "))
k2.metric("Incidents résolus", f"{resolution:,}".replace(",", " "), f"{resolution / len(filtered):.0%} du total")
k3.metric("Exécutions automatiques", f"{execution_auto:,}".replace(",", " "))
k4.metric("MTTR moyen", "n/a" if pd.isna(mttr_moyen) else f"{mttr_moyen:.1f} s")

st.markdown("<div class='section-label'>Activité récente</div>", unsafe_allow_html=True)
with st.container(border=True):
    st.dataframe(
        filtered,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Horodatage": st.column_config.DatetimeColumn("Horodatage", format="DD MMM YYYY, HH:mm:ss"),
            "Confiance (%)": st.column_config.ProgressColumn("Confiance", min_value=0, max_value=100, format="%d%%"),
            "MTTR (s)": st.column_config.NumberColumn("MTTR (s)", format="%.1f s"),
            "Attente humaine (s)": st.column_config.NumberColumn("Attente humaine (s)", format="%.1f s"),
            "MTTD (s)": st.column_config.NumberColumn("MTTD (s)", format="%.1f s"),
        },
    )

left, right = st.columns([1.15, 0.85], gap="large")
with left:
    st.markdown("<div class='section-label'>Temps de résolution</div>", unsafe_allow_html=True)
    resolus = filtered[filtered["Résolu"].fillna(False).astype(bool)]
    if resolus.empty:
        st.info("Aucun incident résolu dans cette sélection.")
    else:
        moyennes = resolus.groupby("Autonomie")[ ["MTTR (s)", "Attente humaine (s)"] ].mean().round(1)
        st.bar_chart(moyennes, color=["#38bdf8", "#a78bfa"])
        st.caption("Temps moyen en secondes, par niveau d’autonomie.")
with right:
    st.markdown("<div class='section-label'>Décisions de l’agent</div>", unsafe_allow_html=True)
    st.bar_chart(filtered["Décision"].fillna("Non renseignée").value_counts(), color="#34d399")

st.markdown("<div class='section-label'>Rapports d’incident</div>", unsafe_allow_html=True)
fichiers = sorted(REPORTS_DIR.glob("*.md"), reverse=True) if REPORTS_DIR.exists() else []
if not fichiers:
    st.info("Aucun rapport sauvegardé. Lance l’agent pour en générer un.")
else:
    choix = st.selectbox("Sélectionner un rapport", fichiers, format_func=lambda p: p.name, label_visibility="collapsed")
    with st.container(border=True):
        st.markdown(choix.read_text(encoding="utf-8"))

st.caption(f"Journal : `{AUDIT_FILE}`  ·  Rapports : `{REPORTS_DIR}`")
