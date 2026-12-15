"""Visuels de SkyPulse Ops : thèmes clair/sombre, ciel animé, schéma animé, cartes, tableau des départs."""
import pandas as pd

THEMES = {
    "sombre": {"fond": "radial-gradient(circle at 15% 0%, #2a1060 0%, #0b1033 45%, #050816 100%)",
               "barre": "linear-gradient(180deg, #120a3a, #07122e)", "texte": "#eef2ff", "doux": "#a5b4fc",
               "carte": "#ffffff0d", "bord": "#ffffff1f", "ligne": "#ffffff14", "eteint": "#ffffff33",
               "grille": "rgba(255,255,255,0.10)", "axe": "rgba(255,255,255,0.25)"},
    "clair": {"fond": "radial-gradient(circle at 15% 0%, #ede9fe 0%, #f5f7ff 45%, #ffffff 100%)",
              "barre": "linear-gradient(180deg, #f3e8ff, #e0f2fe)", "texte": "#1e1b4b", "doux": "#6d28d9",
              "carte": "#ffffffcc", "bord": "#e4e0f5", "ligne": "#ece9f7", "eteint": "#c4b5fd",
              "grille": "#e9e5f5", "axe": "#c4b5fd"},
}


def graphique(fig, t: dict):
    """Habille un graphique Plotly aux couleurs du thème, sans modèle (template) partagé entre les fils d'exécution."""
    axes = {"gridcolor": t["grille"], "zerolinecolor": t["axe"], "linecolor": t["axe"], "title_text": "", "automargin": True}
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", legend_title_text="",
                      font={"family": "Outfit, sans-serif", "color": t["texte"]}, hoverlabel={"font_family": "Outfit"})
    fig.update_xaxes(**axes)
    fig.update_yaxes(**axes)
    return fig


def css(t: dict) -> str:
    return f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;600;800&display=swap');
