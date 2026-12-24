import re
import urllib.parse
import pandas as pd
import streamlit as st
from regles_pokemon import (
    calculer_emplacement_classeur,
    label_seconde_version,
    carte_a_seconde_version,
    calculer_valeur_carte,
    TYPES_VARIANTES_SPECIALES,
)
from visuels_cartes import afficher_carte_visuelle
from db_supabase import (
    charger_table,
    upsert_donnees,
    maj_ligne,
    supprimer_ligne,
    get_supabase,
    vider_cache_donnees,
    url_image_classeur,
)

def cle_tri_naturel(texte: str):
    return [int(morceau) if morceau.isdigit() else morceau.lower() for morceau in re.split(r"(\d+)", str(texte))]

@st.cache_data(ttl=300)
def lister_images_tranches() -> list:
    try:
        supabase = get_supabase()
        fichiers_raw = supabase.storage.from_("images-classeurs").list()
        exts_valides = (".png", ".jpg", ".jpeg", ".webp")
        fichiers = sorted(
            [f["name"] for f in fichiers_raw if isinstance(f, dict) and f.get("name", "").lower().endswith(exts_valides)],
            key=cle_tri_naturel
        )
        return ["(Aucune image)"] + fichiers
    except Exception:
        return ["(Aucune image)"]

def charger_config_classeurs(db_path: str = "") -> pd.DataFrame:
    df_c = charger_table("classeurs_extensions")
    if df_c.empty:
        return pd.DataFrame(columns=["Serie", "Extension", "Nom_Classeur", "Format_Page", "Page_Depart", "Image_Tranche"])
    if "Image_Tranche" not in df_c.columns:
        df_c["Image_Tranche"] = ""
    df_c["Image_Tranche"] = df_c["Image_Tranche"].fillna("")
    return df_c

def sauvegarder_config_classeur(serie: str, extension: str, nom_classeur: str, format_page: int, page_depart: int, image_tranche: str = "", db_path: str = ""):
    img_clean = "" if image_tranche == "(Aucune image)" else str(image_tranche).strip()
    nom_clean = nom_classeur.strip()
    df_c = charger_config_classeurs()
    if not df_c.empty:
        conflits = df_c[(df_c["Nom_Classeur"] == nom_clean) & (df_c["Page_Depart"] == int(page_depart)) & (df_c["Extension"] != extension)]
        for ext_conf in conflits["Extension"].tolist():
            supprimer_ligne("classeurs_extensions", "Extension", ext_conf)

    upsert_donnees("classeurs_extensions", [{
        "Serie": serie,
        "Extension": extension,
        "Nom_Classeur": nom_clean,
        "Format_Page": int(format_page),
        "Page_Depart": int(page_depart),
        "Image_Tranche": img_clean
    }])

    if img_clean and not df_c.empty:
        sans_img = df_c[(df_c["Nom_Classeur"] == nom_clean) & (df_c["Image_Tranche"].str.strip() == "")]
        if not sans_img.empty:
            maj_lignes = sans_img.to_dict(orient="records")
            for r in maj_lignes:
                r["Image_Tranche"] = img_clean
            upsert_donnees("classeurs_extensions", maj_lignes)

def supprimer_config_classeur(extension: str, db_path: str = ""):
    supprimer_ligne("classeurs_extensions", "Extension", extension)

def vider_tous_les_classeurs(db_path: str = ""):
    df_c = charger_config_classeurs()
    for ext in df_c["Extension"].tolist():
        supprimer_ligne("classeurs_extensions", "Extension", ext)
