import pandas as pd
import streamlit as st
from regles_pokemon import (
    label_seconde_version,
    carte_a_seconde_version
)
from db_supabase import charger_table, upsert_donnees, get_supabase, vider_cache_donnees

def cle_tri_naturel(num_str):
    txt = str(num_str).strip()
    if "/" in txt:
        txt = txt.split("/")[0].strip()
    if txt.isdigit():
        return (0, int(txt), txt)
    chiffres = "".join(c for c in txt if c.isdigit())
    if chiffres:
        return (1, int(chiffres), txt)
    return (2, 0, txt)

def badge_priorite_manque(prix: float) -> str:
    p = float(prix or 0.0)
    if p <= 0.0:
        return "⚪ Cote inconnue"
    if p <= 2.0:
        return "🔴 Haute (≤ 2 €)"
    if p <= 10.0:
        return "🟡 Moyenne (2–10 €)"
    return "🔵 Faible (> 10 €)"

def charger_wishlist(db_path: str = "") -> pd.DataFrame:
    df_w = charger_table("wishlist")
    if df_w.empty:
        return pd.DataFrame(columns=["IdProduct", "Version", "Prix_Cible"])
    return df_w

def ajouter_ou_maj_wishlist(id_product: int, version: str, prix_cible: float, db_path: str = ""):
    upsert_donnees("wishlist", [{
        "IdProduct": int(id_product),
        "Version": str(version),
        "Prix_Cible": float(prix_cible)
    }])

def supprimer_wishlist(id_product: int, version: str, db_path: str = ""):
    supabase = get_supabase()
    supabase.table("wishlist").delete().eq("IdProduct", int(id_product)).eq("Version", str(version)).execute()
    vider_cache_donnees()

def afficher_alerte_radar_ouverture(df_cartes: pd.DataFrame, db_path: str = ""):
    df_w = charger_wishlist(db_path)
    if df_w.empty or df_cartes.empty:
        return
    df_m = df_w.merge(df_cartes, on="IdProduct", how="inner")
    bonnes_affaires = []
    for _, r in df_m.iterrows():
        cote = r["Cote Standard"] if r["Version"] == "Standard" else r["Cote Reverse"]
        if cote is not None and cote > 0 and cote <= r["Prix_Cible"]:
            lbl_v = "Standard" if r["Version"] == "Standard" else label_seconde_version(r["Extension"], r["Serie"])
            bonnes_affaires.append(
                f"**{r['Nom']}** ({r['Extension']} N°{r['Numero']} • {lbl_v}) : **{cote:.2f} €** (prix max ≤ {r['Prix_Cible']:.2f} €)"
            )
    if bonnes_affaires:
        st.warning("🎯 **Radar d'achat — Prix max atteint !**\n\n" + "\n\n".join(f"- {b}" for b in bonnes_affaires))

def afficher_panneau_gestion_wishlist(df_cartes: pd.DataFrame, db_path: str = ""):
    with st.expander("🎯 Ma Wishlist & Alertes de Prix Max", expanded=False):
        if df_cartes.empty:
            st.info("Aucune carte dans la base.")
            return
        c1, c2, c3, c4, c5 = st.columns([1.5, 1.8, 2.2, 1.3, 1])
        series = sorted(df_cartes["Serie"].dropna().unique())
        sel_s = c1.selectbox("Série", series, key="wl_serie")
        exts = sorted(df_cartes[df_cartes["Serie"] == sel_s]["Extension"].dropna().unique())
        sel_e = c2.selectbox("Extension", exts, key="wl_ext")

        sub = df_cartes[(df_cartes["Serie"] == sel_s) & (df_cartes["Extension"] == sel_e)].copy()
        sub = sub.sort_values(by="Numero", key=lambda col: col.map(cle_tri_naturel))
        sub["Libelle"] = sub["Numero"].astype(str) + "/" + sub["Total"].astype(str) + " — " + sub["Nom"].astype(str)
        sel_c = c3.selectbox("Carte", sub["Libelle"].tolist(), key="wl_carte")
        row_c = sub[sub["Libelle"] == sel_c].iloc[0]

        lbl_v2 = label_seconde_version(sel_e, sel_s)
        a_v2 = carte_a_seconde_version(row_c["Nom"], row_c["Numero"], row_c["Total"], sel_e, sel_s)
        choix_v = ["Standard", lbl_v2] if a_v2 else ["Standard"]
        sel_v = c4.selectbox("Version", choix_v, key="wl_ver")
        ver_db = "Standard" if sel_v == "Standard" else "Reverse"

        cote_actuelle = float(row_c["Cote Standard"] if ver_db == "Standard" else row_c["Cote Reverse"])
        prix_cible = c5.number_input("Prix max (€)", min_value=0.05, value=max(1.0, round(cote_actuelle * 0.85, 2)), step=0.5, key="wl_prix")

        if st.button("➕ Surveiller cette carte", key="wl_add"):
            ajouter_ou_maj_wishlist(int(row_c["IdProduct"]), ver_db, prix_cible, db_path)
            st.success(f"Alerte ajoutée pour {row_c['Nom']} ({sel_v}) ≤ {prix_cible:.2f} €")
            st.rerun()

        df_w = charger_wishlist(db_path)
        if not df_w.empty:
            df_aff = df_w.merge(df_cartes[["IdProduct", "Serie", "Extension", "Numero", "Nom", "Cote Standard", "Cote Reverse"]], on="IdProduct", how="left")
            st.markdown("**Cartes actuellement surveillées :**")
            for _, w in df_aff.iterrows():
                cote_w = w["Cote Standard"] if w["Version"] == "Standard" else w["Cote Reverse"]
                lbl_w = "Standard" if w["Version"] == "Standard" else label_seconde_version(w["Extension"], w["Serie"])
                statut = "✅ Prix atteint !" if (cote_w and cote_w > 0 and cote_w <= w["Prix_Cible"]) else "⏳ En attente"
                col_txt, col_del = st.columns([5, 1])
                col_txt.write(f"{statut} | **{w['Nom']}** ({w['Extension']} N°{w['Numero']} • {lbl_w}) — Cote : **{cote_w:.2f} €** | Prix max : **{w['Prix_Cible']:.2f} €**")
                if col_del.button("🗑️", key=f"wl_del_{int(w['IdProduct'])}_{w['Version']}"):
                    supprimer_wishlist(int(w['IdProduct']), w["Version"], db_path)
                    st.rerun()
