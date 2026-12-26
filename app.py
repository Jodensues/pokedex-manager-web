from datetime import datetime
import pandas as pd
import streamlit as st
from db_supabase import charger_table, upsert_donnees, supprimer_ligne, supprimer_par_liste
from sauvegarde_export import (
    creer_sauvegarde_db,
    generer_excel_complet,
    generer_backup_json,
    restaurer_backup_json,
    verifier_integrite_db,
    charger_config_sauvegarde,
    enregistrer_config_sauvegarde,
)
from audit_coherence import (
    journaliser_action,
    lire_derniers_logs,
    detecter_doublons_informatiques,
    fusionner_doublons_informatiques,
    executer_audit_coherence,
)
from import_extension import afficher_module_import_extension, obtenir_chemin_symbole
from graphiques_cotes import afficher_module_graphiques
from bilan_maj_prix import afficher_module_maj_prix
from visuels_cartes import afficher_carte_visuelle
from regles_pokemon import (
    label_seconde_version,
    carte_a_seconde_version,
    calculer_emplacement_classeur,
    TYPES_VARIANTES_SPECIALES,
)
from classeurs_rangement import charger_config_classeurs, afficher_panneau_classeur_extension
from wishlist_radar import afficher_alerte_radar_ouverture, afficher_panneau_gestion_wishlist
from vue_globale import afficher_module_vue_globale

st.set_page_config(page_title="Pokédex Manager", page_icon="🔴", layout="wide")

def verifier_mot_de_passe() -> bool:
    mot_de_passe_attendu = st.secrets.get("APP_PASSWORD", "")
    if not mot_de_passe_attendu:
        return True
    if st.session_state.get("authentifie", False):
        return True

    st.markdown("""
    <div style="max-width:420px; margin:4rem auto 1rem auto; background:linear-gradient(145deg,#1A2235,#0F172A); padding:1.8rem; border-radius:16px; border:1.5px solid #E3350D; box-shadow:0 0 25px rgba(227,53,13,0.35); text-align:center;">
        <h2 style="color:#FFFFFF; margin-top:0;">🔴 Pokédex Manager</h2>
        <p style="color:#7DD3FC; font-size:0.95rem;">Accès privé sécurisé — Saisissez votre mot de passe</p>
    </div>
    """, unsafe_allow_html=True)
    _, col_c, _ = st.columns([1, 1.2, 1])
    with col_c:
        mdp = st.text_input("Mot de passe", type="password", key="input_mdp_login")
        if st.button("🔓 Se connecter", type="primary", use_container_width=True):
            if mdp == mot_de_passe_attendu:
                st.session_state["authentifie"] = True
                st.rerun()
            else:
                st.error("❌ Mot de passe incorrect.")
    return False

if not verifier_mot_de_passe():
    st.stop()

DB_PATH = "supabase"
intact_db, msg_db = verifier_integrite_db(DB_PATH)
if not intact_db:
    st.error(f"🚨 Alerte connexion Supabase : {msg_db}. Vérifiez vos clés dans secrets.toml !")

if "mode_focus" not in st.session_state:
    st.session_state["mode_focus"] = False