def calculer_bilan_financier_classeur(df_toutes_cartes: pd.DataFrame, nom_classeur: str, db_path: str = "") -> dict:
    df_c = charger_config_classeurs(db_path)
    exts = df_c[df_c["Nom_Classeur"] == nom_classeur]["Extension"].tolist()
    sub = df_toutes_cartes[df_toutes_cartes["Extension"].isin(exts)].copy()
    if sub.empty:
        return {"valeur_actuelle": 0.0, "cout_completion_std": 0.0, "valeur_potentielle": 0.0, "pct_financier": 0.0}

    val_actuelle = sum(
        calculer_valeur_carte(
            r.get("Coll. Standard", 0), r.get("Cote Standard", 0.0),
            r.get("Coll. Reverse", 0), r.get("Cote Reverse", 0.0),
            r.get("Coll_Speciale", 0), r.get("Cote_Speciale", 0.0)
        )
        for _, r in sub.iterrows()
    )
    manquantes_std = sub[sub["Coll. Standard"].fillna(0) == 0]
    cout_std = float(manquantes_std["Cote Standard"].fillna(0.0).sum())
    val_potentielle = round(val_actuelle + cout_std, 2)
    pct = (val_actuelle / val_potentielle * 100.0) if val_potentielle > 0 else 0.0
    return {
        "valeur_actuelle": round(val_actuelle, 2),
        "cout_completion_std": round(cout_std, 2),
        "valeur_potentielle": val_potentielle,
        "pct_financier": round(pct, 1),
    }

@st.dialog("🃏 Fiche Carte Détaillée & Édition Rapide", width="large")
def ouvrir_fiche_carte_dialog(row_carte: pd.Series, db_path: str = ""):
    idp = int(row_carte["IdProduct"])
    ext = str(row_carte.get("Extension", ""))
    ser = str(row_carte.get("Serie", ""))
    lbl_v2 = label_seconde_version(ext, ser)

    c_img, c_info = st.columns([1, 1.35])
    with c_img:
        afficher_carte_visuelle(row_carte)

    with c_info:
        st.markdown(f"### {row_carte.get('Nom', '')} — `{row_carte.get('Numero', '')}/{row_carte.get('Total', '')}`")
        st.caption(f"Série : **{ser}** • Extension : **{ext}** • ID CM : `{idp}`")

        k1, k2, k3 = st.columns(3)
        k1.metric("Cote Standard", f"{float(row_carte.get('Cote Standard') or 0.0):.2f} €")
        k2.metric(f"Cote {lbl_v2}", f"{float(row_carte.get('Cote Reverse') or 0.0):.2f} €")
        c_spe_val = float(row_carte.get("Cote_Speciale") or 0.0)
        k3.metric("Cote Spéciale ✨", f"{c_spe_val:.2f} €" if c_spe_val > 0 else "Auto (Std)")

        q_cm = urllib.parse.quote_plus(f"{row_carte.get('Nom', '')} {ext}")
        st.link_button("🛒 Rechercher sur Cardmarket", f"https://cardmarket.com{q_cm}", use_container_width=True)

        st.divider()
        st.markdown("#### ✏️ Mise à jour rapide de la carte")
        e1, e2, e3 = st.columns(3)
        new_std = e1.number_input("Coll. Standard", min_value=0, value=int(row_carte.get("Coll. Standard") or 0), step=1, key=f"dlg_std_{idp}")
        new_rev = e2.number_input(f"Coll. {lbl_v2}", min_value=0, value=int(row_carte.get("Coll. Reverse") or 0), step=1, key=f"dlg_rev_{idp}")
        new_spe = e3.number_input("Coll. Spéciale ✨", min_value=0, value=int(row_carte.get("Coll_Speciale") or 0), step=1, key=f"dlg_spe_{idp}")

        e4, e5 = st.columns(2)
        type_actuel = str(row_carte.get("Type_Speciale") or "")
        idx_t = TYPES_VARIANTES_SPECIALES.index(type_actuel) if type_actuel in TYPES_VARIANTES_SPECIALES else 0
        new_type_spe = e4.selectbox("Type Variante Spéciale", TYPES_VARIANTES_SPECIALES, index=idx_t, key=f"dlg_tspe_{idp}")
        new_remp = e5.checkbox("🟡 Carte abîmée à remplacer", value=bool(int(row_carte.get("a_remplacer") or 0)), key=f"dlg_remp_{idp}")

        if st.button("💾 Enregistrer cette carte", type="primary", use_container_width=True, key=f"dlg_save_{idp}"):
            maj_ligne("cartes", "IdProduct", idp, {
                "Coll. Standard": int(new_std),
                "Coll. Reverse": int(new_rev),
                "Coll_Speciale": int(new_spe),
                "Type_Speciale": str(new_type_spe),
                "a_remplacer": int(new_remp)
            })
            st.session_state["classeur_expander_ouvert"] = True
            try:
                st.rerun(scope="app")
            except TypeError:
                st.rerun()
