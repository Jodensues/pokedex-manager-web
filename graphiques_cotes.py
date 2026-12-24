from datetime import datetime, timedelta
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from regles_pokemon import label_seconde_version, carte_a_seconde_version
from visuels_cartes import afficher_carte_visuelle
from db_supabase import charger_table, upsert_donnees, get_supabase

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

def enregistrer_historique_optimise(releves: list[tuple], db_path: str = "") -> int:
    """
    releves : liste de tuples (IdProduct, Date_str, Cote_Std, Cote_Rev).
    N'insère en base que si au moins une cote > 0 a réellement changé depuis le dernier relevé.
    """
    if not releves:
        return 0
    df_h = charger_table("historique")
    derniers = {}
    if not df_h.empty:
        df_last = df_h.sort_values("Date").drop_duplicates(subset=["IdProduct"], keep="last")
        for _, row in df_last.iterrows():
            derniers[int(row["IdProduct"])] = (
                round(float(row.get("Cote_Std") or 0.0), 2),
                round(float(row.get("Cote_Rev") or 0.0), 2),
            )

    a_inserer = []
    for idp, dt, c_std, c_rev in releves:
        idp_int = int(idp)
        s_new = round(float(c_std or 0.0), 2)
        r_new = round(float(c_rev or 0.0), 2)
        if s_new <= 0.0 and r_new <= 0.0:
            continue
        prev = derniers.get(idp_int)
        if prev is None or prev != (s_new, r_new):
            a_inserer.append({
                "IdProduct": idp_int,
                "Date": str(dt),
                "Cote_Std": s_new,
                "Cote_Rev": r_new,
            })

    if a_inserer:
        upsert_donnees("historique", a_inserer)
    return len(a_inserer)

def afficher_indicateurs_marche_avances(df_cartes: pd.DataFrame, db_path: str = ""):
    st.subheader("🧭 Indicateurs avancés de marché & Tendances longue durée")
    df_h = charger_table("historique")

    df_poss = df_cartes[df_cartes["Possedee_Unique"] == 1].copy()
    if df_poss.empty:
        st.info("Aucune carte possédée pour analyser les tendances.")
        return

    c_ext, c_pic, c_dorm = st.columns(3)

    with c_ext:
        st.markdown("##### 🚀 Top 5 Extensions en hausse")
        df_poss["Evol_Tot_Carte"] = df_poss["Evol_Std"].fillna(0.0) + df_poss["Evol_Rev"].fillna(0.0)
        top_ext = (
            df_poss.groupby("Extension", as_index=False)["Evol_Tot_Carte"]
            .sum()
            .sort_values("Evol_Tot_Carte", ascending=False)
            .head(5)
        )
        top_ext = top_ext[top_ext["Evol_Tot_Carte"] > 0]
        if top_ext.empty:
            st.caption("Aucune hausse récente mesurée.")
        else:
            st.dataframe(
                top_ext,
                use_container_width=True,
                hide_index=True,
                column_config={"Evol_Tot_Carte": st.column_config.NumberColumn("Variation", format="%+.2f €")},
            )
    with c_pic:
        st.markdown("##### ⚡ Pics anormaux (> 2× moy. 6 mois)")
        pics = []
        if not df_h.empty:
            df_h["Date_dt"] = pd.to_datetime(df_h["Date"], errors="coerce")
            limite_6m = pd.Timestamp(datetime.now() - timedelta(days=183))
            h_6m = df_h[(df_h["Date_dt"] >= limite_6m) & (df_h["Cote_Std"] > 0)]
            if not h_6m.empty:
                moy_6m = h_6m.groupby("IdProduct")["Cote_Std"].mean().to_dict()
                for _, r in df_poss.iterrows():
                    idp = int(r["IdProduct"])
                    c_act = float(r.get("Cote Standard") or 0.0)
                    m_hist = moy_6m.get(idp, 0.0)
                    if c_act >= 5.0 and m_hist > 0 and c_act > (2.0 * m_hist):
                        pics.append({
                            "Nom": r["Nom"],
                            "Extension": r["Extension"],
                            "Actuelle": c_act,
                            "Moy. 6M": round(m_hist, 2),
                        })
        if not pics:
            st.caption("Aucun pic anormal (> 2× moyenne 6 mois) détecté.")
        else:
            st.dataframe(
                pd.DataFrame(pics).sort_values("Actuelle", ascending=False).head(8),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Actuelle": st.column_config.NumberColumn("Cote", format="%.2f €"),
                    "Moy. 6M": st.column_config.NumberColumn("Moy. 6M", format="%.2f €"),
                },
            )

    with c_dorm:
        st.markdown("##### 💤 Cotes dormantes (> 90j sans variation)")
        dormantes = []
        if not df_h.empty:
            df_h_val = df_h[df_h["Cote_Std"] > 0].copy()
            df_h_val["Date_dt"] = pd.to_datetime(df_h_val["Date"], errors="coerce")
            limite_90j = pd.Timestamp(datetime.now() - timedelta(days=90))
            stats_h = df_h_val.groupby("IdProduct").agg(
                nb_rel=("Cote_Std", "count"),
                min_c=("Cote_Std", "min"),
                max_c=("Cote_Std", "max"),
                first_dt=("Date_dt", "min"),
            )
            stagnants = stats_h[(stats_h["nb_rel"] >= 2) & (stats_h["min_c"] == stats_h["max_c"]) & (stats_h["first_dt"] <= limite_90j)]
            for idp in stagnants.index:
                match = df_poss[df_poss["IdProduct"] == idp]
                if not match.empty:
                    r = match.iloc[0]
                    c_act = float(r.get("Cote Standard") or 0.0)
                    if c_act >= 5.0:
                        dormantes.append({"Nom": r["Nom"], "Extension": r["Extension"], "Cote": c_act})
        if not dormantes:
            st.caption("Aucune carte dormante (≥ 5 € sur > 90j) détectée.")
        else:
            st.dataframe(
                pd.DataFrame(dormantes).sort_values("Cote", ascending=False).head(8),
                use_container_width=True,
                hide_index=True,
                column_config={"Cote": st.column_config.NumberColumn("Cote", format="%.2f €")},
            )