st.markdown("""
<style>
    /* Décor de fond immersif : Nuit étoilée au Mont Couronné & Légendaires */
    /* Décor de fond immersif : Nuit étoilée, Mont Couronné & Pokéball lumineuse */
    .stApp {
        background-color: #080C17 !important;
        background-image:
            radial-gradient(circle at 85% 15%, rgba(250, 204, 21, 0.22) 0%, transparent 30%),
            radial-gradient(circle at 15% 20%, rgba(56, 189, 248, 0.22) 0%, transparent 38%),
            radial-gradient(circle at 50% 85%, rgba(227, 53, 13, 0.18) 0%, transparent 45%),
            repeating-linear-gradient(135deg, rgba(255, 255, 255, 0.015) 0px, rgba(255, 255, 255, 0.015) 2px, transparent 2px, transparent 14px) !important;
        color: #F8FAFC !important;
    }
    .block-container { padding-top: 1.6rem !important; padding-bottom: 1.8rem !important; }

    /* Bannière Pokédex Ligue Pokémon */
    .pokedex-banner {
        background: linear-gradient(125deg, rgba(220, 38, 38, 0.92) 0%, rgba(153, 27, 27, 0.92) 38%, rgba(15, 23, 42, 0.94) 42%, rgba(23, 37, 84, 0.94) 100%);
        backdrop-filter: blur(12px);
        padding: 0.95rem 1.5rem;
        border-radius: 18px;
        color: #FFFFFF;
        margin-bottom: 1rem;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.55), 0 0 20px rgba(227, 53, 13, 0.3);
        border: 2px solid #F59E0B;
        display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px;
    }
    .pokedex-left { display: flex; align-items: center; gap: 15px; }
    .pokedex-lens {
        width: 44px; height: 44px; border-radius: 50%;
        background: radial-gradient(circle at 32% 30%, #BAE6FD 0%, #0EA5E9 50%, #0369A1 100%);
        border: 3.5px solid #FFFFFF;
        box-shadow: 0 0 18px #38BDF8, inset 0 -4px 8px rgba(0, 0, 0, 0.45);
        flex-shrink: 0;
    }
    .pokedex-leds { display: flex; gap: 7px; margin-bottom: 4px; }
    .led { width: 10px; height: 10px; border-radius: 50%; display: inline-block; border: 1px solid rgba(255,255,255,0.5); }
    .led-r { background: #FF4D4D; box-shadow: 0 0 8px #FF4D4D; }
    .led-y { background: #FACC15; box-shadow: 0 0 8px #FACC15; }
    .led-g { background: #4ADE80; box-shadow: 0 0 8px #4ADE80; }
    .pokedex-banner h1 { color: #FFFFFF !important; margin: 0; font-size: 1.7rem; font-weight: 800; letter-spacing: 0.6px; text-shadow: 0 2px 10px rgba(0,0,0,0.7); }
    .pokedex-badge {
        background: rgba(15, 23, 42, 0.85);
        border: 1.5px solid #F59E0B;
        color: #FDE68A; padding: 6px 14px; border-radius: 999px; font-weight: 700; font-size: 0.86rem;
        box-shadow: 0 0 12px rgba(245, 158, 11, 0.25);
    }

    /* Cartes KPI façon Stats de Carte Pokémon */
    div[data-testid="stMetric"] {
        background: linear-gradient(155deg, rgba(30, 41, 59, 0.92), rgba(15, 23, 42, 0.96)) !important;
        border: 1.5px solid rgba(245, 158, 11, 0.45) !important;
        border-top: 4px solid #E3350D !important;
        border-radius: 14px !important; padding: 10px 14px !important;
        box-shadow: 0 6px 18px rgba(0, 0, 0, 0.45);
        transition: transform 0.2s ease, border-color 0.2s ease;
    }
    div[data-testid="stMetric"]:hover { transform: translateY(-3px); border-color: #FACC15 !important; }
    div[data-testid="stMetricLabel"] p { color: #FDE68A !important; font-size: 0.78rem !important; font-weight: 700 !important; text-transform: uppercase; letter-spacing: 0.5px; }
    div[data-testid="stMetricValue"] div { color: #FFFFFF !important; font-size: 1.35rem !important; font-weight: 800 !important; }
    /* Navigation ludique : Onglets façon Badges d'Arène / Cartes d'action */
    .stTabs [data-baseweb="tab-list"] {
        gap: 10px;
        background: rgba(15, 23, 42, 0.88);
        padding: 10px;
        border-radius: 16px;
        border: 1.5px solid rgba(56, 189, 248, 0.35);
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
        overflow-x: auto;
    }
    .stTabs [data-baseweb="tab"] {
        flex: 1;
        justify-content: center;
        align-items: center;
        min-height: 58px;
        background: linear-gradient(160deg, #1E293B 0%, #0F172A 100%) !important;
        border-radius: 12px !important;
        padding: 10px 14px !important;
        color: #E2E8F0 !important;
        border: 1.5px solid #334155 !important;
        box-shadow: 0 4px 10px rgba(0, 0, 0, 0.35);
        transition: all 0.2s ease;
    }
    .stTabs [data-baseweb="tab"]:hover {
        transform: translateY(-2px);
        border-color: #38BDF8 !important;
        background: linear-gradient(160deg, #1E3A8A 0%, #0F172A 100%) !important;
        color: #FFFFFF !important;
    }
    button[data-baseweb="tab"], button[data-baseweb="tab"] * {
        font-size: 1.02rem !important;
        font-weight: 800 !important;
        letter-spacing: 0.3px;
    }
    /* Onglet actif : Style Master Ball / Or Légendaire */
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg, #E3350D 0%, #B91C1C 65%, #7F1D1D 100%) !important;
        color: #FFFFFF !important;
        border: 2px solid #FACC15 !important;
        box-shadow: 0 0 18px rgba(250, 204, 21, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.3) !important;
        transform: translateY(-2px);
    }

    /* Forcer le mode sombre sur les menus déroulants, champs et tableaux */
    div[data-baseweb="select"] > div, div[data-baseweb="input"] > div, input, textarea {
        background-color: #161E31 !important;
        color: #F8FAFC !important;
        border-color: rgba(56, 189, 248, 0.4) !important;
        border-radius: 10px !important;
    }
    ul[data-baseweb="menu"] {
        background-color: #161E31 !important;
        color: #F8FAFC !important;
    }
    div[data-testid="stDataFrame"], div[data-testid="stDataEditor"] {
        background-color: #131B2E !important;
        border-radius: 14px !important;
        border: 1.5px solid rgba(56, 189, 248, 0.35) !important;
        padding: 4px;
    }

    /* Titres et panneaux dépliables */
    h2, h3 { color: #FDE68A !important; border-left: 4px solid #E3350D; padding-left: 12px; }
    h4, h5 { color: #7DD3FC !important; }
    div[data-testid="stExpander"] {
        background: rgba(19, 27, 46, 0.9) !important;
        border: 1px solid rgba(245, 158, 11, 0.35) !important;
        border-radius: 14px !important;
    }
    button[kind="primary"] {
        background: linear-gradient(135deg, #E3350D 0%, #991B1B 100%) !important;
        border: 1.5px solid #FACC15 !important;
        color: #FFFFFF !important; font-weight: 800 !important; border-radius: 10px !important;
    }
    div[data-testid="stProgress"] > div > div > div {
        background: linear-gradient(90deg, #E3350D 0%, #FACC15 55%, #38BDF8 100%) !important;
    }

    /* Cartes d'accueil Hub façon Cartes Dresseur */
    .hub-card {
        background: linear-gradient(145deg, rgba(30, 41, 59, 0.92), rgba(15, 23, 42, 0.96));
        border: 1.5px solid rgba(245, 158, 11, 0.35);
        border-left: 5px solid #E3350D;
        border-radius: 14px; padding: 1rem 1.15rem; margin-bottom: 0.75rem;
        height: 118px !important; box-sizing: border-box;
        display: flex; flex-direction: column; justify-content: center;
        box-shadow: 0 6px 18px rgba(0, 0, 0, 0.4);
        transition: transform 0.2s ease, border-color 0.2s ease;
    }
    .hub-card:hover { transform: translateY(-3px); border-color: #FACC15; }
    .hub-card h4 { color: #FACC15 !important; margin: 0 0 0.3rem 0; font-size: 1.05rem; }
    .hub-card p { color: #E2E8F0; font-size: 0.88rem; margin: 0; }
</style>
""", unsafe_allow_html=True)

def cle_tri_naturel(num_str):
    import re
    txt = str(num_str or "").strip().lower()
    if "/" in txt:
        txt = txt.split("/")[0].strip()
    m_num = re.match(r"^(\d+)(.*)$", txt)
    if m_num:
        return (0, int(m_num.group(1)), m_num.group(2).strip())
    m_pref = re.match(r"^([a-z]+)(\d+)(.*)$", txt)
    if m_pref:
        return (1, int(m_pref.group(2)), m_pref.group(1) + m_pref.group(3).strip())
    return (2, 999999, txt)

