import io
import json
from datetime import datetime
import pandas as pd
from db_supabase import charger_table, upsert_donnees

def charger_config_sauvegarde() -> dict:
    return {"dossier_miroir": "Supabase Cloud (Automatique)", "auto_backup_demarrage": True, "retention_jours": 30}

def enregistrer_config_sauvegarde(cfg_ou_dossier, auto_pre_op: bool = True):
    pass

def verifier_integrite_db(db_path: str = "") -> tuple[bool, str]:
    try:
        df = charger_table("cartes")
        return True, f"Connexion Supabase OK ({len(df)} cartes)"
    except Exception as e:
        return False, str(e)

def creer_sauvegarde_db(prefixe: str = "auto", dossier_miroir: str = None) -> str:
    horodatage = datetime.now().strftime("%Y-%m-%d_%Hh%Mm%S")
    return f"Snapshot_Cloud_Supabase_{prefixe}_{horodatage}"

def generer_backup_json() -> bytes:
    payload = {
        "date_export": datetime.now().isoformat(),
        "cartes": charger_table("cartes").to_dict(orient="records"),
        "historique": charger_table("historique").to_dict(orient="records"),
        "classeurs_extensions": charger_table("classeurs_extensions").to_dict(orient="records"),
        "wishlist": charger_table("wishlist").to_dict(orient="records"),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")

def restaurer_backup_json(contenu_bytes: bytes) -> tuple[bool, str]:
    try:
        data = json.loads(contenu_bytes.decode("utf-8"))
        for table in ["cartes", "classeurs_extensions", "wishlist"]:
            lignes = data.get(table, [])
            if lignes:
                upsert_donnees(table, lignes)
        return True, "Données restaurées avec succès dans Supabase !"
    except Exception as e:
        return False, f"Erreur lors de la restauration JSON : {e}"

def lister_sauvegardes() -> list[dict]:
    return []

def restaurer_sauvegarde_db(nom_fichier: str, db_path: str = "") -> tuple[bool, str]:
    return False, "Utilisez l'export/import JSON Cloud ci-dessus."

def generer_excel_complet():
    df = charger_table("cartes")
    df_hist = charger_table("historique")

    if df.empty:
        df = pd.DataFrame(columns=["IdProduct", "Serie", "Extension", "Numero", "Total", "Nom"])

    for col_def, val_def in [("Coll_Speciale", 0), ("Cote_Speciale", 0.0)]:
        if col_def not in df.columns:
            df[col_def] = val_def

    cote_spe_eff = df["Cote_Speciale"].where(df["Cote_Speciale"] > 0, df["Cote Standard"])
    df["Valeur Collection"] = (
        ((df["Coll. Standard"] > 0).astype(int) * df["Cote Standard"]) +
        ((df["Coll. Reverse"] > 0).astype(int) * df["Cote Reverse"]) +
        ((df["Coll_Speciale"] > 0).astype(int) * cote_spe_eff)
    )
    df["Valeur Doubles"] = (df["Dbles Standard"] * df["Cote Standard"]) + (df["Dbles Reverse"] * df["Cote Reverse"])

    colonnes_base = [
        "IdProduct", "Serie", "Extension", "Numero", "Total", "Nom",
        "Coll. Standard", "Coll. Reverse", "Coll_Speciale",
        "Dbles Standard", "Dbles Reverse",
        "Cote Standard", "Cote Reverse", "Cote_Speciale",
        "Valeur Collection", "Valeur Doubles"
    ]
    colonnes_ordre = [c for c in colonnes_base if c in df.columns]
    df_export = df[colonnes_ordre]

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_export.to_excel(writer, sheet_name="Collection", index=False)
        if not df_hist.empty:
            piv_std = df_hist.pivot_table(index="IdProduct", columns="Date", values="Cote_Std", aggfunc="last")
            piv_rev = df_hist.pivot_table(index="IdProduct", columns="Date", values="Cote_Rev", aggfunc="last")
            piv_std.columns = [f"{d} - Std" for d in piv_std.columns]
            piv_rev.columns = [f"{d} - Rev" for d in piv_rev.columns]
            df_hist_out = df[["IdProduct", "Nom"]].merge(piv_std, on="IdProduct", how="left").merge(piv_rev, on="IdProduct", how="left")
            df_hist_out.to_excel(writer, sheet_name="Historique_Cotes", index=False)

    buffer.seek(0)
    return buffer
