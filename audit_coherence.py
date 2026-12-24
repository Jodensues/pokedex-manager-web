import logging
import os
from datetime import datetime
import pandas as pd
import streamlit as st
from regles_pokemon import carte_a_seconde_version, calculer_emplacement_classeur
from db_supabase import charger_table, upsert_donnees, supprimer_par_liste

LOG_FILE = "pokemon_manager.log"

def _configurer_logger():
    logger = logging.getLogger("PokemonManager")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        try:
            fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
            formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%Y-%m-%d %H:%M:%S")
            fh.setFormatter(formatter)
            logger.addHandler(fh)
        except Exception:
            pass
    return logger

LOGGER = _configurer_logger()

def journaliser_action(action: str, details: str = "", niveau: str = "INFO"):
    msg = f"[{action}] {details}".strip()
    if niveau.upper() == "ERROR":
        LOGGER.error(msg)
    elif niveau.upper() == "WARNING":
        LOGGER.warning(msg)
    else:
        LOGGER.info(msg)

    if "session_logs" not in st.session_state:
        st.session_state["session_logs"] = []
    horodatage = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    st.session_state["session_logs"].append(f"{horodatage} | {niveau.upper()} | {msg}")

def lire_derniers_logs(nb_lignes: int = 80) -> list[str]:
    logs = list(st.session_state.get("session_logs", []))
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                lignes_fichier = [l.strip() for l in f.readlines() if l.strip()]
            for l in lignes_fichier:
                if l not in logs:
                    logs.append(l)
        except Exception:
            pass
    return logs[-nb_lignes:][::-1]

def detecter_doublons_informatiques(db_path: str = "") -> pd.DataFrame:
    df = charger_table("cartes")
    if df.empty:
        return pd.DataFrame()
    df["_cle"] = (
        df["Extension"].fillna("").str.strip().str.lower() + "|" +
        df["Numero"].fillna("").astype(str).str.strip().str.lower() + "|" +
        df["Nom"].fillna("").str.strip().str.lower()
    )
    doublons = df[df.duplicated(subset=["_cle"], keep=False)].sort_values(by=["Extension", "Numero", "IdProduct"])
    return doublons.drop(columns=["_cle"])
def fusionner_doublons_informatiques(db_path: str = "") -> int:
    doublons = detecter_doublons_informatiques(db_path)
    if doublons.empty:
        return 0

    groupes = doublons.groupby([
        doublons["Extension"].fillna("").str.strip().str.lower(),
        doublons["Numero"].fillna("").astype(str).str.strip().str.lower(),
        doublons["Nom"].fillna("").str.strip().str.lower()
    ])
    a_mettre_a_jour = []
    ids_a_supprimer = []

    for _, grp in groupes:
        if len(grp) < 2:
            continue
        grp_trie = grp.sort_values(by=["Coll. Standard", "Coll. Reverse", "IdProduct"], ascending=[False, False, True])
        rec = grp_trie.iloc[0].to_dict()
        rec["Coll. Standard"] = int(grp_trie["Coll. Standard"].fillna(0).sum())
        rec["Coll. Reverse"] = int(grp_trie["Coll. Reverse"].fillna(0).sum())
        rec["Dbles Standard"] = int(grp_trie["Dbles Standard"].fillna(0).sum())
        rec["Dbles Reverse"] = int(grp_trie["Dbles Reverse"].fillna(0).sum())
        rec["Cote Standard"] = float(grp_trie["Cote Standard"].fillna(0.0).max())
        rec["Cote Reverse"] = float(grp_trie["Cote Reverse"].fillna(0.0).max())
        a_mettre_a_jour.append(rec)
        ids_a_supprimer.extend(grp_trie.iloc[1:]["IdProduct"].astype(int).tolist())

    if a_mettre_a_jour:
        upsert_donnees("cartes", a_mettre_a_jour)
    if ids_a_supprimer:
        supprimer_par_liste("cartes", "IdProduct", ids_a_supprimer)

    journaliser_action("FUSION_DOUBLONS", f"{len(ids_a_supprimer)} doublon(s) fusionné(s)")
    return len(ids_a_supprimer)

def executer_audit_coherence(db_path: str = "", corriger_auto: bool = False) -> dict:
    df = charger_table("cartes")
    df_cls = charger_table("classeurs_extensions")

    anomalies = {"quantites_negatives": 0, "cotes_negatives": 0, "fausses_reverses": 0, "collisions_classeurs": [], "doublons": 0}
    if df.empty:
        return anomalies

    cols_qte = [c for c in ["Coll. Standard", "Coll. Reverse", "Coll_Speciale", "Dbles Standard", "Dbles Reverse"] if c in df.columns]
    cols_cote = [c for c in ["Cote Standard", "Cote Reverse", "Cote_Speciale"] if c in df.columns]

    lignes_modifiees = {}
    for _, row in df.iterrows():
        pid = int(row["IdProduct"])
        rec = row.to_dict()
        modif = False

        for c in cols_qte:
            if int(rec.get(c) or 0) < 0:
                anomalies["quantites_negatives"] += 1
                if corriger_auto:
                    rec[c] = 0
                    modif = True

        for c in cols_cote:
            if float(rec.get(c) or 0.0) < 0.0:
                anomalies["cotes_negatives"] += 1
                if corriger_auto:
                    rec[c] = 0.0
                    modif = True

        autorise_rev = carte_a_seconde_version(
            rec.get("Nom", ""), rec.get("Numero", ""), rec.get("Total", ""),
            rec.get("Extension", ""), rec.get("Serie", "")
        )
        if not autorise_rev and (float(rec.get("Cote Reverse") or 0.0) > 0.0 or int(rec.get("Coll. Reverse") or 0) > 0):
            anomalies["fausses_reverses"] += 1
            if corriger_auto:
                rec["Cote Reverse"] = 0.0
                rec["Coll. Reverse"] = 0
                modif = True

        if modif:
            lignes_modifiees[pid] = rec

    if corriger_auto and lignes_modifiees:
        upsert_donnees("cartes", list(lignes_modifiees.values()))

    anomalies["doublons"] = len(detecter_doublons_informatiques(db_path))

    if not df_cls.empty:
        emplacements_vus = {}
        for _, cls_row in df_cls.iterrows():
            ext = cls_row.get("Extension", "")
            nom_cls = cls_row.get("Nom_Classeur", "")
            fmt = int(cls_row.get("Format_Page") or 9)
            p_dep = int(cls_row.get("Page_Depart") or 1)
            if not nom_cls:
                continue
            sous_df = df[df["Extension"] == ext].reset_index(drop=True)
            for idx, c_row in sous_df.iterrows():
                emp = calculer_emplacement_classeur(idx + 1, fmt, p_dep)
                cle_emp = (nom_cls, emp["page"], emp["case"])
                if cle_emp in emplacements_vus:
                    anomalies["collisions_classeurs"].append(
                        f"{nom_cls} P.{emp['page']} Case {emp['case']} : {emplacements_vus[cle_emp]} vs {ext} #{c_row.get('Numero', '')}"
                    )
                else:
                    emplacements_vus[cle_emp] = f"{ext} #{c_row.get('Numero', '')}"

    if corriger_auto:
        journaliser_action("AUDIT_CORRECTION", f"Corrections appliquées : {anomalies}")
    return anomalies
