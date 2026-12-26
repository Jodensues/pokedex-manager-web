import pandas as pd
import streamlit as st
from classeurs_rangement import (
    charger_config_classeurs,
    lister_images_tranches,
    calculer_bilan_financier_classeur,
    cle_tri_naturel,
)
from import_extension import obtenir_chemin_symbole
from regles_pokemon import carte_a_seconde_version
from wishlist_radar import afficher_conseiller_et_calculateur_budget
from db_supabase import url_image_classeur

def _afficher_tranche_calibree(url_img: str, hauteur_px: int = 230):
    st.markdown(
        f"""
        <div style="height:{hauteur_px}px !important; min-height:{hauteur_px}px !important; max-height:{hauteur_px}px !important;
                    width:100%; display:flex; align-items:center; justify-content:center;
                    background:rgba(15, 23, 42, 0.55); border:1px solid rgba(56, 189, 248, 0.25);
                    border-radius:10px; padding:6px; margin-bottom:8px; box-sizing:border-box; overflow:hidden;">
            <img src="{url_img}" style="height:{hauteur_px - 14}px !important; width:auto !important; max-width:100% !important;
                 object-fit:fill !important; border-radius:6px;" />
        </div>
        """,
        unsafe_allow_html=True,
    )


def afficher_module_vue_globale(df: pd.DataFrame, db_path: str = ""):
    st.subheader("📚 Ma Bibliothèque de Classeurs (Vue Étagère)")
    df_c = charger_config_classeurs(db_path)

    images_tranches = [img for img in lister_images_tranches() if img != "(Aucune image)"]
    config_par_image = {}
    if not df_c.empty and "Image_Tranche" in df_c.columns:
        for img_nom, grp_img in df_c.groupby("Image_Tranche"):
            img_clean = str(img_nom or "").strip()
            if img_clean:
                config_par_image[img_clean] = grp_img.sort_values("Page_Depart")

    if not images_tranches and df_c.empty:
        st.info(
            "Aucun classeur ni photo de tranche trouvé. Ajoutez vos images dans l'onglet "
            "**📂 Vue Extension** pour configurer vos classeurs."
        )
    elif images_tranches:
        nb_cols = 6
        for debut in range(0, len(images_tranches), nb_cols):
            lot = images_tranches[debut : debut + nb_cols]
            cols = st.columns(nb_cols)
            for idx, img_nom in enumerate(lot):
                with cols[idx]:
                    _afficher_tranche_calibree(url_image_classeur(img_nom), hauteur_px=220)
                    grp_img = config_par_image.get(img_nom)
                    if grp_img is not None and not grp_img.empty:
                        noms_cl = sorted(grp_img["Nom_Classeur"].dropna().unique(), key=cle_tri_naturel)
                        fmt_cl = int(grp_img["Format_Page"].iloc[0])
                        st.markdown(f"**📁 {', '.join(noms_cl)}** ({fmt_cl} cases)")
                        for _, r_e in grp_img.iterrows():
                            nb_c = len(df[df["Extension"] == r_e["Extension"]])
                            nb_p = max(1, ((nb_c - 1) // fmt_cl) + 1) if nb_c > 0 else 1
                            p_deb = int(r_e["Page_Depart"])
                            st.caption(f"• {r_e['Extension']} (p.{p_deb}-{p_deb + nb_p - 1})")
                        bilan = calculer_bilan_financier_classeur(df, noms_cl[0], db_path)
                        st.markdown(
                            f"<div style='background:#1A2235; border:1px solid #2D3748; border-radius:8px; padding:6px; font-size:0.78rem;'>"
                            f"💰 <b>{bilan['valeur_actuelle']:,.2f} €</b> / {bilan['valeur_potentielle']:,.2f} €<br>"
                            f"<span style='color:#F59E0B;'>Reste Std : {bilan['cout_completion_std']:,.2f} €</span></div>",
                            unsafe_allow_html=True,
                        )
                        st.progress(min(1.0, bilan["pct_financier"] / 100.0))
                    else:
                        st.markdown(f"**{img_nom}**")
                        st.caption("Non associé")
    else:
        classeurs_uniques = df_c.groupby("Nom_Classeur", as_index=False).agg(
            {"Format_Page": "first", "Image_Tranche": lambda s: next((x for x in s if str(x).strip()), "")}
        )
        classeurs_uniques["_ordre"] = classeurs_uniques["Nom_Classeur"].apply(cle_tri_naturel)
        classeurs_uniques = classeurs_uniques.sort_values("_ordre").drop(columns=["_ordre"]).reset_index(drop=True)
        cols = st.columns(min(len(classeurs_uniques), 6))
        for idx, row_cl in classeurs_uniques.iterrows():
            col_courante = cols[idx % len(cols)]
            nom_cl = row_cl["Nom_Classeur"]
            img_nom = str(row_cl["Image_Tranche"] or "").strip()
            exts_cl = df_c[df_c["Nom_Classeur"] == nom_cl].sort_values("Page_Depart")

            with col_courante:
                st.markdown(f"**📁 {nom_cl}** ({int(row_cl['Format_Page'])} cases)")
                if img_nom:
                    _afficher_tranche_calibree(url_image_classeur(img_nom), hauteur_px=220)
                for _, r_e in exts_cl.iterrows():
                    nb_c = len(df[df["Extension"] == r_e["Extension"]])
                    nb_p = max(1, ((nb_c - 1) // int(r_e["Format_Page"])) + 1) if nb_c > 0 else 1
                    p_deb = int(r_e["Page_Depart"])
                    st.caption(f"• {r_e['Extension']} (p.{p_deb}-{p_deb + nb_p - 1})")
                bilan = calculer_bilan_financier_classeur(df, nom_cl, db_path)
                st.caption(f"💰 {bilan['valeur_actuelle']:,.2f} € (Reste Std : {bilan['cout_completion_std']:,.2f} €)")
                st.progress(min(1.0, bilan["pct_financier"] / 100.0))
    st.divider()
    st.subheader("📊 Avancement Global par Extension")

    if df.empty:
        st.info("Aucune carte en base.")
        return

    f1, f2 = st.columns([2, 2])
    series_dispos = ["Toutes les séries"] + sorted(df["Serie"].dropna().unique().tolist())
    sel_serie = f1.selectbox("Filtrer par série", series_dispos, key="vg_serie")
    uniquement_commencees = f2.checkbox("Uniquement les extensions commencées", value=False, key="vg_commencees")

    df_filtre = df if sel_serie == "Toutes les séries" else df[df["Serie"] == sel_serie]

    map_cl = {}
    if not df_c.empty:
        for _, r in df_c.iterrows():
            map_cl[r["Extension"]] = f"{r['Nom_Classeur']} (p.{int(r['Page_Depart'])})"

    lignes_bilan = []
    for (serie, ext), grp in df_filtre.groupby(["Serie", "Extension"], sort=False):
        tot_cartes = len(grp)
        poss_uniq = int(grp["Possedee_Unique"].sum())
        if uniquement_commencees and poss_uniq == 0:
            continue

        pct = (poss_uniq / tot_cartes * 100.0) if tot_cartes > 0 else 0.0
        val_poss = float(grp["Valeur_Collection"].sum())

        cote_std = pd.to_numeric(grp["Cote Standard"], errors="coerce").fillna(0.0)
        cote_rev_raw = pd.to_numeric(grp["Cote Reverse"], errors="coerce").fillna(0.0)
        a_v2_mask = grp.apply(
            lambda r: carte_a_seconde_version(r["Nom"], r["Numero"], r["Total"], ext, serie),
            axis=1,
        )
        cote_rev = cote_rev_raw.where(a_v2_mask, 0.0)

        val_tot_cat = float((cote_std + cote_rev).sum())
        manq_std = float(cote_std[grp["Coll. Standard"] == 0].sum())
        manq_rev = float(cote_rev[grp["Coll. Reverse"] == 0].sum())
        budget_restant = manq_std + manq_rev

        lignes_bilan.append(
            {
                "Symbole": obtenir_chemin_symbole(ext) or None,
                "Série": serie,
                "Extension": ext,
                "Classeur": map_cl.get(ext, "Non rangée"),
                "Possédées": f"{poss_uniq} / {tot_cartes}",
                "Avancement": round(pct, 1),
                "Valeur Possédée": val_poss,
                "Budget Restant": budget_restant,
                "Valeur Set Complet": val_tot_cat,
            }
        )

    if not lignes_bilan:
        st.info("Aucune extension ne correspond aux filtres sélectionnés.")
        return

    df_bilan = pd.DataFrame(lignes_bilan).sort_values(["Série", "Extension"])

    st.dataframe(
        df_bilan,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Symbole": st.column_config.ImageColumn("Icône", width="small"),
            "Avancement": st.column_config.ProgressColumn(
                "Complétion", format="%.1f %%", min_value=0, max_value=100
            ),
            "Valeur Possédée": st.column_config.NumberColumn("Valeur Possédée", format="%.2f €"),
            "Budget Restant": st.column_config.NumberColumn("Reste à acquérir", format="%.2f €"),
            "Valeur Set Complet": st.column_config.NumberColumn("Valeur Totale Set", format="%.2f €"),
        },
    )
    st.divider()
    afficher_conseiller_et_calculateur_budget(df, db_path)