def charger_donnees():
    df = charger_table("cartes")
    df_hist = charger_table("historique")

    if df.empty:
        df = pd.DataFrame(columns=[
            "IdProduct", "Serie", "Extension", "Numero", "Total", "Nom",
            "Coll. Standard", "Coll. Reverse", "Dbles Standard", "Dbles Reverse",
            "Cote Standard", "Cote Reverse", "a_remplacer", "Coll_Speciale",
            "Type_Speciale", "Cote_Speciale"
        ])
    if df_hist.empty:
        df_hist = pd.DataFrame(columns=["IdProduct", "Date", "Cote_Std", "Cote_Rev"])

    for col_def, val_def in [("a_remplacer", 0), ("Coll_Speciale", 0), ("Type_Speciale", ""), ("Cote_Speciale", 0.0)]:
        if col_def not in df.columns:
            df[col_def] = val_def

    df["a_remplacer"] = df["a_remplacer"].fillna(0).astype(int)
    df["Coll_Speciale"] = df["Coll_Speciale"].fillna(0).astype(int)
    df["Type_Speciale"] = df["Type_Speciale"].fillna("").astype(str)
    df["Cote_Speciale"] = df["Cote_Speciale"].fillna(0.0).astype(float)

    cote_spe_eff = df["Cote_Speciale"].where(df["Cote_Speciale"] > 0, df["Cote Standard"])
    df["Possedee_Unique"] = ((df["Coll. Standard"] > 0) | (df["Coll. Reverse"] > 0) | (df["Coll_Speciale"] > 0)).astype(int)
    df["Val_Coll_Std"] = (df["Coll. Standard"] > 0).astype(int) * df["Cote Standard"]
    df["Val_Coll_Rev"] = (df["Coll. Reverse"] > 0).astype(int) * df["Cote Reverse"]
    df["Val_Coll_Spe"] = (df["Coll_Speciale"] > 0).astype(int) * cote_spe_eff
    df["Valeur_Collection"] = df["Val_Coll_Std"] + df["Val_Coll_Rev"] + df["Val_Coll_Spe"]
    df["Valeur_Doubles"] = (df["Dbles Standard"] * df["Cote Standard"]) + (df["Dbles Reverse"] * df["Cote Reverse"])

    df["Alerte"] = (
        ((df["Dbles Standard"] > 0) & (df["Coll. Standard"] == 0)) |
        ((df["Dbles Reverse"] > 0) & (df["Coll. Reverse"] == 0))
    )

    df["Evol_Std"] = 0.0
    df["Evol_Rev"] = 0.0
    if not df_hist.empty:
        dates = sorted(df_hist["Date"].dropna().unique())
        if len(dates) >= 2:
            date_ref = dates[-2]
            hist_ref = df_hist[df_hist["Date"] == date_ref].drop_duplicates(subset=["IdProduct"], keep="last")
            df = df.merge(hist_ref[["IdProduct", "Cote_Std", "Cote_Rev"]], on="IdProduct", how="left")
            df["Evol_Std"] = df.apply(
                lambda r: (r["Cote Standard"] - r["Cote_Std"]) if (pd.notna(r["Cote_Std"]) and r["Cote_Std"] > 0 and r["Cote Standard"] > 0) else 0.0,
                axis=1
            )
            df["Evol_Rev"] = df.apply(
                lambda r: (r["Cote Reverse"] - r["Cote_Rev"]) if (pd.notna(r["Cote_Rev"]) and r["Cote_Rev"] > 0 and r["Cote Reverse"] > 0) else 0.0,
                axis=1
            )
            df.drop(columns=["Cote_Std", "Cote_Rev"], inplace=True)

    return df, df_hist

def sauvegarder_modifs_collection(df_modifie, df_original):
    df_orig_idx = df_original.set_index("IdProduct")
    records_maj = []
    for _, row in df_modifie.iterrows():
        pid = int(row["IdProduct"])
        if pid not in df_orig_idx.index:
            continue
        orig = df_orig_idx.loc[pid]
        new_std = int(row["Coll. Standard"])
        new_rev = int(row["Coll. Reverse"])
        new_spe = int(row.get("Coll_Speciale", orig.get("Coll_Speciale", 0)) or 0)
        new_type = str(row.get("Type_Speciale", orig.get("Type_Speciale", "")) or "")
        new_dbl_s = int(row["Dbles Standard"])
        new_dbl_r = int(row["Dbles Reverse"])
        new_remp = int(bool(row.get("a_remplacer", 0)))

        if (
            new_std != int(orig["Coll. Standard"]) or
            new_rev != int(orig["Coll. Reverse"]) or
            new_spe != int(orig.get("Coll_Speciale", 0)) or
            new_type != str(orig.get("Type_Speciale", "") or "") or
            new_dbl_s != int(orig["Dbles Standard"]) or
            new_dbl_r != int(orig["Dbles Reverse"]) or
            new_remp != int(orig.get("a_remplacer", 0))
        ):
            records_maj.append({
                "IdProduct": pid,
                "Serie": orig["Serie"],
                "Extension": orig["Extension"],
                "Numero": orig["Numero"],
                "Total": orig["Total"],
                "Nom": orig["Nom"],
                "Coll. Standard": new_std,
                "Coll. Reverse": new_rev,
                "Dbles Standard": new_dbl_s,
                "Dbles Reverse": new_dbl_r,
                "Cote Standard": float(orig["Cote Standard"]),
                "Cote Reverse": float(orig["Cote Reverse"]),
                "a_remplacer": new_remp,
                "Coll_Speciale": new_spe,
                "Type_Speciale": new_type,
                "Cote_Speciale": float(orig.get("Cote_Speciale", 0.0) or 0.0),
            })

    if records_maj:
        upsert_donnees("cartes", records_maj)
        journaliser_action("SAISIE_COLLECTION", f"{len(records_maj)} carte(s) modifiée(s) mise(s) à jour")

df, df_hist = charger_donnees()
nb_alertes = int(df["Alerte"].sum())
col_top_b, col_top_f = st.columns([6, 1])
with col_top_f:
    st.session_state["mode_focus"] = st.toggle("🖥️ Mode Focus", value=st.session_state["mode_focus"], help="Masquer la bannière et les KPI pour agrandir les tableaux")

if not st.session_state["mode_focus"]:
    with col_top_b:
        url_pikachu = "https://raw.githubusercontent." + "com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/25.png"
        st.markdown(f"""
        <div class="pokedex-banner">
            <div class="pokedex-left">
                <div class="pokedex-lens"></div>
                <div>
                    <div class="pokedex-leds">
                        <span class="led led-r"></span>
                        <span class="led led-y"></span>
                        <span class="led led-g"></span>
                    </div>
                    <h1>Pokédex Manager</h1>
                    <span class="pokedex-badge">⚡ Collection • Cotations • Classeurs • Radar</span>
                </div>
            </div>
            <img src="{url_pikachu}" style="height:82px; filter: drop-shadow(0 0 14px rgba(250, 204, 21, 0.85));" alt="Pikachu"/>
        </div>
        """, unsafe_allow_html=True)

    afficher_alerte_radar_ouverture(df, DB_PATH)

    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("Catalogue", f"{len(df):,}".replace(",", " "))
    m2.metric("Uniques possédées", f"{df['Possedee_Unique'].sum():,}".replace(",", " "))
    m3.metric("Valeur Collection", f"{df['Valeur_Collection'].sum():,.2f} €".replace(",", " "))
    m4.metric("Doubles (qté)", f"{int(df['Dbles Standard'].sum() + df['Dbles Reverse'].sum()):,}".replace(",", " "))
    m5.metric("Valeur Doubles", f"{df['Valeur_Doubles'].sum():,.2f} €".replace(",", " "))
    m6.metric("⚠️ Alertes", nb_alertes)

