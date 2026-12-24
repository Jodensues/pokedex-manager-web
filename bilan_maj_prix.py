import json
import os
from datetime import datetime
import pandas as pd
import streamlit as st
from regles_pokemon import carte_a_seconde_version, calculer_emplacement_classeur
from classeurs_rangement import cle_tri_naturel
from import_extension import trouver_dernier_json_telechargements
from graphiques_cotes import enregistrer_historique_optimise
from audit_coherence import journaliser_action
from db_supabase import charger_table, upsert_donnees

def nettoyer_fausses_cotes_reverse_base(db_path: str = "") -> int:
    df = charger_table("cartes")
    if df.empty:
        return 0
    a_modifier = []
    for _, r in df.iterrows():
        if float(r.get("Cote Reverse") or 0.0) > 0 and int(r.get("Coll. Reverse") or 0) == 0 and int(r.get("Dbles Reverse") or 0) == 0:
            if not carte_a_seconde_version(r["Nom"], r["Numero"], r["Total"], r["Extension"], r["Serie"]):
                ligne = r.to_dict()
                ligne["Cote Reverse"] = 0.0
                a_modifier.append(ligne)
    if a_modifier:
        upsert_donnees("cartes", a_modifier)
    journaliser_action("NETTOYAGE_REVERSE", f"{len(a_modifier)} fausse(s) cote(s) Reverse supprimée(s)")
    return len(a_modifier)

def recuperer_cartes_passees_10_euros(db_path: str = "") -> tuple[str, pd.DataFrame]:
    df_cartes = charger_table("cartes")
    df_cl = charger_table("classeurs_extensions")
    df_hist = charger_table("historique")

    if df_hist.empty or df_cartes.empty:
        return "", pd.DataFrame()

    col_id = "IdProduct" if "IdProduct" in df_hist.columns else df_hist.columns[0]
    col_date = next((c for c in df_hist.columns if "date" in c.lower()), df_hist.columns[1])
    col_std = next((c for c in df_hist.columns if "std" in c.lower() or "standard" in c.lower()), df_hist.columns[2])
    col_rev = next((c for c in df_hist.columns if "rev" in c.lower()), df_hist.columns[3])

    dates_uniques = sorted(df_hist[col_date].dropna().unique().tolist())
    if not dates_uniques:
        return "", pd.DataFrame()

    derniere_date = dates_uniques[-1]
    hist_dernier = df_hist[df_hist[col_date] == derniere_date].drop_duplicates(subset=[col_id], keep="last").set_index(col_id)
    hist_avant = df_hist[df_hist[col_date] < derniere_date].sort_values(col_date).groupby(col_id).last()

    cfg_cl_map = {r["Extension"]: (r["Nom_Classeur"], int(r["Format_Page"]), int(r["Page_Depart"])) for _, r in df_cl.iterrows()} if not df_cl.empty else {}
    alertes = []

    for ext_tl, grp_ext in df_cartes.groupby("Extension"):
        grp_trie = grp_ext.copy()
        grp_trie["_tri"] = grp_trie["Numero"].apply(cle_tri_naturel)
        grp_trie = grp_trie.sort_values("_tri").reset_index(drop=True)
        for idx_pos, r in grp_trie.iterrows():
            pid = int(r["IdProduct"])
            has_s = int(r.get("Coll. Standard") or 0) > 0
            has_r = int(r.get("Coll. Reverse") or 0) > 0
            has_sp = int(r.get("Coll_Speciale") or 0) > 0
            if not (has_s or has_r or has_sp) or pid not in hist_dernier.index:
                continue

            cur_s = float(r.get("Cote Standard") or 0.0)
            cur_r = float(r.get("Cote Reverse") or 0.0)
            old_s = float(hist_avant.loc[pid, col_std] or 0.0) if pid in hist_avant.index else 0.0
            old_r = float(hist_avant.loc[pid, col_rev] or 0.0) if pid in hist_avant.index else 0.0

            old_max = max(old_s if has_s else 0.0, old_r if has_r else 0.0, (float(r.get("Cote_Speciale") or 0.0) or old_s) if has_sp else 0.0)
            new_max = max(cur_s if has_s else 0.0, cur_r if has_r else 0.0, (float(r.get("Cote_Speciale") or 0.0) or cur_s) if has_sp else 0.0)

            if old_max < 10.0 and new_max >= 10.0:
                if ext_tl in cfg_cl_map:
                    n_cl, f_pg, p_dep = cfg_cl_map[ext_tl]
                    emp = calculer_emplacement_classeur(idx_pos + 1, f_pg, p_dep)
                    loc_str = f"{n_cl} — Page {emp.get('page')}, Case {emp.get('case')}" if isinstance(emp, dict) else f"{n_cl} — {emp}"
                else:
                    loc_str = "Non rangée en classeur"
                alertes.append({
                    "Extension": ext_tl, "N°": r["Numero"], "Carte": r["Nom"],
                    "Avant MàJ": f"{old_max:.2f} €", "Cote Actuelle": f"{new_max:.2f} €",
                    "Emplacement Classeur": loc_str,
                })

    return str(derniere_date), pd.DataFrame(alertes)
