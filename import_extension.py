import glob
import json
import os
import re
from pathlib import Path
import pandas as pd
import requests
import streamlit as st
from regles_pokemon import carte_a_seconde_version, label_seconde_version
from audit_coherence import journaliser_action
from db_supabase import upsert_donnees, get_supabase, url_symbole_extension

TCGDEX_FR = "https://tcgdex.net"
TCGDEX_EN = "https://tcgdex.net"

def _slug_nom_extension(nom_ext: str) -> str:
    txt = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(nom_ext or "").strip().lower())
    return txt.strip("_") or "inconnu"

@st.cache_data(ttl=300)
def _lister_symboles_supabase() -> set[str]:
    try:
        fichiers = get_supabase().storage.from_("symboles-extensions").list()
        return {f["name"] for f in fichiers if isinstance(f, dict) and "name" in f}
    except Exception:
        return set()

def obtenir_chemin_symbole(nom_extension: str) -> str | None:
    if not nom_extension:
        return None
    nom_fichier = f"{_slug_nom_extension(nom_extension)}.png"
    if nom_fichier in _lister_symboles_supabase():
        return url_symbole_extension(nom_fichier)
    return None

def _uploader_symbole_supabase(nom_extension: str, contenu_bytes: bytes) -> str:
    nom_fichier = f"{_slug_nom_extension(nom_extension)}.png"
    get_supabase().storage.from_("symboles-extensions").upload(
        path=nom_fichier,
        file=contenu_bytes,
        file_options={"content-type": "image/png", "upsert": "true"}
    )
    _lister_symboles_supabase.clear()
    return url_symbole_extension(nom_fichier)

def telecharger_symbole_extension(set_id: str, nom_extension: str, symbol_url: str = "") -> str | None:
    existant = obtenir_chemin_symbole(nom_extension)
    if existant:
        return existant

    urls_candidates = []
    if symbol_url:
        urls_candidates.append(f"{symbol_url}.png" if not symbol_url.endswith(".png") else symbol_url)
    if set_id:
        urls_candidates.append(f"https://tcgdex.net{set_id.split('-')[0]}/{set_id}/symbol.png")

    for u in urls_candidates:
        try:
            r = requests.get(u, timeout=10)
            if r.status_code == 200 and len(r.content) > 100:
                return _uploader_symbole_supabase(nom_extension, r.content)
        except Exception:
            continue
    return None

def _variantes_nom_ext(nom: str) -> list[str]:
    base = cle_comparaison_nom(nom)
    variantes = [base]
    for sep in [":", " - ", " – "]:
        if sep in str(nom):
            variantes.append(cle_comparaison_nom(str(nom).split(sep, 1)[1]))
    return [v for v in dict.fromkeys(variantes) if v]

HEADERS_HTTP = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PokedexManager/2.0"}

def synchroniser_tous_symboles_base(df_actuel: pd.DataFrame) -> int:
    sets_fr = charger_sets_tcgdex_fr()
    try:
        r_en = requests.get(TCGDEX_EN, headers=HEADERS_HTTP, timeout=15)
        sets_en = r_en.json() if r_en.status_code == 200 else []
    except Exception:
        sets_en = []

    map_sets = {}
    for s in sets_en + sets_fr:
        for v in _variantes_nom_ext(s.get("name", "")):
            map_sets[v] = s

    nb_ok = 0
    for ext in df_actuel["Extension"].dropna().unique():
        if obtenir_chemin_symbole(ext):
            continue
        info = next((map_sets[v] for v in _variantes_nom_ext(ext) if v in map_sets), None)
        if info:
            res = telecharger_symbole_extension(info.get("id", ""), ext, info.get("symbol", ""))
            if res:
                nb_ok += 1
    return nb_ok

def trouver_dernier_json_telechargements(motif: str = "products_singles*.json") -> str | None:
    dossier_dl = str(Path.home() / "Downloads")
    if not os.path.isdir(dossier_dl):
        return None
    fichiers = glob.glob(os.path.join(dossier_dl, motif))
    if not fichiers:
        return None
    return max(fichiers, key=os.path.getmtime)