tab_hub, tab_coll, tab_ext, tab_bilan, tab_top, tab_doubles, tab_maj, tab_ajout = st.tabs([
    "🏠 Accueil Hub",
    "🃏 Collection",
    "📂 Vue Extension",
    "📊 Bilan & Classeurs",
    "🏆 Top Valeur",
    "🤝 Doubles",
    "🛡️ Maintenance",
    "➕ Extensions"
])
with tab_hub:
    st.subheader("🧭 Tableau de bord & Accès rapide")
    nb_a_remp = int((df["a_remplacer"] > 0).sum())
    nb_spe = int((df["Coll_Speciale"] > 0).sum())

    h_k1, h_k2, h_k3, h_k4 = st.columns(4)
    taux_global = (df["Possedee_Unique"].sum() / len(df) * 100) if len(df) > 0 else 0.0
    h_k1.metric("Complétion globale", f"{taux_global:.1f} %")
    h_k2.metric("Variantes Spéciales ✨", nb_spe)
    h_k3.metric("Cartes à remplacer 🟡", nb_a_remp)
    h_k4.metric("Extensions suivies", df["Extension"].nunique())

    st.markdown("#### 🚀 Vos modules en un coup d'œil")
    hc1, hc2, hc3 = st.columns(3)
    with hc1:
        st.markdown('<div class="hub-card"><h4>🃏 Collection & Saisie</h4><p>Gérez vos quantités Standard, Reverse, Variantes Spéciales ✨ et cartes à remplacer.</p></div>', unsafe_allow_html=True)
        st.markdown('<div class="hub-card"><h4>📂 Vue Extension</h4><p>Suivez l\'avancement par set, les évolutions de cotes et l\'emplacement dans vos classeurs.</p></div>', unsafe_allow_html=True)
    with hc2:
        st.markdown('<div class="hub-card"><h4>📊 Bilan & Classeurs</h4><p>Explorez vos classeurs visuels page par page et la valeur par extension.</p></div>', unsafe_allow_html=True)
        st.markdown('<div class="hub-card"><h4>🏆 Top Valeur & Tendances</h4><p>Analysez vos pépites, les plus fortes hausses/baisses et l\'historique Plotly.</p></div>', unsafe_allow_html=True)
    with hc3:
        st.markdown('<div class="hub-card"><h4>🤝 Gestion Doubles</h4><p>Composez un lot d\'échange chiffré et copiez le récapitulatif en 1 clic.</p></div>', unsafe_allow_html=True)
        st.markdown('<div class="hub-card"><h4>🛡️ Maintenance & Cardmarket</h4><p>Sauvegardes Cloud, audit de cohérence et accès rapide aux fichiers JSON Cardmarket.</p></div>', unsafe_allow_html=True)

    st.divider()
    st.markdown("#### 🌐 Raccourcis directs Cardmarket (Mises à jour JSON)")
    cm1, cm2 = st.columns(2)
    cm1.link_button("📥 Guide des Prix (price_guide_6.json)", "https://cardmarket.com", use_container_width=True)
    cm2.link_button("📥 Liste Cartes (products_singles_6.json)", "https://cardmarket.com", use_container_width=True)

with tab_coll:
    if nb_alertes > 0:
        with st.expander(f"⚠️ {nb_alertes} carte(s) en double sans exemplaire dans la collection principale", expanded=False):
            st.dataframe(
                df[df["Alerte"]][["Serie", "Extension", "Numero", "Nom", "Coll. Standard", "Dbles Standard", "Coll. Reverse", "Dbles Reverse"]],
                use_container_width=True,
                hide_index=True
            )
    afficher_panneau_gestion_wishlist(df, DB_PATH)

    c1, c2, c3, c4, c5 = st.columns([1.2, 1.2, 1.2, 1.3, 1.1])
    series_list = ["Toutes les séries"] + sorted(df["Serie"].dropna().unique().tolist())
    sel_serie = c1.selectbox("Série", series_list, key="coll_serie")

    if sel_serie != "Toutes les séries":
        ext_list = ["Toutes les extensions"] + sorted(df[df["Serie"] == sel_serie]["Extension"].dropna().unique().tolist())
    else:
        ext_list = ["Toutes les extensions"] + sorted(df["Extension"].dropna().unique().tolist())
    sel_ext = c2.selectbox("Extension", ext_list, key="coll_ext")
    sel_statut = c3.selectbox("Filtre statut", ["Toutes", "Possédées uniquement", "Manquantes uniquement", "À remplacer 🟡", "Variantes Spéciales ✨", "Alertes uniquement"])
    search_txt = c4.text_input("Recherche Nom / N°", key="coll_search")
    afficher_spe_coll = c5.toggle("✨ Variante Spéciale", value=False, key="toggle_spe_coll", help="Afficher les colonnes Variante Spéciale")

    df_view = df.copy()
    if sel_serie != "Toutes les séries":
        df_view = df_view[df_view["Serie"] == sel_serie]
    if sel_ext != "Toutes les extensions":
        df_view = df_view[df_view["Extension"] == sel_ext]
    if sel_statut == "Possédées uniquement":
        df_view = df_view[df_view["Possedee_Unique"] == 1]
    elif sel_statut == "Manquantes uniquement":
        df_view = df_view[df_view["Possedee_Unique"] == 0]
    elif sel_statut == "À remplacer 🟡":
        df_view = df_view[df_view["a_remplacer"] > 0]
    elif sel_statut == "Variantes Spéciales ✨":
        df_view = df_view[df_view["Coll_Speciale"] > 0]
    elif sel_statut == "Alertes uniquement":
        df_view = df_view[df_view["Alerte"]]
    if search_txt:
        df_view = df_view[
            df_view["Nom"].str.contains(search_txt, case=False, na=False) |
            df_view["Numero"].str.contains(search_txt, case=False, na=False)
        ]
    df_view = df_view.sort_values(
        by=["Serie", "Extension", "Numero"],
        key=lambda col: col.map(cle_tri_naturel) if col.name == "Numero" else col.astype(str)
    )
    df_view["a_remplacer_bool"] = df_view["a_remplacer"].astype(bool)

    def etat_visuel(r):
        if r["Alerte"]:
            return "🔴 Alerte"
        if r["a_remplacer"] > 0:
            return "🟡 À remplacer"
        if r["Coll_Speciale"] > 0:
            return "✨ Spéciale"
        if r["Coll. Standard"] > 0 and r["Coll. Reverse"] > 0:
            return "🔵 Complète"
        if r["Coll. Standard"] > 0 or r["Coll. Reverse"] > 0:
            return "🟢 Possédée"
        return "⚪ Manquante"

    df_view["État"] = df_view.apply(etat_visuel, axis=1)

    cols_edit = [
        "IdProduct", "État", "Serie", "Extension", "Numero", "Total", "Nom",
        "Coll. Standard", "Coll. Reverse", "Dbles Standard", "Dbles Reverse",
        "a_remplacer_bool", "Cote Standard", "Cote Reverse", "Valeur_Collection", "Valeur_Doubles"
    ]
    disabled_cols = [
        "IdProduct", "État", "Serie", "Extension", "Numero", "Total", "Nom",
        "Cote Standard", "Cote Reverse", "Valeur_Collection", "Valeur_Doubles"
    ]
    col_cfg = {
        "IdProduct": None,
        "Coll. Standard": st.column_config.NumberColumn("Coll. Std", min_value=0, step=1),
        "Coll. Reverse": st.column_config.NumberColumn("Coll. Rev", min_value=0, step=1),
        "Dbles Standard": st.column_config.NumberColumn("Dbles Std", min_value=0, step=1),
        "Dbles Reverse": st.column_config.NumberColumn("Dbles Rev", min_value=0, step=1),
        "a_remplacer_bool": st.column_config.CheckboxColumn("À remplacer 🟡"),
        "Cote Standard": st.column_config.NumberColumn("Cote Std", format="%.2f €"),
        "Cote Reverse": st.column_config.NumberColumn("Cote Rev", format="%.2f €"),
        "Valeur_Collection": st.column_config.NumberColumn("Val. Coll.", format="%.2f €"),
        "Valeur_Doubles": st.column_config.NumberColumn("Val. Dbles", format="%.2f €"),
    }
    if afficher_spe_coll:
        cols_edit.extend(["Coll_Speciale", "Type_Speciale", "Cote_Speciale"])
        disabled_cols.append("Cote_Speciale")
        col_cfg["Coll_Speciale"] = st.column_config.NumberColumn("Coll. Spé ✨", min_value=0, step=1)
        col_cfg["Type_Speciale"] = st.column_config.SelectboxColumn("Type Spé", options=[""] + TYPES_VARIANTES_SPECIALES)
        col_cfg["Cote_Speciale"] = st.column_config.NumberColumn("Cote Spé", format="%.2f €")

    edited_df = st.data_editor(
        df_view[cols_edit],
        use_container_width=True,
        hide_index=True,
        disabled=disabled_cols,
        column_config=col_cfg,
        key="editor_collection"
    )

    if st.button("💾 Enregistrer les modifications", type="primary"):
        df_save = edited_df.copy()
        df_save["a_remplacer"] = df_save["a_remplacer_bool"].astype(int)
        sauvegarder_modifs_collection(df_save, df)
        st.success("Quantités et variantes enregistrées dans Supabase !")
        st.rerun()