def afficher_module_maj_prix(db_path: str = ""):
    st.subheader("🔄 Mise à jour mensuelle des cotes Cardmarket (price_guide_6.json)")

    date_snap_tl, df_tl_perm = recuperer_cartes_passees_10_euros(db_path)
    titre_tl = f"🛡️ Suivi Toploader : Cartes passées ≥ 10 € ({len(df_tl_perm)} détectée(s) au {date_snap_tl})" if date_snap_tl else "🛡️ Suivi Toploader : Cartes passées ≥ 10 €"
    with st.expander(titre_tl, expanded=not df_tl_perm.empty):
        if df_tl_perm.empty:
            st.caption("Aucune carte possédée n'a franchi le seuil des 10,00 € lors de la dernière mise à jour enregistrée.")
        else:
            st.info("Voici les cartes de ta collection qui sont passées au-dessus de **10,00 €** lors de la dernière mise à jour des prix :")
            st.dataframe(df_tl_perm, use_container_width=True, hide_index=True)

    with st.expander("🧹 Nettoyage des cotes Reverse parasites (EX, GX, V, VMAX, Secrètes...)"):
        st.caption("Remet à 0 € la cote Reverse des cartes qui n'existent pas en version Reverse (préserve les extensions Wizards Édition 1 et les cartes où tu as saisi une quantité).")
        if st.button("Lancer le nettoyage de la base actuelle", key="btn_clean_rev"):
            nb = nettoyer_fausses_cotes_reverse_base(db_path)
            st.success(f"✅ Nettoyage terminé : {nb} fausse(s) cote(s) Reverse supprimée(s) !")
            st.rerun()

    c_pg1, c_pg2 = st.columns(2)
    c_pg1.link_button("🌐 Ouvrir Cardmarket (Price-Guide)", "https://cardmarket.com", use_container_width=True)

    dernier_pg = trouver_dernier_json_telechargements("price_guide*.json")
    utiliser_pg_auto = False
    if dernier_pg:
        nom_pg = os.path.basename(dernier_pg)
        utiliser_pg_auto = c_pg2.checkbox(f"⚡ Utiliser automatiquement : {nom_pg} (Téléchargements)", value=True)
    else:
        c_pg2.caption("Glissez-déposez ci-dessous votre fichier price_guide_6.json.")

    fichier_json = None if utiliser_pg_auto else st.file_uploader("Glissez-déposez price_guide_6.json", type=["json"], key="up_price_guide")
    date_maj = st.date_input("Date de l'instantané (snapshot)", value=datetime.today()).strftime("%Y-%m-%d")

    pret_a_lancer = (utiliser_pg_auto and dernier_pg is not None) or (fichier_json is not None)
    if pret_a_lancer and st.button("🚀 Lancer la mise à jour sécurisée des prix", type="primary"):
        try:
            if utiliser_pg_auto and dernier_pg:
                with open(dernier_pg, "r", encoding="utf-8") as f:
                    raw = json.load(f)
            else:
                raw = json.load(fichier_json)
            items = raw.get("priceGuides", raw if isinstance(raw, list) else [])
            prix_map = {}
            for it in items:
                pid = it.get("idProduct")
                if pid is not None:
                    prix_map[int(pid)] = (
                        float(it.get("trend") or 0.0),
                        float(it.get("trend-holo") or 0.0)
                    )
        except Exception as e:
            st.error(f"Erreur de lecture du JSON : {e}")
            return
        df_avant = charger_table("cartes")
        lignes_maj = []
        records_upsert = []
        nb_ruptures_evitees = 0

        for _, r in df_avant.iterrows():
            pid = int(r["IdProduct"])
            old_std, old_rev = float(r.get("Cote Standard") or 0.0), float(r.get("Cote Reverse") or 0.0)
            new_std, new_rev = prix_map.get(pid, (old_std, old_rev))

            if new_std <= 0.0 and old_std > 0.0:
                new_std = old_std
                nb_ruptures_evitees += 1

            a_v2 = carte_a_seconde_version(r["Nom"], r["Numero"], r["Total"], r["Extension"], r["Serie"])
            if not a_v2:
                new_rev = 0.0
            elif new_rev <= 0.0 and old_rev > 0.0:
                new_rev = old_rev
                nb_ruptures_evitees += 1

            lignes_maj.append((new_std, new_rev, pid))
            if abs(new_std - old_std) > 1e-6 or abs(new_rev - old_rev) > 1e-6:
                rec = r.to_dict()
                rec["Cote Standard"] = new_std
                rec["Cote Reverse"] = new_rev
                records_upsert.append(rec)

        df_calc = df_avant.copy()
        df_calc["New_Std"] = [x[0] for x in lignes_maj]
        df_calc["New_Rev"] = [x[1] for x in lignes_maj]

        alertes_derive = []
        for ext, grp in df_calc.groupby("Extension"):
            val_av = (grp["Cote Standard"] + grp["Cote Reverse"]).sum()
            val_ap = (grp["New_Std"] + grp["New_Rev"]).sum()
            if val_av >= 20.0:
                var_pct = ((val_ap - val_av) / val_av) * 100.0
                if abs(var_pct) >= 30.0:
                    alertes_derive.append(f"**{ext}** : {val_av:.2f} € → {val_ap:.2f} € (**{var_pct:+.1f} %**)")

        if records_upsert:
            upsert_donnees("cartes", records_upsert)

        hist_rows = [(x[2], date_maj, x[0], x[1]) for x in lignes_maj]
        nb_hist_ajoutes = enregistrer_historique_optimise(hist_rows, db_path)
        journaliser_action("MAJ_PRIX", f"{len(lignes_maj)} cartes vérifiées, {nb_hist_ajoutes} variations enregistrées au {date_maj}")

        st.success(f"✅ {len(records_upsert)} carte(s) mise(s) à jour au {date_maj} ({nb_hist_ajoutes} nouvelles variations enregistrées dans l'historique) !")
        if nb_ruptures_evitees > 0:
            st.info(f"🛡️ {nb_ruptures_evitees} cote(s) à 0 € (rupture de stock Cardmarket) ont été ignorées pour préserver vos prix valides.")
        if alertes_derive:
            st.error("⚠️ **Alerte Dérive Snapshot (±30 % détecté) :** Vérifiez ces extensions (changement d'ID ou anomalie Cardmarket) :\n\n" + "\n".join(f"- {a}" for a in alertes_derive))

        _, df_tl_nouv = recuperer_cartes_passees_10_euros(db_path)
        if not df_tl_nouv.empty:
            st.warning(f"🛡️ **Alerte Toploader : {len(df_tl_nouv)} carte(s) possédée(s) viennent de dépasser 10,00 € !**")
            st.dataframe(df_tl_nouv, use_container_width=True, hide_index=True)

        df_calc["Possede"] = (df_calc["Coll. Standard"] > 0) | (df_calc["Coll. Reverse"] > 0) | (df_calc.get("Coll_Speciale", 0) > 0)
        df_calc["Var_Std"] = df_calc.apply(lambda x: (x["New_Std"] - x["Cote Standard"]) if (x["Cote Standard"] > 0 and x["New_Std"] > 0) else 0.0, axis=1)
        df_calc["Var_Rev"] = df_calc.apply(lambda x: (x["New_Rev"] - x["Cote Reverse"]) if (x["Cote Reverse"] > 0 and x["New_Rev"] > 0) else 0.0, axis=1)
        df_calc["Max_Var"] = df_calc[["Var_Std", "Var_Rev"]].max(axis=1)
        df_calc["Min_Var"] = df_calc[["Var_Std", "Var_Rev"]].min(axis=1)
        df_calc["Max_Prix"] = df_calc[["New_Std", "New_Rev", "Cote Standard", "Cote Reverse"]].max(axis=1)

        df_10 = df_calc[df_calc["Max_Prix"] > 10.0]
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("#### 📈 Top 10 Hausses (Possédées > 10 €)")
            st.dataframe(df_10[df_10["Possede"] & (df_10["Max_Var"] > 0)].nlargest(10, "Max_Var")[["Extension", "Numero", "Nom", "Cote Standard", "New_Std", "Cote Reverse", "New_Rev"]], hide_index=True)
            st.markdown("#### 📉 Top 10 Baisses (Possédées > 10 €)")
            st.dataframe(df_10[df_10["Possede"] & (df_10["Min_Var"] < 0)].nsmallest(10, "Min_Var")[["Extension", "Numero", "Nom", "Cote Standard", "New_Std", "Cote Reverse", "New_Rev"]], hide_index=True)
        with c2:
            st.markdown("#### 📈 Top 10 Hausses (Non possédées > 10 €)")
            st.dataframe(df_10[~df_10["Possede"] & (df_10["Max_Var"] > 0)].nlargest(10, "Max_Var")[["Extension", "Numero", "Nom", "Cote Standard", "New_Std", "Cote Reverse", "New_Rev"]], hide_index=True)
            st.markdown("#### 📉 Top 10 Baisses (Non possédées > 10 €)")
            st.dataframe(df_10[~df_10["Possede"] & (df_10["Min_Var"] < 0)].nsmallest(10, "Min_Var")[["Extension", "Numero", "Nom", "Cote Standard", "New_Std", "Cote Reverse", "New_Rev"]], hide_index=True)
