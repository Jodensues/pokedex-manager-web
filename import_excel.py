import sqlite3
import pandas as pd

FICHIER_EXCEL = "collection_pokemon.xlsx"
BASE_SQLITE = "pokemon.db"

print("1. Lecture de l'onglet 'Collection' en cours...")
df_coll = pd.read_excel(FICHIER_EXCEL, sheet_name="Collection", engine="openpyxl")

# Nettoyage des colonnes et types
df_coll = df_coll.dropna(subset=["IdProduct"])
df_coll["IdProduct"] = df_coll["IdProduct"].astype(int)
df_coll["Numero"] = df_coll["Numero"].astype(str)
df_coll["Total"] = df_coll["Total"].astype(str)

cols_int = ["Coll. Standard", "Coll. Reverse", "Dbles Standard", "Dbles Reverse"]
for col in cols_int:
    df_coll[col] = pd.to_numeric(df_coll[col], errors="coerce").fillna(0).astype(int)

cols_float = ["Cote Standard", "Cote Reverse"]
for col in cols_float:
    df_coll[col] = pd.to_numeric(df_coll[col], errors="coerce").fillna(0.0)

# On ne garde que les colonnes sources (les valeurs sont calculées dynamiquement)
colonnes_a_garder = [
    "IdProduct", "Serie", "Extension", "Numero", "Total", "Nom",
    "Coll. Standard", "Coll. Reverse", "Dbles Standard", "Dbles Reverse",
    "Cote Standard", "Cote Reverse"
]
df_cartes = df_coll[colonnes_a_garder].copy()

print(f"   -> {len(df_cartes)} cartes trouvées !")

print("2. Création de la base de données 'pokemon.db'...")
conn = sqlite3.connect(BASE_SQLITE)
df_cartes.to_sql("cartes", conn, if_exists="replace", index=False)

# Index pour des recherches instantanées
conn.execute("CREATE INDEX idx_id ON cartes(IdProduct)")
conn.execute("CREATE INDEX idx_serie ON cartes(Serie)")
conn.execute("CREATE INDEX idx_ext ON cartes(Extension)")

print("3. Lecture de l'onglet 'Historique_Cotes'...")
try:
    df_hist_raw = pd.read_excel(FICHIER_EXCEL, sheet_name="Historique_Cotes", header=None, engine="openpyxl")
    # Ligne 0 = Dates fusionnées, Ligne 1 = Cote Standard/Reverse, Ligne 2+ = Données
    dates_row = df_hist_raw.iloc[0].ffill()
    types_row = df_hist_raw.iloc[1]
    data_rows = df_hist_raw.iloc[2:].copy()
    data_rows = data_rows.dropna(subset=[0])
    ids = data_rows[0].astype(int).values

    enregistrements = []
    # Parcours par paires de colonnes à partir de la colonne C (index 2)
    for col_idx in range(2, df_hist_raw.shape[1] - 1, 2):
        date_val = str(dates_row[col_idx])[:10]
        cotes_std = pd.to_numeric(data_rows[col_idx], errors="coerce").fillna(0.0).values
        cotes_rev = pd.to_numeric(data_rows[col_idx + 1], errors="coerce").fillna(0.0).values
        for i in range(len(ids)):
            enregistrements.append((int(ids[i]), date_val, float(cotes_std[i]), float(cotes_rev[i])))

    df_hist_clean = pd.DataFrame(enregistrements, columns=["IdProduct", "Date", "Cote_Std", "Cote_Rev"])
    df_hist_clean.to_sql("historique", conn, if_exists="replace", index=False)
    conn.execute("CREATE INDEX idx_hist_id ON historique(IdProduct)")
    print(f"   -> {len(df_hist_clean)} relevés historiques importés !")
except Exception as e:
    print(f"   -> Historique ignoré ou vide ({e}), une table vide est créée.")
    conn.execute("CREATE TABLE IF NOT EXISTS historique (IdProduct INTEGER, Date TEXT, Cote_Std REAL, Cote_Rev REAL)")

conn.commit()
conn.close()
print("\n✅ IMPORTATION TERMINÉE AVEC SUCCÈS ! Le fichier 'pokemon.db' est prêt.")