def analyser_couts_finalisation(df_cartes: pd.DataFrame) -> pd.DataFrame:
    lignes = []
    for (serie, ext), grp in df_cartes.groupby(["Serie", "Extension"], sort=False):
        tot = len(grp)
        poss_std = int((grp["Coll. Standard"] > 0).sum())
        pct_std = (poss_std / tot * 100.0) if tot > 0 else 0.0
        pct_restant = max(0.0, 100.0 - pct_std)

        cote_std = pd.to_numeric(grp["Cote Standard"], errors="coerce").fillna(0.0)
        cote_rev_raw = pd.to_numeric(grp["Cote Reverse"], errors="coerce").fillna(0.0)
        a_v2_mask = grp.apply(lambda r: carte_a_seconde_version(r["Nom"], r["Numero"], r["Total"], ext, serie), axis=1)
        cote_rev = cote_rev_raw.where(a_v2_mask, 0.0)

        cout_simple = float(cote_std[grp["Coll. Standard"] == 0].sum())
        cout_rev_manq = float(cote_rev[grp["Coll. Reverse"] == 0].sum())
        cout_master = cout_simple + cout_rev_manq
        ratio = round(cout_simple / pct_restant, 2) if pct_restant > 0 else 0.0

        lignes.append({
            "Série": serie,
            "Extension": ext,
            "Complétion Std": round(pct_std, 1),
            "Manques Std": tot - poss_std,
            "Coût Set Simple": round(cout_simple, 2),
            "Coût Master Set": round(cout_master, 2),
            "Coût / % restant": ratio,
        })
    return pd.DataFrame(lignes)