with tab_ext:
    e1, e2, e3 = st.columns([1.4, 1.4, 1])
    series_ext = sorted(df["Serie"].dropna().unique().tolist())
    choisie_serie = e1.selectbox("Choisir une Série", series_ext, key="ve_serie")
    exts_dispo = sorted(df[df["Serie"] == choisie_serie]["Extension"].dropna().unique().tolist())
    choisie_ext = e2.selectbox("Choisir une Extension", exts_dispo, key="ve_ext")
    afficher_spe_ve = e3.toggle("✨ Variante Spéciale", value=False, key="toggle_spe_ve")

    chemin_sym = obtenir_chemin_symbole(choisie_ext)
    if chemin_sym:
        st.image(chemin_sym, width=42)

    lbl_v2 = label_seconde_version(choisie_ext, choisie_serie)
    df_e = df[(df["Serie"] == choisie_serie) & (df["Extension"] == choisie_ext)].copy()
    df_e = df_e.sort_values(by="Numero", key=lambda col: col.map(cle_tri_naturel)).reset_index(drop=True)

    afficher_panneau_classeur_extension(df_e, choisie_serie, choisie_ext, DB_PATH)

    df_cfg_cl = charger_config_classeurs(DB_PATH)
    ligne_cl = df_cfg_cl[df_cfg_cl["Extension"] == choisie_ext]
    if not ligne_cl.empty:
        cfg = ligne_cl.iloc[0]
        df_e["Emplacement"] = [
            f"{cfg['Nom_Classeur']} • {calculer_emplacement_classeur(i + 1, cfg['Format_Page'], cfg['Page_Depart'])['resume']}"
            for i in range(len(df_e))
        ]
    else:
        df_e["Emplacement"] = "Non configuré"

    df_e["_a_v2"] = df_e.apply(
        lambda r: carte_a_seconde_version(r["Nom"], r["Numero"], r["Total"], choisie_ext, choisie_serie),
        axis=1
    )

    nb_cartes_ext = len(df_e)
    nb_poss_uniq = int(df_e["Possedee_Unique"].sum())
    nb_manq = nb_cartes_ext - nb_poss_uniq
    pct_comp = (nb_poss_uniq / nb_cartes_ext * 100) if nb_cartes_ext > 0 else 0
    nb_poss_std = int((df_e["Coll. Standard"] > 0).sum())
    nb_poss_v2 = int((df_e["Coll. Reverse"] > 0).sum())
    nb_tot_v2 = int(df_e["_a_v2"].sum())

    if pct_comp >= 100:
        ball_id, ball_nom, ball_col = "master-ball", "Master Ball (100 % !)", "#C084FC"
    elif pct_comp >= 75:
        ball_id, ball_nom, ball_col = "ultra-ball", "Hyper Ball (≥ 75 %)", "#FACC15"
    elif pct_comp >= 40:
        ball_id, ball_nom, ball_col = "great-ball", "Super Ball (≥ 40 %)", "#38BDF8"
    else:
        ball_id, ball_nom, ball_col = "poke-ball", "Poké Ball (< 40 %)", "#F87171"
    url_ball = "https://raw.githubusercontent." + f"com/PokeAPI/sprites/master/sprites/items/{ball_id}.png"

    st.markdown(f"""
    <div style="display:flex; align-items:center; gap:10px; background:rgba(15,23,42,0.85); border:1px solid {ball_col}; border-radius:12px; padding:6px 14px; margin-bottom:6px;">
        <img src="{url_ball}" style="width:32px; height:32px;" />
        <span style="color:{ball_col}; font-weight:800;">Rang : {ball_nom}</span>
        <span style="color:#E2E8F0; font-size:0.9rem;">• {nb_poss_uniq}/{nb_cartes_ext} uniques ({pct_comp:.1f}%) • Std : {nb_poss_std}/{nb_cartes_ext} • {lbl_v2} : {nb_poss_v2}/{nb_tot_v2}</span>
    </div>
    """, unsafe_allow_html=True)
    st.progress(pct_comp / 100)
    k1, k2, k3, k4, k5, k6, k7 = st.columns(7)
    k1.metric("Cartes ext.", nb_cartes_ext)
    k2.metric("Uniques", f"{nb_poss_uniq} ({nb_manq} manq.)")
    k3.metric(f"Std/{lbl_v2[:3]}", f"{nb_poss_std}/{nb_poss_v2}")
    k4.metric("Val. Std", f"{df_e['Val_Coll_Std'].sum():,.2f} €")
    k5.metric(f"Val. {lbl_v2[:3]}", f"{df_e['Val_Coll_Rev'].sum():,.2f} €")
    k6.metric("Set Std", f"{df_e['Cote Standard'].sum():,.2f} €")
    k7.metric(f"Set {lbl_v2[:3]}", f"{df_e['Cote Reverse'].sum():,.2f} €")

    def statut_versions_carte(row):
        has_std = row["Coll. Standard"] > 0
        has_rev = row["Coll. Reverse"] > 0
        has_spe = row["Coll_Speciale"] > 0
        a_v2 = row["_a_v2"]
        prefix = "✨ " if has_spe else ""
        if not a_v2:
            return f"{prefix}✅ Complète (1/1)" if (has_std or has_spe) else "⬜ Manquante"
        if has_std and has_rev:
            return f"{prefix}💎 Complète (2/2)"
        if has_std:
            return f"{prefix}📘 Std seule"
        if has_rev:
            return f"{prefix}📙 {lbl_v2} seule"
        return f"{prefix}✨ Spéciale seule" if has_spe else "⬜ Manquante"

    df_e["Versions"] = df_e.apply(statut_versions_carte, axis=1)

    st.divider()
    f_col1, f_col2, f_col3 = st.columns([1.3, 1.3, 0.5])
    options_filtre_ve = [
        "Toutes les cartes", "Possédées (Toutes versions)",
        "Possédées en Standard (et/ou autres)", "Possédées en Standard uniquement",
        f"Possédées en {lbl_v2} (et/ou autres)", f"Possédées en {lbl_v2} uniquement",
        "Complètes (toutes versions requises)", "Possédées en Variante Spéciale ✨",
        "Manquantes (Set Simple — aucune version)", "Manquantes en Standard",
        f"Manquantes en {lbl_v2} (cartes éligibles)", "À remplacer 🟡",
    ]
    filtre_ve = f_col1.selectbox("🔍 Filtrer les cartes affichées", options_filtre_ve, key=f"ve_filtre_statut_{choisie_ext}")

    options_tri_ve = [
        "Numéro de carte (1 ➔ Fin)",
        "Cote Max (Std / Rev / Spé) : Plus chère ➔ Moins chère",
        "Cote Max (Std / Rev / Spé) : Moins chère ➔ Plus chère",
        "Cote Standard : Plus chère ➔ Moins chère", "Cote Standard : Moins chère ➔ Plus chère",
        f"Cote {lbl_v2} : Plus chère ➔ Moins chère", f"Cote {lbl_v2} : Moins chère ➔ Plus chère",
        "Valeur possédée : Plus chère ➔ Moins chère", "Nom de la carte (A ➔ Z)",
    ]
    tri_ve = f_col2.selectbox("↕️ Trier le tableau par", options_tri_ve, key=f"ve_tri_ordre_{choisie_ext}")

    f_col3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
    if f_col3.button("🔄 Zéro", use_container_width=True, help="Remettre toutes les cartes dans l'ordre des numéros"):
        st.session_state[f"ve_filtre_statut_{choisie_ext}"] = "Toutes les cartes"
        st.session_state[f"ve_tri_ordre_{choisie_ext}"] = "Numéro de carte (1 ➔ Fin)"
        st.rerun()

    df_e_aff = df_e.copy()
    if filtre_ve == "Possédées (Toutes versions)":
        df_e_aff = df_e_aff[df_e_aff["Possedee_Unique"] == 1]
    elif filtre_ve == "Possédées en Standard (et/ou autres)":
        df_e_aff = df_e_aff[df_e_aff["Coll. Standard"] > 0]
    elif filtre_ve == "Possédées en Standard uniquement":
        df_e_aff = df_e_aff[(df_e_aff["Coll. Standard"] > 0) & (df_e_aff["Coll. Reverse"] == 0) & (df_e_aff["Coll_Speciale"] == 0)]
    elif filtre_ve == f"Possédées en {lbl_v2} (et/ou autres)":
        df_e_aff = df_e_aff[df_e_aff["Coll. Reverse"] > 0]
    elif filtre_ve == f"Possédées en {lbl_v2} uniquement":
        df_e_aff = df_e_aff[(df_e_aff["Coll. Reverse"] > 0) & (df_e_aff["Coll. Standard"] == 0) & (df_e_aff["Coll_Speciale"] == 0)]
    elif filtre_ve == "Complètes (toutes versions requises)":
        df_e_aff = df_e_aff[
            ((~df_e_aff["_a_v2"]) & ((df_e_aff["Coll. Standard"] > 0) | (df_e_aff["Coll_Speciale"] > 0))) |
            ((df_e_aff["_a_v2"]) & (df_e_aff["Coll. Standard"] > 0) & (df_e_aff["Coll. Reverse"] > 0))
        ]
    elif filtre_ve == "Possédées en Variante Spéciale ✨":
        df_e_aff = df_e_aff[df_e_aff["Coll_Speciale"] > 0]
    elif filtre_ve == "Manquantes (Set Simple — aucune version)":
        df_e_aff = df_e_aff[df_e_aff["Possedee_Unique"] == 0]
    elif filtre_ve == "Manquantes en Standard":
        df_e_aff = df_e_aff[df_e_aff["Coll. Standard"] == 0]
    elif filtre_ve == f"Manquantes en {lbl_v2} (cartes éligibles)":
        df_e_aff = df_e_aff[(df_e_aff["_a_v2"]) & (df_e_aff["Coll. Reverse"] == 0)]
    elif filtre_ve == "À remplacer 🟡":
        df_e_aff = df_e_aff[df_e_aff["a_remplacer"] > 0]

    df_e_aff["_cote_max"] = df_e_aff[["Cote Standard", "Cote Reverse", "Cote_Speciale"]].max(axis=1)
    if tri_ve == "Cote Max (Std / Rev / Spé) : Plus chère ➔ Moins chère":
        df_e_aff = df_e_aff.sort_values(by=["_cote_max", "Cote Standard"], ascending=[False, False])
    elif tri_ve == "Cote Max (Std / Rev / Spé) : Moins chère ➔ Plus chère":
        df_e_aff = df_e_aff.sort_values(by=["_cote_max", "Cote Standard"], ascending=[True, True])
    elif tri_ve == "Cote Standard : Plus chère ➔ Moins chère":
        df_e_aff = df_e_aff.sort_values(by="Cote Standard", ascending=False)
    elif tri_ve == "Cote Standard : Moins chère ➔ Plus chère":
        df_e_aff = df_e_aff.sort_values(by="Cote Standard", ascending=True)
    elif tri_ve == f"Cote {lbl_v2} : Plus chère ➔ Moins chère":
        df_e_aff = df_e_aff.sort_values(by="Cote Reverse", ascending=False)
    elif tri_ve == f"Cote {lbl_v2} : Moins chère ➔ Plus chère":
        df_e_aff = df_e_aff.sort_values(by="Cote Reverse", ascending=True)
    elif tri_ve == "Valeur possédée : Plus chère ➔ Moins chère":
        df_e_aff = df_e_aff.sort_values(by="Valeur_Collection", ascending=False)
    elif tri_ve == "Nom de la carte (A ➔ Z)":
        df_e_aff = df_e_aff.sort_values(by="Nom", ascending=True)

    st.caption(f"📋 Affichage : **{len(df_e_aff)}** carte(s) sur {nb_cartes_ext} dans cette extension")

    cols_ve = [
        "Numero", "Total", "Nom", "Versions", "Emplacement",
        "Coll. Standard", "Coll. Reverse", "Cote Standard", "Evol_Std", "Cote Reverse", "Evol_Rev", "Valeur_Collection"
    ]
    if afficher_spe_ve:
        cols_ve.extend(["Coll_Speciale", "Type_Speciale"])

    st.dataframe(
        df_e_aff[cols_ve], use_container_width=True, hide_index=True,
        column_config={
            "Coll. Standard": "Qté Std", "Coll. Reverse": f"Qté {lbl_v2}",
            "Cote Standard": st.column_config.NumberColumn("Cote Std", format="%.2f €"),
            "Evol_Std": st.column_config.NumberColumn("Évol. Std", format="%+.2f €"),
            "Cote Reverse": st.column_config.NumberColumn(f"Cote {lbl_v2}", format="%.2f €"),
            "Evol_Rev": st.column_config.NumberColumn(f"Évol. {lbl_v2}", format="%+.2f €"),
            "Valeur_Collection": st.column_config.NumberColumn("Valeur Carte", format="%.2f €"),
            "Coll_Speciale": "Qté Spé ✨", "Type_Speciale": "Type Spé",
        }
    )

    st.divider()
    st.subheader("🖼️ Aperçu visuel d'une carte de l'extension")
    liste_cartes_ext = [f"{r['Numero']}/{r['Total']} — {r['Nom']} [ID:{int(r['IdProduct'])}]" for _, r in df_e_aff.iterrows()]
    if liste_cartes_ext:
        sel_visuel = st.selectbox("Sélectionnez une carte :", liste_cartes_ext, key="ve_visuel_sel")
        id_vis = int(sel_visuel.split("[ID:")[-1].replace("]", "").strip())
        afficher_carte_visuelle(df_e_aff[df_e_aff["IdProduct"] == id_vis].iloc[0])

