"""SkyPulse Ops : interface de pilotage des pannes, des alertes et de l'agent SRE.

Lancement (depuis la racine du dépôt, port-forward Prometheus 9090 et Grafana 3000 actifs) :
    streamlit run interface/app.py
"""
from datetime import UTC, datetime

import donnees as d
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import visuels as v

st.set_page_config(page_title="SkyPulse Ops", page_icon="✈", layout="wide")

# ---------- Barre latérale : thème, mode de réparation, accès rapides ----------
with st.sidebar:
    st.markdown("## ✈ <span class='degrade'>SkyPulse Ops</span>", unsafe_allow_html=True)
    clair = st.toggle("☀️ Thème clair", value=False)
    mode = st.radio("Mode de réparation", ["Sans agent", "Avec agent"], horizontal=True)
    st.caption("Sans agent : l'opératrice répare. Avec agent : l'agent SRE diagnostique et propose l'action.")
    st.divider()
    st.link_button("📊 Ouvrir Grafana", d.GRAFANA, width="stretch")
    st.link_button("🔥 Ouvrir Prometheus", f"{d.PROMETHEUS}/alerts", width="stretch")

theme = v.THEMES["clair" if clair else "sombre"]
st.markdown(v.css(theme), unsafe_allow_html=True)


def heure() -> str:
    """Petit texte qui prouve que la partie se met à jour toute seule."""
    return f"🔄 Actualisé automatiquement · {datetime.now(UTC):%H:%M:%S} UTC"


def lire_mesures():
    """Mesures relues à chaque actualisation : un nouvel essai apparaît sans recharger la page."""
    mes = d.mesures()
    return mes, (mes[mes["statut"] == "ok"] if not mes.empty else mes)


accueil, pannes, alertes, supervision, incidents = st.tabs(
    ["🛫 Accueil", "⚡ Pannes", "🚨 Alertes", "📈 Supervision", "📋 Incidents"])

# ---------- Accueil : cartes et tableau des départs actualisés toutes les 10 s ----------
with accueil:
    st.iframe(v.ciel(clair), height=310)

    @st.fragment(run_every="10s")
    def cartes():
        _, ok = lire_mesures()
        etat = d.alertes()
        en_cours = sum(a["etat"] == "firing" for a in (etat or {}).values())
        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(v.carte("Alertes en cours", "—" if etat is None else str(en_cours),
                            "#ef4444" if en_cours else "#10b981"), unsafe_allow_html=True)
        c2.markdown(v.carte("Incidents mesurés", str(len(ok))), unsafe_allow_html=True)
        c3.markdown(v.carte("MTTD moyen", v.secondes(ok["mttd_s"].mean()) if len(ok) else "—", "#06b6d4"),
                    unsafe_allow_html=True)
        c4.markdown(v.carte("MTTR moyen", v.secondes(ok["mttr_s"].mean()) if len(ok) else "—", "#ec4899"),
                    unsafe_allow_html=True)
    cartes()
    st.markdown(f"### Détection et réparation · <span class='degrade'>{mode}</span>", unsafe_allow_html=True)
    st.iframe(v.schema(mode, theme), height=260)
    st.markdown("### 🛬 Tableau des départs : les incidents")

    @st.fragment(run_every="10s")
    def departs():
        mes, _ = lire_mesures()
        if not mes.empty:
            st.markdown(v.tableau_departs(mes), unsafe_allow_html=True)
        st.caption(heure())
    departs()