def afficher_conseiller_et_calculateur_budget(df_cartes: pd.DataFrame, db_path: str = ""):
    st.subheader("🧭 Conseiller de finalisation & Calculateur d'achats optimisés")
    if df_cartes.empty:
        return

    df_fin = analyser_couts_finalisation(df_cartes)
    en_cours = df_fin[(df_fin["Complétion Std"] > 0) & (df_fin["Manques Std"] > 0)].sort_values(
        by=["Complétion Std", "Coût Set Simple"], ascending=[False, True]
    )

    if not en_cours.empty:
        top3 = en_cours.head(3)
        conseils = [
            f"**{r['Extension']}** ({r['Complétion Std']:.1f}% • {int(r['Manques Std'])} manques • **{r['Coût Set Simple']:.2f} €** en Set Simple / {r['Coût Master Set']:.2f} € en Master)"
            for _, r in top3.iterrows()
        ]
        st.info("🏆 **Conseiller d'ordre de complétion (extensions les plus proches du 100 %)** :\n\n" + "\n\n".join(f"- {c}" for c in conseils))

    with st.expander("📊 Comparatif détaillé Set Simple vs Master Set par extension", expanded=False):
        st.dataframe(
            df_fin.sort_values("Coût Set Simple", ascending=True),
            use_container_width=True,
            hide_index=True,
            column_config={
                "Complétion Std": st.column_config.NumberColumn("Complétion Std", format="%.1f %%"),
                "Coût Set Simple": st.column_config.NumberColumn("Coût Set Simple", format="%.2f €"),
                "Coût Master Set": st.column_config.NumberColumn("Coût Master Set", format="%.2f €"),
                "Coût / % restant": st.column_config.NumberColumn("Coût / % restant", format="%.2f €"),
            },
        )

    st.markdown("#### 🛒 Calculateur d'achats optimisés sous budget")
    b1, b2, b3 = st.columns([1.2, 2.2, 1.6])
    budget_max = b1.number_input("Votre budget (€)", min_value=5.0, max_value=5000.0, value=40.0, step=5.0, key="calc_budget")
    strategie = b2.selectbox(
        "Stratégie d'achat",
        [
            "💰 Économique (maximum de cartes différentes)",
            "🏆 Complétion (priorité aux extensions proches de 100 %)",
            "💎 Valeur (cartes chères en baisse par rapport à l'historique)",
        ],
        key="calc_strat",
    )
    mode_set = b3.radio("Versions ciblées", ["Set Simple (Standard)", "Master Set (Std + Rev)"], horizontal=False, key="calc_mode_set")

    map_comp_ext = dict(zip(df_fin["Extension"], df_fin["Complétion Std"]))
    candidats = []
    for _, r in df_cartes.iterrows():
        c_std = float(r.get("Cote Standard") or 0.0)
        if int(r.get("Coll. Standard") or 0) == 0 and c_std > 0:
            candidats.append({
                "IdProduct": int(r["IdProduct"]),
                "Extension": r["Extension"],
                "Numero": r["Numero"],
                "Nom": r["Nom"],
                "Version": "Standard",
                "Prix": c_std,
                "Variation": float(r.get("Evol_Std") or 0.0),
                "Comp_Ext": map_comp_ext.get(r["Extension"], 0.0),
                "Priorité": badge_priorite_manque(c_std),
            })
        if mode_set.startswith("Master"):
            a_v2 = carte_a_seconde_version(r["Nom"], r["Numero"], r["Total"], r["Extension"], r["Serie"])
            c_rev = float(r.get("Cote Reverse") or 0.0)
            if a_v2 and int(r.get("Coll. Reverse") or 0) == 0 and c_rev > 0:
                candidats.append({
                    "IdProduct": int(r["IdProduct"]),
                    "Extension": r["Extension"],
                    "Numero": r["Numero"],
                    "Nom": r["Nom"],
                    "Version": "Reverse",
                    "Prix": c_rev,
                    "Variation": float(r.get("Evol_Rev") or 0.0),
                    "Comp_Ext": map_comp_ext.get(r["Extension"], 0.0),
                    "Priorité": badge_priorite_manque(c_rev),
                })

    df_cand = pd.DataFrame(candidats)
    if df_cand.empty:
        st.success("Aucune carte manquante cotée trouvée !")
        return

    df_cand = df_cand[df_cand["Prix"] <= budget_max]
    if strategie.startswith("💰"):
        df_cand = df_cand.sort_values(["Prix", "Comp_Ext"], ascending=[True, False])
    elif strategie.startswith("🏆"):
        df_cand = df_cand.sort_values(["Comp_Ext", "Prix"], ascending=[False, True])
    else:
        df_cand = df_cand.sort_values(["Variation", "Prix"], ascending=[True, False])

    selection, total_depense = [], 0.0
    for _, cand in df_cand.iterrows():
        if total_depense + cand["Prix"] <= budget_max + 1e-9:
            selection.append(cand)
            total_depense += cand["Prix"]

    if not selection:
        st.warning("Aucune carte manquante ne rentre dans ce budget.")
        return

    df_sel = pd.DataFrame(selection)
    k1, k2, k3 = st.columns(3)
    k1.metric("Cartes sélectionnées", len(df_sel))
    k2.metric("Coût estimé", f"{total_depense:.2f} €")
    k3.metric("Reste budget", f"{max(0.0, budget_max - total_depense):.2f} €")
    st.caption("ℹ️ *Estimations basées sur les cotes Cardmarket hors frais de port.*")

    st.dataframe(
        df_sel[["Priorité", "Extension", "Numero", "Nom", "Version", "Prix", "Variation"]],
        use_container_width=True,
        hide_index=True,
        column_config={
            "Prix": st.column_config.NumberColumn("Cote", format="%.2f €"),
            "Variation": st.column_config.NumberColumn("Évol.", format="%+.2f €"),
        },
    )

    if st.button("🎯 Envoyer toute cette sélection dans ma Wishlist", type="primary", key="btn_export_calc_wl"):
        lots = [
            {"IdProduct": int(item["IdProduct"]), "Version": str(item["Version"]), "Prix_Cible": float(item["Prix"])}
            for _, item in df_sel.iterrows()
        ]
        upsert_donnees("wishlist", lots)
        st.success(f"✅ {len(df_sel)} carte(s) ajoutée(s) à votre Wishlist !")