with tab_bilan:
    afficher_module_vue_globale(df, DB_PATH)

with tab_top:
    df_poss = df[df["Possedee_Unique"] == 1].copy()
    df_poss["Cote_Max_Poss"] = df_poss[["Val_Coll_Std", "Val_Coll_Rev", "Val_Coll_Spe"]].max(axis=1)
    df_poss["Evol_Poss"] = df_poss.apply(
        lambda r: r["Evol_Std"] if r["Val_Coll_Std"] >= r["Val_Coll_Rev"] else r["Evol_Rev"],
        axis=1
    )
    t1, t2 = st.columns([1, 2])
    with t1:
        st.subheader("📊 Répartition par tranches")
        tranches = [
            ("> 500 €", df_poss[df_poss["Cote_Max_Poss"] > 500]),
            ("200 - 500 €", df_poss[(df_poss["Cote_Max_Poss"] > 200) & (df_poss["Cote_Max_Poss"] <= 500)]),
            ("100 - 200 €", df_poss[(df_poss["Cote_Max_Poss"] > 100) & (df_poss["Cote_Max_Poss"] <= 200)]),
            ("50 - 100 €", df_poss[(df_poss["Cote_Max_Poss"] > 50) & (df_poss["Cote_Max_Poss"] <= 100)]),
            ("20 - 50 €", df_poss[(df_poss["Cote_Max_Poss"] > 20) & (df_poss["Cote_Max_Poss"] <= 50)]),
            ("10 - 20 €", df_poss[(df_poss["Cote_Max_Poss"] > 10) & (df_poss["Cote_Max_Poss"] <= 20)]),
            ("5 - 10 €", df_poss[(df_poss["Cote_Max_Poss"] >= 5) & (df_poss["Cote_Max_Poss"] <= 10)]),
        ]
        st.dataframe(
            pd.DataFrame([{"Tranche": l, "Cartes": len(s), "Valeur": s["Cote_Max_Poss"].sum()} for l, s in tranches]),
            use_container_width=True, hide_index=True,
            column_config={"Valeur": st.column_config.NumberColumn(format="%.2f €")}
        )
    with t2:
        st.subheader("💎 Top 10 des cartes les plus chères")
        st.dataframe(
            df_poss.sort_values("Cote_Max_Poss", ascending=False).head(10)[["Nom", "Extension", "Numero", "Cote_Max_Poss", "Evol_Poss"]],
            use_container_width=True, hide_index=True,
            column_config={"Cote_Max_Poss": st.column_config.NumberColumn("Cote Max", format="%.2f €"), "Evol_Poss": st.column_config.NumberColumn("Évol.", format="%+.2f €")}
        )
    st.divider()
    afficher_module_graphiques(df)

