"""Onglet Agent : diagnostic, approbation, réparation et historique d'audit."""
import json
import os
import subprocess
import sys
import time
from datetime import datetime

import donnees as d
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import visuels as v

AGENT = d.RACINE / "agent"
AUDIT = AGENT / "audit" / "audit.jsonl"
RAPPORTS = AGENT / "reports"
SORTIE = RAPPORTS / "ihm_derniere_execution.log"
KUBECONFIG_AGENT = d.RACINE / "agent.kubeconfig"
ETAPES = {"diagnostic": "diagnostic", "execution": "réparation réelle", "dry-run": "réparation en dry-run",
          "refus": "enregistrement du refus", "auto": "mode automatique"}


def python_agent() -> str:
    """Utilise l'environnement de l'agent (LLM et dépendances), sinon celui de l'interface."""
    for chemin in (AGENT / ".venv" / "Scripts" / "python.exe", AGENT / ".venv" / "bin" / "python"):
        if chemin.exists():
            return str(chemin)
    return sys.executable


def lancer_agent(niveau: str, reel: bool = False, validation: str | None = None,
                 action: str = "", attente_s: float = 0.0, alerte: str = "",
                 fired_at: str = "", interactif: bool = False) -> subprocess.Popen:
    """Démarre l'agent en arrière-plan sous son identité RBAC et écrit sa sortie dans un journal."""
    if not KUBECONFIG_AGENT.exists():
        raise FileNotFoundError("agent.kubeconfig est absent. Génère le kubeconfig RBAC avant de lancer l'agent.")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    env["PYTHONUNBUFFERED"] = "1"
    env["KUBECONFIG"] = str(KUBECONFIG_AGENT)
    for cle in ("SRE_VALIDATION", "SRE_ACTION_APPROUVEE", "SRE_ALERTE_APPROUVEE",
                "SRE_FIRED_AT_APPROUVE", "SRE_ATTENTE_HUMAINE_S"):
        env.pop(cle, None)
    if validation:
        env.update(
            SRE_VALIDATION=validation,
            SRE_ACTION_APPROUVEE=action,
            SRE_ALERTE_APPROUVEE=alerte,
            SRE_FIRED_AT_APPROUVE=fired_at,
            SRE_ATTENTE_HUMAINE_S=f"{attente_s:.1f}",
        )
    RAPPORTS.mkdir(parents=True, exist_ok=True)
    commande = [python_agent(), "main.py", "prometheus", niveau, *(["--reel"] if reel else [])]
    with SORTIE.open("w", encoding="utf-8") as sortie:
        return subprocess.Popen(commande, cwd=AGENT, env=env, stdout=sortie, stderr=subprocess.STDOUT,
                               stdin=subprocess.PIPE if interactif else subprocess.DEVNULL,
                               text=True, encoding="utf-8")


def demarrer(etape: str, proc: subprocess.Popen) -> None:
    st.session_state.update(agent_proc=proc, agent_etape=etape, agent_debut=time.time(), agent_fini=None,
                            agent_auto_validation=None)
    st.rerun()


def en_cours() -> bool:
    proc = st.session_state.get("agent_proc")
    return proc is not None and proc.poll() is None


def entrees_audit() -> list[dict]:
    if not AUDIT.exists():
        return []
    entrees = []
    for texte in AUDIT.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entrees.append(json.loads(texte))
        except json.JSONDecodeError:
            continue
    return entrees