def charger_sets_tcgdex_fr():
    erreurs = []
    for url_api in ["https://tcgdex.net", "https://tcgdex.net"]:
        try:
            resp = requests.get(url_api, headers=HEADERS_HTTP, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and len(data) > 0:
                    return data
            erreurs.append(f"{url_api} -> HTTP {resp.status_code}")
        except Exception as e:
            erreurs.append(f"{url_api} -> {type(e).__name__}: {e}")
    if erreurs:
        st.caption(f"Détail technique TCGdex : {' | '.join(erreurs)}")
    return []

@st.cache_data(ttl=3600)
def charger_details_set_bilingue(set_id):
    fr_data, en_data = {}, {}
    try:
        r_fr = requests.get(f"{TCGDEX_FR}/{set_id}", headers=HEADERS_HTTP, timeout=15)
        if r_fr.status_code == 200:
            fr_data = r_fr.json()
        r_en = requests.get(f"{TCGDEX_EN}/{set_id}", headers=HEADERS_HTTP, timeout=15)
        if r_en.status_code == 200:
            en_data = r_en.json()
    except Exception:
        pass
    return fr_data, en_data

def _normaliser_symboles_nidoran(txt: str) -> str:
    txt = str(txt)
    txt = txt.replace("♀", " female ").replace("♂", " male ")
    txt = re.sub(r"\(\s*[Ff]\s*\)", " female ", txt)
    txt = re.sub(r"\(\s*[Mm]\s*\)", " male ", txt)
    txt = re.sub(r"\b([Nn]idoran)\s+[Ff]\b\.?", r"\1 female", txt)
    txt = re.sub(r"\b([Nn]idoran)\s+[Mm]\b\.?", r"\1 male", txt)
    return txt

def nettoyer_nom_cm(nom_brut):
    txt = _normaliser_symboles_nidoran(nom_brut).strip()
    txt = re.sub(r"\[.*?\]", "", txt)
    txt = re.sub(r"\(.*?\)", "", txt)
    return " ".join(txt.split()).strip()

def cle_comparaison_nom(nom):
    txt = _normaliser_symboles_nidoran(nom).lower().strip()
    txt = re.sub(r"\[.*?\]", "", txt)
    txt = re.sub(r"\(.*?\)", "", txt)
    remplacements = {"δ": " delta ", "★": " star ", "◇": " prism ", "é": "e", "è": "e", "ê": "e"}
    for ancien, nouveau in remplacements.items():
        txt = txt.replace(ancien, nouveau)
    for ch in ["-", "'", "’", ".", ":", "!", "?", "/", "&"]:
        txt = txt.replace(ch, " ")
    return " ".join(txt.split())

def cle_tri_numero(num_str):
    txt = str(num_str).strip()
    if txt.isdigit():
        return (0, int(txt), txt)
    chiffres = "".join(c for c in txt if c.isdigit())
    if chiffres:
        return (1, int(chiffres), txt)
    return (2, 0, txt)

def afficher_module_import_extension(df_actuel):
    st.subheader("➕ Ajouter une nouvelle extension & Symboles officiels")

    col_sym1, col_sym2 = st.columns([2, 1])
    col_sym1.info("🖼️ Téléchargez automatiquement les **symboles officiels PNG** de vos extensions sur Supabase.")
    if col_sym2.button("🖼️ Synchroniser les symboles manquants", use_container_width=True):
        with st.spinner("Téléchargement des icônes TCGdex..."):
            nb_s = synchroniser_tous_symboles_base(df_actuel)
        st.success(f"{nb_s} nouveau(x) symbole(s) envoyé(s) sur Supabase !")

    with st.expander("📁 Ajouter / remplacer manuellement le symbole PNG d'une extension", expanded=False):
        exts_toutes = sorted(df_actuel["Extension"].dropna().unique().tolist())
        exts_sans_sym = [e for e in exts_toutes if not obtenir_chemin_symbole(e)]
        u1, u2 = st.columns([1.4, 1.6])
        filtre_manq = u1.checkbox(f"Afficher uniquement celles sans symbole ({len(exts_sans_sym)})", value=len(exts_sans_sym) > 0, key="chk_sym_manq")
        liste_choix_sym = exts_sans_sym if (filtre_manq and exts_sans_sym) else exts_toutes
        ext_sym_sel = u1.selectbox("Extension cible :", liste_choix_sym, key="sel_ext_sym_manuel") if liste_choix_sym else ""
        if ext_sym_sel:
            actuel_png = obtenir_chemin_symbole(ext_sym_sel)
            if actuel_png:
                u1.image(actuel_png, width=40, caption="Symbole actuel")
            else:
                u1.caption(f"Fichier cible : `{_slug_nom_extension(ext_sym_sel)}.png`")

        fichier_png = u2.file_uploader("Choisir une image PNG (fond transparent conseillé)", type=["png"], key="up_sym_manuel")
        if fichier_png is not None and ext_sym_sel:
            if u2.button("💾 Enregistrer ce symbole pour l'extension", type="primary", key="btn_save_sym_manuel"):
                _uploader_symbole_supabase(ext_sym_sel, fichier_png.getvalue())
                journaliser_action("SYMBOLE_MANUEL", f"Symbole PNG enregistré pour {ext_sym_sel}")
                st.success(f"✅ Symbole enregistré sur Supabase pour **{ext_sym_sel}** !")
                st.rerun()
    st.divider()
    st.markdown("#### 1. Source du catalogue Cardmarket (`products_singles_6.json`)")
    c_dl1, c_dl2 = st.columns(2)
    c_dl1.link_button("🌐 Ouvrir Cardmarket (Product-List)", "https://cardmarket.com", use_container_width=True)

    dernier_dl = trouver_dernier_json_telechargements("products_singles*.json")
    utiliser_dl_auto = False
    if dernier_dl:
        nom_dl = os.path.basename(dernier_dl)
        utiliser_dl_auto = c_dl2.checkbox(f"⚡ Utiliser automatiquement : {nom_dl} (Téléchargements)", value=True)
    else:
        c_dl2.caption("Glissez-déposez ci-dessous votre fichier products_singles_6.json.")

    fichier_cat = None if utiliser_dl_auto else st.file_uploader("Glissez-déposez products_singles_6.json", type=["json"], key="cat_json")

    raw = None
    if utiliser_dl_auto and dernier_dl:
        with open(dernier_dl, "r", encoding="utf-8") as f:
            raw = json.load(f)
    elif fichier_cat is not None:
        raw = json.load(fichier_cat)

    if raw is not None:
        with st.spinner("Analyse du catalogue Cardmarket..."):
            produits = raw.get("products", raw if isinstance(raw, list) else [])
            df_cat = pd.DataFrame(produits)

        if df_cat.empty or "idProduct" not in df_cat.columns:
            st.error("Format de fichier Cardmarket non reconnu.")
            return

        df_cat["idExpansion"] = df_cat["idExpansion"].fillna(0).astype(int)
        df_cat["_nom_clean"] = df_cat["name"].apply(nettoyer_nom_cm)
        df_cat["_cle_nom"] = df_cat["_nom_clean"].apply(cle_comparaison_nom)

        sets_fr = charger_sets_tcgdex_fr()
        if not sets_fr:
            st.error("Impossible de joindre la base française TCGdex. Vérifiez votre connexion internet.")
            return

        sets_fr_recents = list(reversed(sets_fr))
        options_fr = [f"{s.get('name', '')} [{s.get('id', '')}]" for s in sets_fr_recents]
        choix_fr = st.selectbox("2. Choisissez l'extension française à importer :", options_fr)
        set_id_fr = choix_fr.split("[")[-1].replace("]", "").strip()

        details_fr, details_en = charger_details_set_bilingue(set_id_fr)
        map_bilingue, cles_set_en = {}, set()
        nom_set_fr_defaut, nom_serie_fr_defaut, total_officiel_defaut, symbol_url_defaut = "", "", "", ""

        if details_fr:
            nom_set_fr_defaut = details_fr.get("name", "")
            symbol_url_defaut = details_fr.get("symbol", "")
            serie_info = details_fr.get("serie", {})
            if isinstance(serie_info, dict):
                nom_serie_fr_defaut = serie_info.get("name", "")
            card_count = details_fr.get("cardCount", {})
            if isinstance(card_count, dict) and card_count.get("official"):
                total_officiel_defaut = str(card_count.get("official"))

            fr_par_local_id = {str(c.get("localId", "")): c.get("name", "") for c in details_fr.get("cards", [])}
            cartes_en = details_en.get("cards", []) if details_en else details_fr.get("cards", [])
            for c_en in cartes_en:
                loc_id = str(c_en.get("localId", ""))
                nom_en_ref = c_en.get("name", "")
                existe_en_fr = loc_id in fr_par_local_id
                nom_fr_ref = fr_par_local_id.get(loc_id, nom_en_ref)
                cle = cle_comparaison_nom(nom_en_ref)
                cles_set_en.add(cle)
                map_bilingue.setdefault(cle, []).append({"nom_fr": nom_fr_ref, "num": loc_id, "en_fr": existe_en_fr})

        scores_par_id = {
            id_exp: int(groupe["_cle_nom"].isin(cles_set_en).sum())
            for id_exp, groupe in df_cat.groupby("idExpansion") if id_exp != 0
        }
        ids_tries = sorted(scores_par_id.keys(), key=lambda x: scores_par_id[x], reverse=True)
        labels_cm = {
            id_exp: f"ID {id_exp} — {scores_par_id[id_exp]} cartes reconnues (sur {len(df_cat[df_cat['idExpansion'] == id_exp])}) — ex: {df_cat[df_cat['idExpansion'] == id_exp]['_nom_clean'].iloc[0]}"
            for id_exp in ids_tries
        }
        ext_cm_choisie = st.selectbox("3. Extension Cardmarket détectée automatiquement :", [labels_cm[i] for i in ids_tries])
        id_exp_sel = int(ext_cm_choisie.split(" ")[1])
        df_sub = df_cat[df_cat["idExpansion"] == id_exp_sel].sort_values("idProduct").copy()
        if not total_officiel_defaut:
            total_officiel_defaut = str(len(df_sub))

        st.divider()
        p1, p2, p3 = st.columns(3)
        series_existantes = sorted(df_actuel["Serie"].dropna().unique().tolist())
        mode_serie = p1.radio("Série cible :", ["Série existante", "Nouvelle série"], horizontal=True)
        if mode_serie == "Série existante" and series_existantes:
            idx_def = series_existantes.index(nom_serie_fr_defaut) if nom_serie_fr_defaut in series_existantes else 0
            serie_fr = p1.selectbox("Choisir la Série :", series_existantes, index=idx_def)
        else:
            serie_fr = p1.text_input("Nom de la nouvelle Série :", value=nom_serie_fr_defaut, placeholder="Ex: Soleil et Lune")

        ext_fr = p2.text_input("Nom officiel de l'Extension (FR) :", value=nom_set_fr_defaut)
        total_ext = p3.text_input("Total officiel du set :", value=total_officiel_defaut)

        ids_existants = set(df_actuel["IdProduct"].astype(int).tolist())
        lignes_prep, nb_traduites = [], 0
        for idx_fallback, (_, r) in enumerate(df_sub.iterrows(), start=1):
            idp = int(r["idProduct"])
            cle = r["_cle_nom"]
            if cle in map_bilingue and len(map_bilingue[cle]) > 0:
                corresp = map_bilingue[cle].pop(0)
                nom_final, num_final, est_officielle_fr = corresp["nom_fr"], corresp["num"], corresp.get("en_fr", True)
                if est_officielle_fr:
                    nb_traduites += 1
            else:
                nom_final, num_final, est_officielle_fr = r["_nom_clean"], f"HC-{idx_fallback}", False

            a_v2 = carte_a_seconde_version(str(nom_final), str(num_final), str(total_ext), ext_fr, serie_fr)
            lbl_v2 = label_seconde_version(ext_fr, serie_fr)
            lignes_prep.append({
                "Importer": (idp not in ids_existants) and est_officielle_fr,
                "IdProduct": idp,
                "Statut": "🆕 Officielle FR" if (idp not in ids_existants and est_officielle_fr) else ("⏭️ Hors set FR" if not est_officielle_fr else "✅ Déjà en base"),
                "Numero": str(num_final),
                "Nom (FR modifiable)": str(nom_final),
                "2ème Version": f"✅ {lbl_v2}" if a_v2 else "⛔ Aucune (1/1)",
                "Nom origine (CM)": str(r.get("name", "")),
                "_sort_key": cle_tri_numero(num_final)
            })

        df_prep = pd.DataFrame(lignes_prep).sort_values("_sort_key").drop(columns=["_sort_key"])
        st.success(f"✅ **{nb_traduites} cartes officielles FR** reconnues et cochées automatiquement.")
        df_verif = st.data_editor(df_prep, use_container_width=True, hide_index=True, disabled=["IdProduct", "Statut", "2ème Version", "Nom origine (CM)"], key="editor_import_ext")
        a_importer = df_verif[df_verif["Importer"] == True]

        if len(a_importer) > 0 and serie_fr.strip() and ext_fr.strip():
            if st.button(f"📥 Valider et importer {len(a_importer)} carte(s) en français", type="primary"):
                nouvelles_lignes = [
                    {
                        "IdProduct": int(item["IdProduct"]),
                        "Serie": serie_fr.strip(),
                        "Extension": ext_fr.strip(),
                        "Numero": str(item["Numero"]).strip(),
                        "Total": str(total_ext).strip(),
                        "Nom": str(item["Nom (FR modifiable)"]).strip(),
                        "Coll. Standard": 0,
                        "Coll. Reverse": 0,
                        "Dbles Standard": 0,
                        "Dbles Reverse": 0,
                        "Cote Standard": 0.0,
                        "Cote Reverse": 0.0,
                        "a_remplacer": 0,
                        "Coll_Speciale": 0,
                        "Type_Speciale": "",
                        "Cote_Speciale": 0.0
                    }
                    for _, item in a_importer.iterrows()
                ]
                upsert_donnees("cartes", nouvelles_lignes)
                telecharger_symbole_extension(set_id_fr, ext_fr.strip(), symbol_url_defaut)
                journaliser_action("IMPORT_EXTENSION", f"{len(nouvelles_lignes)} cartes importées dans {ext_fr.strip()}")
                st.success(f"🎉 {len(nouvelles_lignes)} cartes ajoutées dans **{serie_fr} > {ext_fr}** !")
                st.balloons()
                st.rerun()

    st.divider()
    with st.expander("⚡ Ajout rapide d'une carte isolée / Promo (sans fichier JSON)", expanded=False):
        a1, a2, a3 = st.columns(3)
        series_ex = sorted(df_actuel["Serie"].dropna().unique().tolist())
        choix_s_rapide = a1.selectbox("Série existante", ["(Nouvelle série)"] + series_ex, key="rap_s_sel")
        s_rapide = a1.text_input("Nom de la nouvelle Série", value="Promos", key="rap_s_new") if choix_s_rapide == "(Nouvelle série)" else choix_s_rapide
        exts_ex = sorted(df_actuel[df_actuel["Serie"] == s_rapide]["Extension"].dropna().unique().tolist()) if s_rapide in series_ex else []
        choix_e_rapide = a2.selectbox("Extension existante", ["(Nouvelle extension)"] + exts_ex, key="rap_e_sel")
        e_rapide = a2.text_input("Nom de la nouvelle Extension", placeholder="Ex: Promos Écarlate et Violet", key="rap_e_new") if choix_e_rapide == "(Nouvelle extension)" else choix_e_rapide
        id_rapide = a3.number_input("ID Cardmarket (ou numéro unique > 900000)", min_value=1, value=900001, step=1, key="rap_id")
        b1, b2, b3, b4 = st.columns([1, 1, 2.5, 1.2])
        num_rapide = b1.text_input("Numéro", placeholder="Ex: SVP 085", key="rap_num")
        tot_rapide = b2.text_input("Total set", placeholder="Ex: PROMO", key="rap_tot")
        nom_rapide = b3.text_input("Nom de la carte (FR)", placeholder="Ex: Pikachu", key="rap_nom")
        cote_rapide = b4.number_input("Cote Std (€)", min_value=0.0, value=0.0, step=0.5, key="rap_cote")

        if st.button("➕ Ajouter cette carte à ma base", key="btn_ajout_rapide"):
            if s_rapide.strip() and e_rapide.strip() and nom_rapide.strip():
                ids_existants = set(df_actuel["IdProduct"].astype(int).tolist())
                if int(id_rapide) in ids_existants:
                    st.error(f"L'ID {int(id_rapide)} existe déjà.")
                else:
                    upsert_donnees("cartes", [{
                        "IdProduct": int(id_rapide),
                        "Serie": s_rapide.strip(),
                        "Extension": e_rapide.strip(),
                        "Numero": num_rapide.strip(),
                        "Total": tot_rapide.strip(),
                        "Nom": nom_rapide.strip(),
                        "Coll. Standard": 0,
                        "Coll. Reverse": 0,
                        "Dbles Standard": 0,
                        "Dbles Reverse": 0,
                        "Cote Standard": float(cote_rapide),
                        "Cote Reverse": 0.0,
                        "a_remplacer": 0,
                        "Coll_Speciale": 0,
                        "Type_Speciale": "",
                        "Cote_Speciale": 0.0
                    }])
                    journaliser_action("AJOUT_RAPIDE", f"Carte ajoutée : {nom_rapide.strip()} (ID {int(id_rapide)})")
                    st.success(f"✅ Carte **{nom_rapide}** ajoutée !")
                    st.rerun()