# ---------- Pannes ----------
with pannes:
    st.markdown(v.entete("⚡", "Pannes", "Injecter une panne puis réparer · chaque clic lance chaos/injecter.py "
                         "et note l'heure dans experiments/incidents.csv", "#f97316,#db2777"), unsafe_allow_html=True)
    scenarios = [("💥", "Crash", "crash", "un Pod est tué", "PodRestarting"),
                 ("⚠️", "Erreurs", "erreurs", "30 % de réponses 500", "HighErrorRate"),
                 ("🔥", "CPU", "cpu", "0,6 s de calcul par requête", "HighLatencyP95"),
                 ("🧠", "Mémoire", "memoire", "fuite de 1 Mo par requête", "PodOOMKilled"),
                 ("🧭", "Dérive", "derive", "long-courriers de nuit", "DataDrift")]
    sortie = st.session_state.pop("sortie", None)  # sortie de l'action précédente, gardée pendant le rechargement

    def agir(resultat: str) -> None:
        """Garde la sortie du script et recharge la page : bandeaux et boutons montrent l'état après l'action."""
        st.session_state["sortie"] = resultat
        st.rerun()

    active = d.panne_active()
    if active:
        st.warning(f"🔴 Panne **{active[0]}** active depuis {active[1]} UTC. Une seule panne à la fois (protocole) : "
                   "répare-la avec ✅ Rétablir avant d'en injecter une autre.")
    trafic = d.trafic_actif()
    if trafic is False:
        st.warning("🛬 Aucun trafic sur /predict : erreurs, cpu, mémoire et dérive ne peuvent pas être détectées. "
                   "Clique sur 🛫 Relancer le trafic normal et attends 3 min (ligne de base) avant d'injecter.")
    for col, (icone, titre, nom, desc, alerte) in zip(st.columns(5, gap="medium"), scenarios):
        with col.container(border=True, key=f"panne_{nom}"):
            st.markdown(f"<div style='text-align:center'><div class='panne-icone'>{icone}</div>"
                        f"<div class='panne-titre'>{titre}</div><div class='panne-desc'>{desc}</div>"
                        f"<div class='panne-alerte'>{alerte}</div></div>",
                        unsafe_allow_html=True)
            bloque = active is not None or (trafic is False and nom != "crash")  # le crash n'a pas besoin de trafic
            clic = st.button("Injecter", key=nom, type="primary", width="stretch", disabled=bloque)
            if clic and d.panne_active() is None:  # relu au clic : un double clic n'injecte pas deux pannes
                with st.spinner(f"Injection : {nom}..."):
                    agir(d.injecter(nom))
    st.markdown("### 🛠️ Réparer")
    r1, r2, r3 = st.columns(3, gap="medium")
    if r1.button("✅ Rétablir (CHAOS_MODE=aucun)", key="retablir", width="stretch"):
        with st.spinner("Rétablissement : déploiement d'une version saine..."):
            agir(d.injecter("retablir"))
    if r2.button("🛫 Relancer le trafic normal", key="trafic", width="stretch"):
        with st.spinner("Lancement du trafic..."):
            agir(d.injecter("trafic"))
    if mode == "Avec agent" and r3.button("🤖 Lancer l'agent sur l'alerte active", key="agent", width="stretch"):
        with st.spinner("L'agent analyse l'alerte (dry-run)..."):
            agir(d.agent())
    if sortie:
        st.markdown("##### Sortie du script")
        st.code(sortie)

# ---------- Alertes : rafraîchies toutes les 5 s ----------
with alertes:
    st.markdown(v.entete("🚨", "Alertes", "État des 5 règles d'alerte, lu dans l'API de Prometheus",
                         "#ef4444,#f59e0b", "En direct · 5 s"), unsafe_allow_html=True)

    @st.fragment(run_every="5s")
    def tableau_alertes():
        etat = d.alertes()
        if etat is None:
            st.error("Prometheus injoignable : lance le port-forward sur le port 9090.")
            return
        for nom, a in etat.items():
            classe = {"firing": "firing", "pending": "pending"}.get(a["etat"], "ok")
            depuis = f" · depuis {a['depuis'][11:19]} UTC" if a["depuis"] else ""
            st.markdown(f"<div class='carte' style='display:flex;justify-content:space-between;margin-bottom:8px'>"
                        f"<b>{nom}</b><span class='badge {classe}'>{a['etat'].upper()}{depuis}</span></div>",
                        unsafe_allow_html=True)
        st.caption(heure())
    tableau_alertes()

# ---------- Supervision : Prometheus et Grafana dans l'interface ----------
def courbe(df, titre: str, seuil: float | None = None):
    """Courbe Plotly aux couleurs du thème, avec la ligne du seuil d'alerte."""
    fig = px.line(df, x="temps", y="valeur", color="serie", title=titre, template=go.layout.Template(),
                  color_discrete_sequence=["#ec4899", "#06b6d4", "#8b5cf6", "#f59e0b"])
    if seuil is not None:
        fig.add_hline(y=seuil, line_dash="dash", line_color="#ef4444", annotation_text="seuil d'alerte")
    fig.update_traces(line_width=3, line_shape="spline")
    fig.update_layout(height=320, showlegend=df["serie"].nunique() > 1, margin={"t": 50, "b": 10, "l": 10, "r": 10})
    return v.graphique(fig, theme)