def entree_depuis(debut: float) -> dict | None:
    """Renvoie la décision écrite par le processus démarré à `debut`, si elle existe."""
    entrees = entrees_audit()
    if not entrees:
        return None
    derniere = entrees[-1]
    try:
        heure = datetime.fromisoformat(derniere["horodatage"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return None
    return derniere if heure >= debut - 1 else None


def tableau_audit() -> pd.DataFrame:
    lignes = []
    for e in entrees_audit():
        diag, m = e.get("diagnostic") or {}, e.get("metriques") or {}
        lignes.append({
            "heure (UTC)": str(e.get("horodatage", ""))[5:19].replace("T", " "),
            "alerte": e.get("alerte"), "niveau": e.get("niveau_autonomie"), "mode": e.get("mode_execution"),
            "cause probable": diag.get("cause_probable"),
            "confiance %": round(diag["confiance"] * 100) if diag.get("confiance") is not None else None,
            "action": diag.get("action_proposee"), "risque": diag.get("risque"),
            "décision": e.get("decision"), "validation": e.get("validation"),
            "MTTR (s)": m.get("mttr_s"), "résolu": "oui" if m.get("resolu") else "non",
        })
    return pd.DataFrame(lignes)


@st.fragment(run_every="3s")
def suivi() -> None:
    proc = st.session_state.get("agent_proc")
    if proc is None:
        return
    sortie = SORTIE.read_text(encoding="utf-8", errors="replace") if SORTIE.exists() else ""
    etape = st.session_state["agent_etape"]
    if proc.poll() is None:
        duree = time.time() - st.session_state["agent_debut"]
        with st.status(f"🤖 L'agent travaille : {ETAPES[etape]} · {duree:.0f} s", state="running", expanded=True):
            prompt_validation = "Approuver cette action ? [o/N] :"
            attente_humaine = (etape == "auto" and prompt_validation in sortie
                               and st.session_state.get("agent_auto_validation") is None)
            if attente_humaine:
                st.warning("L'action dépasse les critères du mode automatique. Lis la commande et décide si tu l'approuves.")
                st.code("\n".join(sortie.splitlines()[-12:]))
                approuver, refuser = st.columns(2)
                if approuver.button("✅ Approuver cette action", key="auto_approuver", type="primary"):
                    try:
                        proc.stdin.write("o\n")
                        proc.stdin.flush()
                        proc.stdin.close()
                        st.session_state["agent_auto_validation"] = "accordee"
                        st.rerun()
                    except (OSError, ValueError) as erreur:  # FileNotFoundError, BrokenPipeError inclus
                        st.error(f"Impossible de transmettre l'approbation : {erreur}")
                if refuser.button("❌ Refuser cette action", key="auto_refuser"):
                    try:
                        proc.stdin.write("n\n")
                        proc.stdin.flush()
                        proc.stdin.close()
                        st.session_state["agent_auto_validation"] = "refusee"
                        st.rerun()
                    except (OSError, ValueError) as erreur:  # FileNotFoundError, BrokenPipeError inclus
                        st.error(f"Impossible de transmettre le refus : {erreur}")
            else:
                st.code("\n".join(sortie.splitlines()[-12:]) or "Démarrage de l'agent…")
            if etape == "execution" or st.session_state.get("agent_auto_validation") == "accordee":
                st.caption("Après l'action, l'agent vérifie le retour à la normale (10 minutes au plus).")
        return
    st.session_state.update(agent_proc=None, agent_fini={
        "etape": etape, "code": proc.returncode, "sortie": sortie,
        "entree": entree_depuis(st.session_state["agent_debut"]), "fini_a": time.time()})
    st.rerun()


def proposition(entree: dict) -> None:
    diag = entree["diagnostic"]
    action = diag["action_proposee"]
    c1, c2, c3 = st.columns([1, 2.2, 1])
    c1.markdown(v.carte("Alerte", entree["alerte"], "#ef4444"), unsafe_allow_html=True)
    c2.markdown(v.carte("Cause probable", diag["cause_probable"]), unsafe_allow_html=True)
    c3.markdown(v.carte("Action proposée", f"{action} · risque {diag['risque']}",
                        {"faible": "#10b981", "moyen": "#f59e0b"}.get(diag["risque"], "#ef4444")),
                unsafe_allow_html=True)
    st.progress(diag["confiance"], text=f"Confiance du diagnostic : {diag['confiance']:.0%}")
    if action == "aucune":
        st.info("L'agent ne propose pas d'action sûre. Pour DataDrift, produis le rapport de dérive et informe l'équipe ML. "
                "Pour Crash, Kubernetes a déjà redémarré le conteneur.")
        return

    st.markdown(f"**Commande prévue :** `{entree.get('commande_catalogue') or action}`")
    attente = time.time() - st.session_state["agent_fini"]["fini_a"]
    args = {"action": action, "attente_s": attente, "alerte": str(entree.get("alerte") or ""),
            "fired_at": str(entree.get("fired_at") or "")}
    b1, b2, b3 = st.columns(3, gap="medium")
    if b1.button("✅ Approuver et réparer", key="agent_ok", type="primary", width="stretch"):
        try:
            demarrer("execution", lancer_agent("validation", reel=True, validation="accordee", **args))
        except (OSError, ValueError) as erreur:  # FileNotFoundError, BrokenPipeError inclus
            st.error(f"Impossible de lancer la réparation : {erreur}")
    if b2.button("🧪 Approuver en dry-run", key="agent_dry", width="stretch"):
        try:
            demarrer("dry-run", lancer_agent("validation", validation="accordee", **args))
        except (OSError, ValueError) as erreur:  # FileNotFoundError, BrokenPipeError inclus
            st.error(f"Impossible de lancer l'agent : {erreur}")
    if b3.button("❌ Refuser", key="agent_non", width="stretch"):
        try:
            demarrer("refus", lancer_agent("validation", validation="refusee", **args))
        except (OSError, ValueError) as erreur:  # FileNotFoundError, BrokenPipeError inclus
            st.error(f"Impossible d'enregistrer le refus : {erreur}")
    st.caption("L'agent refait son diagnostic. Il n'exécutera rien si l'alerte ou l'action a changé depuis ton approbation.")


def resultat(entree: dict) -> None:
    diag, m = entree.get("diagnostic") or {}, entree.get("metriques") or {}
    resolu = bool(m.get("resolu"))
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(v.carte("Décision", entree.get("decision") or "—"), unsafe_allow_html=True)
    c2.markdown(v.carte("Validation", entree.get("validation") or "—"), unsafe_allow_html=True)
    c3.markdown(v.carte("Résolu", "oui" if resolu else "non", "#10b981" if resolu else "#ef4444"),
                unsafe_allow_html=True)
    c4.markdown(v.carte("MTTR agent", v.secondes(m.get("mttr_s")), "#ec4899"), unsafe_allow_html=True)
    if entree.get("action"):
        st.markdown(f"**Action :** `{entree['action']}`")
    elif diag.get("action_proposee"):
        st.markdown(f"**Action :** {diag['action_proposee']} non exécutée")


def historique(theme: dict) -> None:
    st.markdown("### 📒 Journal des décisions de l'agent")
    df = tableau_audit()
    if df.empty:
        st.info("Aucune décision dans agent/audit/audit.jsonl : lance un diagnostic.")
        return
    c1, c2, c3 = st.columns(3)
    c1.markdown(v.carte("Décisions", str(len(df))), unsafe_allow_html=True)
    nb_actions = df["mode"].eq("reel").sum() if "mode" in df else 0
    c2.markdown(v.carte("Exécutions réelles", str(nb_actions), "#06b6d4"), unsafe_allow_html=True)
    c3.markdown(v.carte("Refus humains", str((df["validation"] == "refusee").sum()), "#f59e0b"),
                unsafe_allow_html=True)
    comptes = df.fillna({"décision": "—"}).groupby(["alerte", "décision"], as_index=False).size()
    fig = px.bar(comptes, x="alerte", y="size", color="décision", template=go.layout.Template(),
                 title="Décisions de l'agent par alerte", text_auto=True,
                 color_discrete_sequence=["#06b6d4", "#f59e0b", "#ec4899", "#8b5cf6"])
    fig.update_traces(marker_cornerradius=8)
    st.plotly_chart(v.graphique(fig, theme), width="stretch", theme=None)
    st.markdown(v.tableau(df.iloc[::-1].head(20)), unsafe_allow_html=True)
    rapports = sorted(RAPPORTS.glob("*.md"), reverse=True) if RAPPORTS.exists() else []
    if rapports:
        choix = st.selectbox("📄 Rapport d'incident", rapports, format_func=lambda p: p.stem)
        with st.container(border=True):
            st.markdown(choix.read_text(encoding="utf-8", errors="replace"))


def page(theme: dict, mode: str) -> None:
    st.markdown(v.entete("🤖", "Agent SRE", "Diagnostic, validation humaine, réparation vérifiée et journal d'audit",
                         "#0891b2,#6366f1"), unsafe_allow_html=True)
    etat = d.alertes()
    actives = [nom for nom, a in (etat or {}).items() if a["etat"] == "firing"]
    occupe = en_cours()
    c1, c2, c3 = st.columns(3)
    c1.markdown(v.carte("Alertes FIRING", "Prometheus ?" if etat is None else (", ".join(actives) or "aucune"),
                        "#ef4444" if actives else "#10b981"), unsafe_allow_html=True)
    identite = "sre-agent (RBAC) prête" if KUBECONFIG_AGENT.exists() else "kubeconfig RBAC manquant"
    c2.markdown(v.carte("Identité kubectl", identite, "#06b6d4"), unsafe_allow_html=True)
    c3.markdown(v.carte("Agent", "en cours…" if occupe else "prêt", "#f59e0b" if occupe else "#10b981"),
                unsafe_allow_html=True)

    if mode != "Avec agent":
        st.info("Choisis « Avec agent » dans la barre latérale pour piloter l'agent ici.")
    else:
        if not KUBECONFIG_AGENT.exists():
            st.warning("Génère `agent.kubeconfig` avec l'identité RBAC de l'agent avant de démarrer.")
        b1, b2 = st.columns(2, gap="medium")
        if b1.button("🔍 Diagnostiquer l'alerte active", key="agent_diag", type="primary", width="stretch",
                     disabled=occupe or not actives or not KUBECONFIG_AGENT.exists()):
            try:
                demarrer("diagnostic", lancer_agent("suggestion"))
            except (OSError, ValueError) as erreur:  # FileNotFoundError, BrokenPipeError inclus
                st.error(f"Impossible de démarrer l'agent : {erreur}")
        if b2.button("⚡ Mode automatique", key="agent_auto", width="stretch",
                     disabled=occupe or not actives or not KUBECONFIG_AGENT.exists()):
            try:
                demarrer("auto", lancer_agent("automatique", reel=True, interactif=True))
            except (OSError, ValueError) as erreur:  # FileNotFoundError, BrokenPipeError inclus
                st.error(f"Impossible de démarrer l'agent : {erreur}")
        st.caption("Le diagnostic ne modifie rien. En automatique, l'agent agit seul uniquement pour une action "
                   "à risque faible et une confiance d'au moins 80 % ; sinon, il te demande dans cet onglet.")
        suivi()
        fini = st.session_state.get("agent_fini")
        if fini and not occupe:
            entree = fini["entree"]
            if entree is None:
                st.warning("L'agent n'a pas enregistré de décision. Consulte sa sortie pour voir l'erreur.")
            elif fini["etape"] == "diagnostic":
                proposition(entree)
            else:
                resultat(entree)
            with st.expander("Sortie complète de l'agent"):
                st.code(fini["sortie"] or "(vide)")
    historique(theme)