def afficher_module_graphiques(df_cartes):
    afficher_indicateurs_marche_avances(df_cartes)
    st.divider()
    st.subheader("📈 Suivi graphique longue durée de l'évolution des cotes")
    st.caption("Explorez l'historique sur 1 mois, 3 mois, 6 mois, 1 an ou depuis l'origine (les ruptures à 0 € sont ignorées).")

    filtre_poss = st.checkbox("Uniquement les cartes possédées", value=True, key="gfx_poss_only")
    df_source = df_cartes[df_cartes["Possedee_Unique"] == 1].copy() if filtre_poss else df_cartes.copy()
    if df_source.empty:
        st.info("Aucune carte disponible avec ce filtre.")
        return

    g1, g2, g3 = st.columns([2, 2, 3])
    series_gfx = ["Toutes les séries"] + sorted(df_source["Serie"].dropna().unique().tolist())
    sel_s_gfx = g1.selectbox("Série", series_gfx, key="gfx_serie")
    if sel_s_gfx != "Toutes les séries":
        df_source = df_source[df_source["Serie"] == sel_s_gfx]

    exts_gfx = ["Toutes les extensions"] + sorted(df_source["Extension"].dropna().unique().tolist())
    sel_e_gfx = g2.selectbox("Extension", exts_gfx, key="gfx_ext")
    if sel_e_gfx != "Toutes les extensions":
        df_source = df_source[df_source["Extension"] == sel_e_gfx]

    df_source = df_source.sort_values(
        by=["Extension", "Numero"],
        key=lambda col: col.map(cle_tri_naturel) if col.name == "Numero" else col.astype(str)
    )
    options_cartes = [
        f"{r['Numero']}/{r['Total']} — {r['Nom']} ({r['Extension']}) [ID:{int(r['IdProduct'])}]"
        for _, r in df_source.iterrows()
    ]
    carte_choisie = g3.selectbox("Choisir une carte :", options_cartes, key="gfx_carte")
    id_prod_sel = int(carte_choisie.split("[ID:")[-1].replace("]", "").strip())
    row_carte = df_source[df_source["IdProduct"] == id_prod_sel].iloc[0]
    with st.expander("🖼️ Voir l'illustration officielle HD de cette carte", expanded=False):
        afficher_carte_visuelle(row_carte)

    lbl_v2 = label_seconde_version(row_carte["Extension"], row_carte["Serie"])
    a_v2 = carte_a_seconde_version(row_carte["Nom"], row_carte["Numero"], row_carte["Total"], row_carte["Extension"], row_carte["Serie"])

    res_h = get_supabase().table("historique").select("Date, Cote_Std, Cote_Rev").eq("IdProduct", id_prod_sel).order("Date").execute()
    df_h = pd.DataFrame(res_h.data) if res_h.data else pd.DataFrame()

    if df_h.empty:
        st.warning("Aucun historique enregistré pour cette carte.")
        return

    df_h["Std_Valide"] = df_h["Cote_Std"].apply(lambda x: x if pd.notna(x) and x > 0 else None)
    df_h["Rev_Valide"] = df_h["Cote_Rev"].apply(lambda x: x if (a_v2 and pd.notna(x) and x > 0) else None)

    std_series = df_h["Std_Valide"].dropna()
    rev_series = df_h["Rev_Valide"].dropna()

    act_std = std_series.iloc[-1] if not std_series.empty else 0.0
    min_std = std_series.min() if not std_series.empty else 0.0
    max_std = std_series.max() if not std_series.empty else 0.0
    moy_std = std_series.mean() if not std_series.empty else 0.0
    diff_std = act_std - (std_series.iloc[0] if not std_series.empty else 0.0)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Cote Std actuelle", f"{act_std:.2f} €", f"{diff_std:+.2f} €")
    k2.metric("Min / Max Std", f"{min_std:.2f} € / {max_std:.2f} €")
    k3.metric("Moyenne Std (hors 0 €)", f"{moy_std:.2f} €")
    if a_v2 and not rev_series.empty:
        k4.metric(f"Cote {lbl_v2} (Max)", f"{rev_series.iloc[-1]:.2f} € ({rev_series.max():.2f} €)")
    else:
        k4.metric("Relevés valides", f"{len(std_series)} point(s)")

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df_h["Date"], y=df_h["Std_Valide"],
        mode="lines+markers", name="Standard",
        line=dict(color="#3B82F6", width=3), marker=dict(size=7),
        connectgaps=True, hovertemplate="%{x}<br><b>Standard :</b> %{y:.2f} €<extra></extra>"
    ))

    if moy_std > 0:
        fig.add_hline(
            y=moy_std, line_dash="dot", line_color="#F59E0B",
            annotation_text=f"Moy. Std ({moy_std:.2f} €)", annotation_position="top left"
        )

    if a_v2 and not rev_series.empty:
        fig.add_trace(go.Scatter(
            x=df_h["Date"], y=df_h["Rev_Valide"],
            mode="lines+markers", name=lbl_v2,
            line=dict(color="#E3350D", width=3), marker=dict(size=7),
            connectgaps=True, hovertemplate=f"%{{x}}<br><b>{lbl_v2} :</b> %{{y:.2f}} €<extra></extra>"
        ))

    fig.update_layout(
        title=f"Évolution de {row_carte['Nom']} ({row_carte['Extension']} • {row_carte['Numero']}/{row_carte['Total']})",
        xaxis_title="Date du relevé", yaxis_title="Cote (€)",
        hovermode="x unified", template="plotly_dark",
        paper_bgcolor="#1A2235", plot_bgcolor="#111625",
        height=440,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(
            rangeselector=dict(
                bgcolor="#1E2638", activecolor="#E3350D",
                buttons=[
                    dict(count=1, label="1M", step="month", stepmode="backward"),
                    dict(count=3, label="3M", step="month", stepmode="backward"),
                    dict(count=6, label="6M", step="month", stepmode="backward"),
                    dict(count=1, label="1 An", step="year", stepmode="backward"),
                    dict(step="all", label="Tout"),
                ],
            ),
            rangeslider=dict(visible=True, bgcolor="#1E2638"),
            type="date",
        ),
    )
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("📋 Voir le tableau détaillé des relevés enregistrés"):
        df_aff = df_h[["Date", "Cote_Std", "Cote_Rev"]].rename(columns={
            "Cote_Std": "Cote Standard (€)",
            "Cote_Rev": f"Cote {lbl_v2} (€)"
        })
        st.dataframe(df_aff, use_container_width=True, hide_index=True)