with supervision:
    st.markdown(v.entete("📈", "Supervision", "Les métriques du service, sans quitter l'interface : courbes, PromQL, "
                         "Grafana et Prometheus", "#06b6d4,#6366f1", "En direct · 15 s"), unsafe_allow_html=True)
    vue = st.segmented_control("Vue", ["📈 En direct", "🔎 Console PromQL", "📊 Grafana", "🔥 Prometheus"],
                               default="📈 En direct", label_visibility="collapsed")
    if vue == "📈 En direct":
        @st.fragment(run_every="15s")
        def graphiques():
            colonnes = st.columns(2) + st.columns(2)
            for col, p in zip(colonnes, d.PANNEAUX):
                df = d.serie(p["requete"], etiquette=p["etiquette"])
                if df is None:
                    col.error(f"{p['titre']} : Prometheus injoignable (port-forward 9090 ?)")
                elif df.empty:
                    col.info(f"{p['titre']} : aucune requête /predict en ce moment, le trafic est arrêté. "
                             "Lance-le dans ⚡ Pannes → 🛫 Relancer le trafic normal.")
                else:
                    col.plotly_chart(courbe(df, p["titre"], p["seuil"]), width="stretch", theme=None)
            st.caption(f"{heure()} (toutes les 15 s) · 30 dernières minutes · mêmes requêtes que Grafana")
        graphiques()
    elif vue == "🔎 Console PromQL":
        requete = st.text_input("Requête PromQL", 'sum by (path) (rate(http_requests_total{namespace="sre-demo"}[2m]))')
        minutes = st.slider("Période (minutes)", 5, 180, 30)
        if requete:
            df = d.serie(requete, minutes)
            if df is None:
                st.error("Requête invalide ou Prometheus injoignable.")
            elif df.empty:
                st.info("Aucun résultat pour cette requête.")
            else:
                st.plotly_chart(courbe(df, requete), width="stretch", theme=None)
                st.markdown(v.tableau(df.groupby("serie", as_index=False)["valeur"].last()), unsafe_allow_html=True)
    elif vue == "📊 Grafana":
        theme_grafana = "light" if clair else "dark"
        st.iframe(f"{d.GRAFANA}/d/skypulse-sre?orgId=1&kiosk&refresh=10s&theme={theme_grafana}", height=900)
        st.caption("Tableau de bord SkyPulse en mode kiosque. Une page blanche : allow_embedding n'est pas activé "
                   "dans Grafana, ou le port-forward 3000 n'est pas lancé.")
    else:
        st.iframe(f"{d.PROMETHEUS}/alerts", height=800)

# ---------- Incidents : relus toutes les 30 s ----------
with incidents:
    st.markdown(v.entete("📋", "Incidents", "Résultats MTTD / MTTR, toutes les mesures et le journal des injections",
                         "#8b5cf6,#ec4899", "Actualisé · 30 s"), unsafe_allow_html=True)

    @st.fragment(run_every="30s")
    def page_incidents():
        mes, ok = lire_mesures()
        if mes.empty:
            st.info("Aucune mesure : lance experiments/mesurer.py.")
        else:
            moy = ok.groupby(["scenario", "mode"], as_index=False)[["mttd_s", "mttr_s"]].mean()
            long = moy.melt(id_vars=["scenario", "mode"], var_name="mesure", value_name="secondes")
            long["mesure"] = long["mesure"].map({"mttd_s": "MTTD", "mttr_s": "MTTR"})
            long["mode"] = long["mode"].str.replace("_", " ")
            fig = px.bar(long, x="scenario", y="secondes", color="mesure", barmode="group", pattern_shape="mode",
                         pattern_shape_sequence=["", "/"], color_discrete_map={"MTTD": "#06b6d4", "MTTR": "#ec4899"},
                         text_auto=".0f", template=go.layout.Template(), title="Temps moyens par panne (secondes)")
            fig.update_layout(bargap=0.3)
            fig.update_traces(marker_cornerradius=8)
            st.plotly_chart(v.graphique(fig, theme), width="stretch", theme=None)
            st.markdown("### Toutes les mesures")
            st.markdown(v.tableau(mes), unsafe_allow_html=True)
        st.markdown("### Journal des injections")
        st.markdown(v.tableau(d.journal().iloc[::-1]), unsafe_allow_html=True)
        st.caption(heure())
    page_incidents()