html, body, .stApp, .stMarkdown, .stButton button, label {{ font-family: 'Outfit', sans-serif; }}
.stApp {{ background: {t['fond']}; color: {t['texte']}; }}
.stApp p, .stApp label, .stApp span, .stApp li, [data-testid="stCaptionContainer"] {{ color: {t['texte']}; }}
[data-testid="stSidebar"] {{ background: {t['barre']}; border-right: 1px solid {t['bord']}; }}
[data-testid="stHeader"] {{ background: transparent; }}
h1, h2, h3 {{ color: {t['texte']} !important; }}
.block-container {{ padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1500px; }}
/* Onglets : une barre de boutons de même largeur, sans le soulignement rouge d'origine */
.stTabs [role="tablist"] {{ width: 100%; gap: 8px; padding: 6px; background: {t['carte']}; border: 1px solid {t['bord']};
  border-radius: 18px; box-shadow: 0 8px 30px #7c3aed14; }}
.stTabs [data-testid="stTab"] {{ flex: 1; display: flex; align-items: center; justify-content: center; height: 50px; border-radius: 13px; background: transparent;
  transition: all .2s ease; }}
.stTabs [data-testid="stTab"] p {{ font-size: 16px; font-weight: 600; }}
.stTabs [data-testid="stTab"]:hover {{ background: {t['ligne']}; transform: translateY(-1px); }}
.stTabs [data-testid="stTab"][aria-selected="true"] {{ background: linear-gradient(90deg, #7c3aed, #ec4899, #f97316); box-shadow: 0 6px 18px #ec489955; }}
.stTabs [aria-selected="true"] p {{ color: #fff !important; }}
.stTabs .react-aria-SelectionIndicator {{ display: none; }}
.stTabs [role="tabpanel"] {{ padding-top: 22px; }}
/* Boutons : même hauteur partout ; primaire = dégradé, secondaire = verre ; couleurs selon l'action */
.stButton button, .stLinkButton a {{ min-height: 48px; border-radius: 13px; font-weight: 600; letter-spacing: .2px;
  transition: transform .15s ease, box-shadow .15s ease, filter .15s ease; }}
.stButton button p, .stLinkButton a p {{ font-size: 15px; }}
.stButton button:hover, .stLinkButton a:hover {{ transform: translateY(-2px); filter: brightness(1.08); }}
.stButton button:active {{ transform: scale(.98); }}
.stButton button:disabled {{ opacity: .35; filter: grayscale(.7); cursor: not-allowed; transform: none; box-shadow: none; }}
button[data-testid="stBaseButton-primary"], .stLinkButton a {{ border: 0; color: #fff;
  background: linear-gradient(135deg, #7c3aed, #db2777); box-shadow: 0 6px 20px #db277744; }}
button[data-testid="stBaseButton-primary"] p, .stLinkButton a p {{ color: #fff !important; }}
button[data-testid="stBaseButton-secondary"] {{ background: {t['carte']}; border: 1px solid {t['bord']}; }}
button[data-testid="stBaseButton-secondary"]:hover {{ border-color: #ec4899; color: #ec4899; }}
.st-key-retablir button {{ background: linear-gradient(135deg, #059669, #10b981) !important; box-shadow: 0 6px 20px #10b98155 !important; border: 0 !important; }}
.st-key-agent button {{ background: linear-gradient(135deg, #0891b2, #6366f1) !important; box-shadow: 0 6px 20px #06b6d455 !important; border: 0 !important; }}
.st-key-retablir button p, .st-key-agent button p {{ color: #fff !important; }}
button[data-variant="segmented_control"] {{ min-height: 44px; background: {t['carte']} !important; border-color: {t['bord']} !important; }}
button[data-variant="segmented_control"] p, button[data-variant="segmented_control"] span {{ color: {t['texte']} !important; }}
button[data-variant="segmented_control"][aria-checked="true"] {{ background: linear-gradient(90deg, #7c3aed, #ec4899) !important; }}
button[data-variant="segmented_control"][aria-checked="true"] p {{ color: #fff !important; }}
/* Cartes de pannes : le bouton est dans la carte, avec la couleur de la panne en haut */
[class*="st-key-panne_"] {{ background: {t['carte']}; border: 1px solid {t['bord']} !important; border-radius: 20px !important;
  padding: 18px 16px 16px !important; text-align: center; transition: transform .2s ease, box-shadow .2s ease;
  animation: monte .6s ease both; }}
[class*="st-key-panne_"]:hover {{ transform: translateY(-4px); box-shadow: 0 14px 34px #7c3aed33; }}
.st-key-panne_crash {{ border-top: 4px solid #ef4444 !important; }} .st-key-panne_erreurs {{ border-top: 4px solid #f59e0b !important; }}
.st-key-panne_cpu {{ border-top: 4px solid #f97316 !important; }} .st-key-panne_memoire {{ border-top: 4px solid #8b5cf6 !important; }}
.st-key-panne_derive {{ border-top: 4px solid #06b6d4 !important; }}
.panne-icone {{ font-size: 40px; line-height: 1; }} .panne-titre {{ font-size: 19px; font-weight: 800; margin-top: 6px; }}
.panne-desc {{ font-size: 13px; color: {t['doux']} !important; min-height: 38px; }}
.panne-alerte {{ display: inline-block; margin: 6px 0 4px; padding: 2px 10px; border-radius: 999px; font-size: 11px;
  font-weight: 700; background: {t['ligne']}; font-family: 'Courier New', monospace; }}
/* En-tête de chaque page */
.entete {{ display: flex; align-items: center; gap: 18px; padding: 18px 22px; margin-bottom: 18px; border-radius: 20px;
  background: {t['carte']}; border: 1px solid {t['bord']}; box-shadow: 0 8px 30px #7c3aed14; animation: monte .5s ease both; }}
.entete .pastille-icone {{ width: 56px; height: 56px; flex: none; border-radius: 16px; display: grid; place-items: center;
  font-size: 28px; box-shadow: 0 8px 20px #00000033; }}
.entete .titre {{ font-size: 26px; font-weight: 800; line-height: 1.1; }}
.entete .sous {{ font-size: 14px; color: {t['doux']} !important; margin-top: 4px; }}
.entete .direct {{ margin-left: auto; padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 700;
  background: #10b98122; color: #10b981 !important; white-space: nowrap; }}
.entete .direct::before {{ content: "●"; margin-right: 6px; animation: clignote 1.6s infinite; }}
.carte {{ background: {t['carte']}; border: 1px solid {t['bord']}; border-radius: 18px; padding: 16px 18px;
  backdrop-filter: blur(8px); box-shadow: 0 8px 30px #7c3aed14; animation: monte .6s ease both; }}
.carte small {{ color: {t['doux']}; font-size: 13px; }} .carte .val {{ font-size: 30px; font-weight: 800; margin-top: 2px; }}
.degrade {{ background: linear-gradient(90deg, #06b6d4, #8b5cf6, #ec4899); -webkit-background-clip: text; color: transparent !important; }}
.badge {{ padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; }}
.firing {{ background: #ef444433; color: #ef4444 !important; animation: clignote 1.2s infinite; }}
.pending {{ background: #f59e0b33; color: #d97706 !important; }} .ok {{ background: #10b98133; color: #059669 !important; }}
.tableau {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
.tableau th {{ text-align: left; padding: 8px 10px; color: {t['doux']}; border-bottom: 2px solid {t['bord']}; }}
.tableau td {{ padding: 8px 10px; border-bottom: 1px solid {t['ligne']}; color: {t['texte']}; }}
.defile {{ max-height: 380px; overflow-y: auto; border-radius: 14px; }}
.depart {{ font-family: 'Courier New', monospace; font-weight: 700; letter-spacing: 1px; }}
.vol {{ color: #f59e0b !important; }}
@keyframes monte {{ from {{ opacity: 0; transform: translateY(12px); }} to {{ opacity: 1; transform: none; }} }}
@keyframes clignote {{ 50% {{ opacity: .45; }} }}
</style>"""


AVION = ("M2 0 L-6 -1.2 L-9 -7 L-11 -7 L-9.5 -1.2 L-14 -1 L-16 -4 L-17.5 -4 L-16.5 0 L-17.5 4 L-16 4 L-14 1 "
         "L-9.5 1.2 L-11 7 L-9 7 L-6 1.2 Z")


def ciel(clair: bool) -> str:
    """Bandeau d'accueil : ciel en dégradé, nuages, deux avions animés, aéroports qui émettent des ondes."""
    haut, milieu, bas = ("#38bdf8", "#a78bfa", "#fb923c") if clair else ("#1e1b6b", "#7c3aed", "#f97316")
    return f"""
<svg viewBox="0 0 1200 300" width="100%" style="border-radius:24px;display:block;font-family:Outfit,sans-serif">
 <defs><linearGradient id="ciel" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{haut}"/>
  <stop offset=".55" stop-color="{milieu}"/><stop offset="1" stop-color="{bas}"/></linearGradient>
  <radialGradient id="soleil"><stop offset="0" stop-color="#fde68a"/><stop offset="1" stop-color="#fde68a" stop-opacity="0"/></radialGradient></defs>
 <rect width="1200" height="300" fill="url(#ciel)"/><circle cx="1050" cy="250" r="140" fill="url(#soleil)" opacity=".7"/>
 <g fill="#fff" opacity="{'.0' if clair else '.8'}"><circle cx="80" cy="40" r="1.4"/><circle cx="260" cy="70" r="1"/>
  <circle cx="420" cy="30" r="1.5"/><circle cx="610" cy="60" r="1"/><circle cx="160" cy="120" r="1.2"/></g>
 <g fill="#fff" opacity=".22">
  <ellipse cx="200" cy="230" rx="120" ry="22"><animate attributeName="cx" values="-150;1350" dur="38s" repeatCount="indefinite"/></ellipse>
  <ellipse cx="700" cy="200" rx="160" ry="26"><animate attributeName="cx" values="300;1500;-200;300" dur="55s" repeatCount="indefinite"/></ellipse>
  <ellipse cx="900" cy="60" rx="90" ry="14"><animate attributeName="cx" values="1300;-100" dur="45s" repeatCount="indefinite"/></ellipse></g>
 <path id="route" d="M140 245 C 420 20, 780 20, 1060 175" fill="none" stroke="#fff" stroke-opacity=".8" stroke-width="2.5"
  stroke-dasharray="8 9"><animate attributeName="stroke-dashoffset" values="0;-34" dur="1.2s" repeatCount="indefinite"/></path>
 <g><circle cx="140" cy="245" r="7" fill="#22d3ee"/><circle cx="140" cy="245" r="7" fill="none" stroke="#fff">
  <animate attributeName="r" values="7;28" dur="2s" repeatCount="indefinite"/><animate attributeName="opacity" values="1;0" dur="2s" repeatCount="indefinite"/></circle>
  <text x="122" y="282" fill="#fff" font-size="20" font-weight="800">JFK</text></g>
 <g><circle cx="1060" cy="175" r="7" fill="#f472b6"/><circle cx="1060" cy="175" r="7" fill="none" stroke="#fff">
  <animate attributeName="r" values="7;28" dur="2s" begin="1s" repeatCount="indefinite"/><animate attributeName="opacity" values="1;0" dur="2s" begin="1s" repeatCount="indefinite"/></circle>
  <text x="1040" y="212" fill="#fff" font-size="20" font-weight="800">LAX</text></g>
 <g><path d="{AVION}" fill="#fff" transform="scale(2.6)"/><animateMotion dur="9s" repeatCount="indefinite" rotate="auto"><mpath href="#route"/></animateMotion></g>
 <g opacity=".45"><path d="{AVION}" fill="#fff" transform="scale(1.3)"/><animateMotion dur="22s" repeatCount="indefinite" rotate="auto" path="M-40 130 C 400 90, 800 150, 1240 100"/></g>
 <text x="50" y="72" fill="#fff" font-size="42" font-weight="800">SkyPulse Ops</text>
 <text x="52" y="106" fill="#fff" font-size="18" opacity=".9">Prédiction des retards de vols · supervision · agent SRE</text>
</svg>"""


def schema(mode: str, t: dict) -> str:
    """Chaîne détection → réparation ; le chemin actif (opératrice ou agent) est animé."""
    agent = mode == "Avec agent"
    svg = [('<svg viewBox="0 0 1200 250" width="100%" style="font-family:Outfit,sans-serif">'
            '<defs><linearGradient id="b" x1="0" x2="1"><stop offset="0" stop-color="#7c3aed"/>'
            '<stop offset="1" stop-color="#db2777"/></linearGradient></defs>')]
    for x, titre, sous in [(20, "✈ Trafic", "8 vols/s"), (215, "SkyPulse API", "2 Pods K8s"),
                           (410, "Prometheus", "métriques"), (605, "Alerte", "FIRING")]:
        svg.append(f'<rect x="{x}" y="85" width="165" height="76" rx="16" fill="url(#b)"/>'
                   f'<text x="{x + 82}" y="118" text-anchor="middle" fill="#fff" font-size="19" font-weight="800">{titre}</text>'
                   f'<text x="{x + 82}" y="143" text-anchor="middle" fill="#fde7f3" font-size="14">{sous}</text>')
    for x in (185, 380, 575):
        svg.append(f'<path d="M{x} 123 L{x + 30} 123" stroke="{t["doux"]}" stroke-width="3"/><circle r="5" fill="#06b6d4">'
                   f'<animateMotion dur="1s" repeatCount="indefinite" path="M{x} 123 L{x + 30} 123"/></circle>')
    for y, nom, actif in ((40, "👩‍💻 Opératrice", not agent), (190, "🤖 Agent SRE (LLM)", agent)):
        c = "#ec4899" if actif else t["eteint"]
        chemin = f"M770 123 C 820 123, 820 {y + 12}, 870 {y + 12}"
        svg.append(f'<path d="{chemin}" fill="none" stroke="{c}" stroke-width="3"/>'
                   f'<rect x="870" y="{y - 14}" width="170" height="52" rx="14" fill="{c if actif else t["carte"]}" stroke="{c}"/>'
                   f'<text x="955" y="{y + 18}" text-anchor="middle" fill="{"#fff" if actif else t["texte"]}" '
                   f'font-size="16" font-weight="700">{nom}</text>')
        if actif:
            svg.append(f'<circle r="6" fill="#fbbf24"><animateMotion dur="1.4s" repeatCount="indefinite" path="{chemin}"/></circle>'
                       f'<path d="M1040 {y + 12} C 1090 {y + 12}, 1090 123, 1120 123" fill="none" stroke="{c}" stroke-width="3"/>')
    svg.append('<rect x="1100" y="95" width="95" height="56" rx="14" fill="#10b981"/>'
               '<text x="1147" y="128" text-anchor="middle" fill="#fff" font-size="15" font-weight="800">Réparé ✓</text></svg>')
    return "".join(svg)


def entete(icone: str, titre: str, sous_titre: str, couleurs: str, direct: str = "") -> str:
    """En-tête d'une page : pastille colorée, titre, sous-titre et, à droite, un badge « en direct »."""
    badge = f"<div class='direct'>{direct}</div>" if direct else ""
    return (f"<div class='entete'><div class='pastille-icone' style='background:linear-gradient(135deg,{couleurs})'>"
            f"{icone}</div><div><div class='titre'>{titre}</div><div class='sous'>{sous_titre}</div></div>{badge}</div>")


def carte(titre: str, valeur: str, couleur: str = "inherit") -> str:
    return f'<div class="carte"><small>{titre}</small><div class="val" style="color:{couleur}">{valeur}</div></div>'


def statut_vol(statut: str) -> tuple[str, str]:
    """Statut d'une mesure traduit en statut de vol, comme sur un tableau des départs."""
    if statut == "ok":
        return "À L'HEURE", "ok"
    if statut.startswith(("écartée", "exclue")):
        return "DÉROUTÉ", "pending"
    if statut == "non détectée":
        return "ANNULÉ", "firing"
    return "RETARDÉ", "pending"


def secondes(valeur) -> str:
    """« 120 s », ou « — » si la valeur manque (NaN)."""
    return "—" if pd.isna(valeur) else f"{int(valeur)} s"


def tableau_departs(mesures) -> str:
    """Les incidents affichés comme les départs d'un aéroport (le plus récent en haut)."""
    lignes = []
    for i, m in enumerate(mesures.iloc[::-1].itertuples()):
        texte, classe = statut_vol(str(m.statut))
        date = str(m.injection_utc)  # 2026-12-15 09:32:22 -> 15/12 09:32
        heure = f"{date[8:10]}/{date[5:7]} {date[11:16]}"
        lignes.append(f"<tr><td>{heure}</td><td class='vol'>SP-{200 + len(mesures) - i}</td>"
                      f"<td>{str(m.scenario).upper()}</td><td>{m.alerte}</td>"
                      f"<td>{secondes(m.mttd_s)}</td><td>{secondes(m.mttr_s)}</td>"
                      f"<td><span class='badge {classe}'>{texte}</span></td></tr>")
    return ("<div class='carte defile'><table class='tableau depart'><tr><th>DATE</th><th>VOL</th><th>PANNE</th>"
            "<th>ALERTE</th><th>MTTD</th><th>MTTR</th><th>STATUT</th></tr>" + "".join(lignes) + "</table></div>")


def tableau(df) -> str:
    """Tableau HTML lisible dans les deux thèmes."""
    df = df.copy()
    for col in df.select_dtypes("number"):
        df[col] = df[col].apply(lambda x: "" if pd.isna(x) else f"{x:.0f}" if float(x).is_integer() else f"{x:.3g}")
    return "<div class='carte defile'>" + df.to_html(index=False, classes="tableau", border=0, na_rep="") + "</div>"