def afficher_panneau_classeur_extension(df_ext_trie: pd.DataFrame, serie: str, extension: str, db_path: str = ""):
    df_c = charger_config_classeurs(db_path)
    cfg_actuelle = df_c[df_c["Extension"] == extension]
    images_dispo = lister_images_tranches()
    classeurs_existants = sorted(df_c["Nom_Classeur"].dropna().unique().tolist(), key=cle_tri_naturel) if not df_c.empty else []

    est_ouvert = st.session_state.get("classeur_expander_ouvert", False)
    with st.expander("📁 Rangement Classeur, Photo de Tranche & Plan Interactif des Pages", expanded=est_ouvert):
        c1, c2, c3, c4, c5, c6 = st.columns([1.6, 0.8, 0.8, 1.6, 0.9, 0.8])
        options_cl = classeurs_existants + ["➕ Nouveau classeur..."] if classeurs_existants else ["Classeur 1", "➕ Nouveau classeur..."]
        defaut_cl = cfg_actuelle.iloc[0]["Nom_Classeur"] if not cfg_actuelle.empty else options_cl[0]
        idx_cl = options_cl.index(defaut_cl) if defaut_cl in options_cl else 0

        choix_cl = c1.selectbox("Nom du classeur", options_cl, index=idx_cl, key=f"cl_sel_{extension}")
        nom_cl = c1.text_input("Nom du nouveau classeur", value=f"Classeur {len(classeurs_existants) + 1}", key=f"cl_new_{extension}") if choix_cl == "➕ Nouveau classeur..." else choix_cl

        if not cfg_actuelle.empty:
            val_fmt, val_pag, val_img = int(cfg_actuelle.iloc[0]["Format_Page"]), int(cfg_actuelle.iloc[0]["Page_Depart"]), str(cfg_actuelle.iloc[0].get("Image_Tranche") or "")
        else:
            df_memes_cl = df_c[df_c["Nom_Classeur"] == nom_cl].sort_values("Page_Depart")
            if not df_memes_cl.empty:
                derniere_ligne = df_memes_cl.iloc[-1]
                val_fmt = int(derniere_ligne["Format_Page"])
                imgs_cl = [i for i in df_memes_cl["Image_Tranche"].dropna().tolist() if str(i).strip()]
                val_img = str(imgs_cl[0]).strip() if imgs_cl else ""
                df_all = charger_table("cartes")
                nb_c_prev = int((df_all["Extension"] == derniere_ligne["Extension"]).sum()) if not df_all.empty else 1
                val_pag = int(derniere_ligne["Page_Depart"]) + (((max(1, nb_c_prev) - 1) // val_fmt) + 1)
            else:
                val_fmt, val_pag, val_img = 9, 1, ""

        formats_dispo = [4, 9, 12, 16]
        idx_fmt = formats_dispo.index(val_fmt) if val_fmt in formats_dispo else 1
        fmt_cl = c2.selectbox("Cases / page", formats_dispo, index=idx_fmt, key=f"cl_fmt_{extension}_{nom_cl}")
        pag_cl = c3.number_input("Page départ", min_value=1, max_value=500, value=val_pag, step=1, key=f"cl_pag_{extension}_{nom_cl}")
        idx_img = images_dispo.index(val_img) if val_img in images_dispo else 0
        img_cl = c4.selectbox("Photo de tranche", images_dispo, index=idx_img, key=f"cl_img_{extension}_{nom_cl}")

        with c5:
            st.write("")
            if st.button("💾 Enregistrer", key=f"cl_save_{extension}", use_container_width=True):
                sauvegarder_config_classeur(serie, extension, nom_cl, fmt_cl, pag_cl, img_cl, db_path)
                st.session_state["classeur_expander_ouvert"] = True
                st.success("Classeur enregistré !")
                st.rerun()
        with c6:
            st.write("")
            if st.button("🗑️ Retirer", key=f"cl_del_{extension}", use_container_width=True):
                supprimer_config_classeur(extension, db_path)
                st.session_state["classeur_expander_ouvert"] = True
                st.info("Extension retirée du classeur.")
                st.rerun()
        with st.expander("📸 Ajouter une nouvelle photo de tranche de classeur", expanded=False):
            up_tr1, up_tr2 = st.columns([2, 1])
            nouvelle_tranche = up_tr1.file_uploader("Choisir une photo de dos/tranche (PNG, JPG, WEBP)", type=["png", "jpg", "jpeg", "webp"], key=f"up_tranche_{extension}")
            if nouvelle_tranche is not None and up_tr2.button("📥 Envoyer sur Supabase", key=f"btn_up_tranche_{extension}", use_container_width=True):
                type_mime = "image/png" if nouvelle_tranche.name.lower().endswith(".png") else "image/jpeg"
                get_supabase().storage.from_("images-classeurs").upload(
                    path=nouvelle_tranche.name,
                    file=nouvelle_tranche.getvalue(),
                    file_options={"content-type": type_mime, "upsert": "true"}
                )
                lister_images_tranches.clear()
                st.session_state["classeur_expander_ouvert"] = True
                st.success(f"Photo **{nouvelle_tranche.name}** envoyée ! Sélectionnez-la puis cliquez sur 💾 Enregistrer.")
                st.rerun()

        img_affiche = img_cl if img_cl != "(Aucune image)" else val_img
        if img_affiche:
            col_tr1, col_tr2 = st.columns([1, 3])
            with col_tr1:
                st.image(url_image_classeur(img_affiche), caption=f"Tranche : {nom_cl}", width=130)
            with col_tr2:
                bilan_cl = calculer_bilan_financier_classeur(charger_table("cartes"), nom_cl, db_path)
                st.markdown(f"#### 💰 Bilan financier de **{nom_cl}**")
                bf1, bf2, bf3 = st.columns(3)
                bf1.metric("Valeur possédée", f"{bilan_cl['valeur_actuelle']:,.2f} €")
                bf2.metric("Reste à financer (Std)", f"{bilan_cl['cout_completion_std']:,.2f} €")
                bf3.metric("Valeur si complet", f"{bilan_cl['valeur_potentielle']:,.2f} €")
                st.progress(min(1.0, bilan_cl["pct_financier"] / 100.0), text=f"Progression financière du classeur : {bilan_cl['pct_financier']:.1f} %")

        if not cfg_actuelle.empty and not df_ext_trie.empty:
            nb_cartes = len(df_ext_trie)
            page_fin = val_pag + ((nb_cartes - 1) // val_fmt)
            st.caption("Légende : 🟢 Std seule • 🟣 Rev/Éd.1 seule • 🔵 Std + Rev/Éd.1 • 🔴 Manquante • 🟡 À remplacer • ✨ Spéciale • 🛡️ ≥ 10 € (Toploader)")
            p_gauche_min = 0 if val_pag == 1 else (val_pag if val_pag % 2 == 0 else val_pag - 1)
            p_gauche_max = page_fin if page_fin % 2 == 0 else page_fin - 1
            p_gauche = p_gauche_min if p_gauche_min == p_gauche_max else st.slider("Feuilleter le classeur (Double-page gauche / droite) :", min_value=p_gauche_min, max_value=p_gauche_max, value=p_gauche_min, step=2, key=f"cl_slider_{extension}")
            grille_par_format = {4: (2, 2), 9: (3, 3), 12: (4, 3), 16: (4, 4)}
            nb_lignes, nb_cols = grille_par_format.get(int(val_fmt), (3, 3))
            lbl_v2 = label_seconde_version(extension, serie)

            def dessiner_page(num_page: int, titre_cote: str):
                if num_page < val_pag or num_page > page_fin:
                    st.markdown(f"**{titre_cote}** — *Couverture / Hors extension*")
                    st.info("Page de garde ou autre extension du classeur.")
                    return
                st.markdown(f"**{titre_cote} — Page {num_page}**")
                idx_debut = (num_page - val_pag) * val_fmt
                for r in range(nb_lignes):
                    cols = st.columns(nb_cols)
                    for c in range(nb_cols):
                        slot = r * nb_cols + c
                        idx_carte = idx_debut + slot
                        with cols[c]:
                            if idx_carte < nb_cartes:
                                row = df_ext_trie.iloc[idx_carte]
                                has_std, has_rev, has_spe, a_remp = int(row.get("Coll. Standard") or 0) > 0, int(row.get("Coll. Reverse") or 0) > 0, int(row.get("Coll_Speciale") or 0) > 0, int(row.get("a_remplacer") or 0) > 0
                                c_std = float(row.get("Cote Standard") or 0.0) if has_std else 0.0
                                c_rev = float(row.get("Cote Reverse") or 0.0) if has_rev else 0.0
                                c_spe = (float(row.get("Cote_Speciale") or 0.0) or float(row.get("Cote Standard") or 0.0)) if has_spe else 0.0
                                badge_tl = " 🛡️" if max(c_std, c_rev, c_spe) >= 10.0 else ""

                                if a_remp: fond, bord, icone = "#713F12", "#F59E0B", "🟡"
                                elif has_std and has_rev: fond, bord, icone = "#1E3A8A", "#3B82F6", "🔵"
                                elif has_rev: fond, bord, icone = "#4C1D95", "#A855F7", "🟣"
                                elif has_std or has_spe: fond, bord, icone = "#14532D", "#22C55E", "🟢"
                                else: fond, bord, icone = "#450A0A", "#EF4444", "🔴"
                                st.markdown(f"""<div style="background:{fond}; border:1.5px solid {bord}; border-radius:8px; padding:5px; margin-bottom:3px; color:#F8FAFC; font-size:0.76rem;"><b>#{slot+1} • N°{row['Numero']}</b> {icone}{' ✨' if has_spe else ''}{badge_tl}<br><span style="white-space:nowrap; overflow:hidden; text-overflow:ellipsis; display:block;">{row['Nom']}</span><small style="color:#CBD5E1;">Std:{int(row.get('Coll. Standard') or 0)} | {lbl_v2[:3]}:{int(row.get('Coll. Reverse') or 0)}</small></div>""", unsafe_allow_html=True)
                                if st.button(f"🔍 N°{row['Numero']}", key=f"btn_case_{extension}_{num_page}_{int(row['IdProduct'])}", use_container_width=True):
                                    ouvrir_fiche_carte_dialog(row, db_path)
                            else:
                                st.markdown("""<div style="background:#1E2638; border:1px dashed #475569; border-radius:8px; padding:10px; margin-bottom:4px; color:#64748B; text-align:center; font-size:0.76rem;">Vide</div>""", unsafe_allow_html=True)

            col_page_g, col_reliure, col_page_d = st.columns([10, 0.3, 10])
            with col_page_g: dessiner_page(p_gauche, "⬅️ Page Gauche")
            with col_reliure: st.markdown("<div style='border-left: 3px solid #475569; height: 480px; margin: auto;'></div>", unsafe_allow_html=True)
            with col_page_d: dessiner_page(p_gauche + 1, "➡️ Page Droite")