with tab_doubles:
    df_dbl = df[(df["Dbles Standard"] + df["Dbles Reverse"]) > 0].copy()
    df_dbl["Cote_Unit_Max"] = df_dbl.apply(
        lambda r: max(r["Cote Standard"] if r["Dbles Standard"] > 0 else 0.0, r["Cote Reverse"] if r["Dbles Reverse"] > 0 else 0.0),
        axis=1,
    )
    df_dbl = df_dbl.sort_values("Cote_Unit_Max", ascending=False)
    d1, d2, d3 = st.columns(3)
    s_dbl_list = ["Toutes les séries"] + sorted(df_dbl["Serie"].dropna().unique().tolist())
    sel_s_dbl = d1.selectbox("Série (Doubles)", s_dbl_list, key="dbl_serie")
    e_dbl_list = ["Toutes les extensions"] + sorted(df_dbl[df_dbl["Serie"] == sel_s_dbl]["Extension"].dropna().unique().tolist()) if sel_s_dbl != "Toutes les séries" else ["Toutes les extensions"] + sorted(df_dbl["Extension"].dropna().unique().tolist())
    sel_e_dbl = d2.selectbox("Extension (Doubles)", e_dbl_list, key="dbl_ext")
    seuil_min = d3.number_input("Cote unitaire min. (€)", min_value=0.0, value=0.0, step=0.5)
    df_dbl_f = df_dbl[df_dbl["Cote_Unit_Max"] >= seuil_min].copy()
    if sel_s_dbl != "Toutes les séries":
        df_dbl_f = df_dbl_f[df_dbl_f["Serie"] == sel_s_dbl]
    if sel_e_dbl != "Toutes les extensions":
        df_dbl_f = df_dbl_f[df_dbl_f["Extension"] == sel_e_dbl]
    df_dbl_f["Proposé Std"] = 0
    df_dbl_f["Proposé Rev"] = 0
    col_g, col_d = st.columns([2.3, 1])
    with col_g:
        panier_edit = st.data_editor(
            df_dbl_f[["IdProduct", "Serie", "Extension", "Numero", "Total", "Nom", "Dbles Standard", "Dbles Reverse", "Cote Standard", "Cote Reverse", "Proposé Std", "Proposé Rev"]],
            use_container_width=True, hide_index=True,
            disabled=["IdProduct", "Serie", "Extension", "Numero", "Total", "Nom", "Dbles Standard", "Dbles Reverse", "Cote Standard", "Cote Reverse"],
            column_config={"IdProduct": None, "Cote Standard": st.column_config.NumberColumn(format="%.2f €"), "Cote Reverse": st.column_config.NumberColumn(format="%.2f €"), "Proposé Std": st.column_config.NumberColumn(min_value=0, step=1), "Proposé Rev": st.column_config.NumberColumn(min_value=0, step=1)},
            key="editor_panier"
        )
    with col_d:
        panier_actif = panier_edit[(panier_edit["Proposé Std"] > 0) | (panier_edit["Proposé Rev"] > 0)].copy()
        if panier_actif.empty:
            st.info("Saisissez des quantités dans **Proposé Std** ou **Proposé Rev**.")
        else:
            panier_actif["Total"] = panier_actif["Proposé Std"] * panier_actif["Cote Standard"] + panier_actif["Proposé Rev"] * panier_actif["Cote Reverse"]
            st.metric("Valeur du lot", f"{panier_actif['Total'].sum():.2f} €")
            st.dataframe(panier_actif[["Nom", "Proposé Std", "Proposé Rev", "Total"]], use_container_width=True, hide_index=True)

