import math
import streamlit as st
import pandas as pd
from supabase import create_client, Client

def _nettoyer_records(records: list) -> list:
    propres = []
    for row in records:
        ligne = {}
        for k, v in row.items():
            if v is None or pd.isna(v):
                ligne[k] = None
            elif isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                ligne[k] = None
            else:
                ligne[k] = v
        propres.append(ligne)
    return propres

@st.cache_resource
def get_supabase() -> Client:
    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_KEY"]
    return create_client(url, key)

@st.cache_data(ttl=300)
def charger_table(nom_table: str) -> pd.DataFrame:
    supabase = get_supabase()
    toutes_lignes = []
    pas = 1000
    debut = 0
    while True:
        res = supabase.table(nom_table).select("*").range(debut, debut + pas - 1).execute()
        if not res.data:
            break
        toutes_lignes.extend(res.data)
        if len(res.data) < pas:
            break
        debut += pas
    return pd.DataFrame(toutes_lignes)

def vider_cache_donnees():
    charger_table.clear()

def upsert_donnees(nom_table: str, records: list):
    if not records:
        return
    records_propres = _nettoyer_records(records)
    supabase = get_supabase()
    for i in range(0, len(records_propres), 500):
        supabase.table(nom_table).upsert(records_propres[i:i + 500]).execute()
    vider_cache_donnees()

def maj_ligne(nom_table: str, col_cle: str, val_cle, donnees: dict):
    donnees_propres = _nettoyer_records([donnees])[0]
    supabase = get_supabase()
    supabase.table(nom_table).update(donnees_propres).eq(col_cle, val_cle).execute()
    vider_cache_donnees()

def supprimer_ligne(nom_table: str, colonne: str, valeur):
    supabase = get_supabase()
    supabase.table(nom_table).delete().eq(col_cle if False else colonne, valeur).execute()
    vider_cache_donnees()

def supprimer_par_liste(nom_table: str, colonne: str, valeurs: list):
    if not valeurs:
        return
    supabase = get_supabase()
    for i in range(0, len(valeurs), 200):
        supabase.table(nom_table).delete().in_(colonne, valeurs[i:i + 200]).execute()
    vider_cache_donnees()

def url_image_classeur(nom_fichier: str) -> str:
    if not nom_fichier:
        return ""
    base = st.secrets["SUPABASE_URL"].rstrip("/")
    return f"{base}/storage/v1/object/public/images-classeurs/{nom_fichier}"

def url_symbole_extension(nom_fichier: str) -> str:
    if not nom_fichier:
        return ""
    base = st.secrets["SUPABASE_URL"].rstrip("/")
    return f"{base}/storage/v1/object/public/symboles-extensions/{nom_fichier}"