with tab_maj:
    afficher_module_maj_prix(DB_PATH)
    st.divider()
    st.subheader("🛡️ Sauvegardes Cloud & Export Excel")
    b1, b2 = st.columns(2)
    with b1:
        nom_json = f"Backup_Pokedex_Cloud_{datetime.now().strftime('%Y-%m-%d')}.json"
        st.download_button("💾 Télécharger Sauvegarde JSON complète", data=generer_backup_json(), file_name=nom_json, mime="application/json", use_container_width=True)
    with b2:
        nom_xlsx = f"Collection_Pokemon_Export_{datetime.now().strftime('%Y-%m-%d')}.xlsx"
        st.download_button("📥 Télécharger Excel (.xlsx)", data=generer_excel_complet(), file_name=nom_xlsx, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)

    with st.expander("♻️ Restaurer depuis un fichier de sauvegarde JSON", expanded=False):
        up_json = st.file_uploader("Choisir un fichier Backup_Pokedex_Cloud_*.json", type=["json"], key="up_restore_json")
        if up_json is not None and st.button("⚠️ Restaurer ces données dans Supabase", type="secondary"):
            ok, msg = restaurer_backup_json(up_json.getvalue())
            st.success(msg) if ok else st.error(msg)
            if ok:
                st.rerun()

    st.divider()
    st.subheader("🔍 Audit de cohérence & Doublons informatiques")
    a1, a2, a3 = st.columns(3)
    if a1.button("🔎 Auditer (lecture seule)"):
        st.session_state["audit_res"] = executer_audit_coherence(DB_PATH, corriger_auto=False)
    if a2.button("🛠️ Corriger anomalies détectées"):
        st.session_state["audit_res"] = executer_audit_coherence(DB_PATH, corriger_auto=True)
        st.rerun()
    nb_dbl_info = len(detecter_doublons_informatiques(DB_PATH))
    if a3.button(f"🧬 Fusionner doublons ({nb_dbl_info} lignes)"):
        nb_f = fusionner_doublons_informatiques(DB_PATH)
        st.success(f"{nb_f} groupe(s) fusionné(s).")
        st.rerun()
    if "audit_res" in st.session_state:
        st.json(st.session_state["audit_res"])

    st.divider()
    st.subheader("🗑️ Supprimer définitivement une extension")
    st.warning("Utile pour effacer une extension mal importée avant de la réimporter proprement.")
    exts_supp = sorted(df["Extension"].dropna().unique().tolist())
    if exts_supp:
        sc1, sc2 = st.columns([2, 1])
        ext_a_supp = sc1.selectbox("Extension à supprimer", exts_supp, key="sel_ext_a_supprimer")
        nb_c_supp = int((df["Extension"] == ext_a_supp).sum())
        nb_p_supp = int(df[df["Extension"] == ext_a_supp]["Possedee_Unique"].sum())
        sc2.metric("Cartes / Possédées", f"{nb_c_supp} / {nb_p_supp}")

        confirmer_supp = st.checkbox(
            f"Je confirme la suppression définitive de « {ext_a_supp} » ({nb_c_supp} cartes)",
            key="chk_confirm_supp_ext"
        )
        if st.button("🗑️ Supprimer cette extension", type="primary", disabled=not confirmer_supp, key="btn_supp_ext"):
            ids_supp = [int(x) for x in df[df["Extension"] == ext_a_supp]["IdProduct"].tolist()]
            if ids_supp:
                supprimer_par_liste("historique", "IdProduct", ids_supp)
                supprimer_par_liste("wishlist", "IdProduct", ids_supp)
            supprimer_ligne("classeurs_extensions", "Extension", ext_a_supp)
            supprimer_ligne("cartes", "Extension", ext_a_supp)
            journaliser_action("SUPPRESSION_EXTENSION", f"Extension supprimée : {ext_a_supp} ({nb_c_supp} cartes)")
            st.success(f"Extension « {ext_a_supp} » supprimée avec succès !")
            st.rerun()

    st.divider()
    st.subheader("📜 Journal d'erreurs & actions (30 dernières)")
    logs = lire_derniers_logs(30)
    if logs:
        st.dataframe(pd.DataFrame(logs, columns=["Événement"]), use_container_width=True, hide_index=True)
    else:
        st.caption("Aucune entrée dans le journal pour l'instant.")

with tab_ajout:
    afficher_module_import_extension(df)

