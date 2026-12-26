import re

EXTENSIONS_EDITION_1 = {
    "set de base", "base set", "jungle", "fossile", "fossil",
    "team rocket", "gym heroes", "gym challenge",
    "neo genesis", "neo discovery", "neo revelation", "neo destiny"
}

MOTS_CLES_SANS_REVERSE = [
    "-ex", " ex", "-gx", " gx", " vmax", " vstar", " v-union",
    " turbo", " break", " légende", " legend", " prime",
    " niv.x", " lv.x", " niveau x", " radieux", " radiant",
    " escouade", " tag team", " méga", " mega ", "m-", "star", "brillant", "shining"
]

TYPES_VARIANTES_SPECIALES = [
    "", "Holo Cosmos", "Poké Ball", "Master Ball",
    "Stamped / Tampon", "Promo Alternatives", "Autre"
]

def est_extension_edition_1(nom_extension: str, nom_serie: str = "") -> bool:
    ext = str(nom_extension or "").strip().lower()
    ser = str(nom_serie or "").strip().lower()
    if ext in EXTENSIONS_EDITION_1:
        return True
    if any(k in ser for k in ["wizards", "base", "gym", "neo"]):
        if "base set 2" not in ext and "legendary collection" not in ext:
            return True
    return False

def label_seconde_version(nom_extension: str, nom_serie: str = "") -> str:
    return "Édition 1" if est_extension_edition_1(nom_extension, nom_serie) else "Reverse"

def carte_a_seconde_version(nom_carte: str, numero: str, total: str, nom_extension: str, nom_serie: str = "") -> bool:
    if est_extension_edition_1(nom_extension, nom_serie):
        return True
    nom_low = f" {str(nom_carte or '').strip().lower()} "
    if re.search(r"\bv\b", nom_low):
        return False
    for mot in MOTS_CLES_SANS_REVERSE:
        if mot in nom_low:
            return False
    num_str = str(numero or "").strip()
    tot_str = str(total or "").strip()
    if num_str.isdigit() and tot_str.isdigit():
        if int(num_str) > int(tot_str):
            return False
    return True

def migrer_bdd_douce(db_path: str = ""):
    pass

def init_tables_supplementaires(db_path: str = ""):
    pass

def est_carte_unique(coll: int, coll_rev: int = 0, coll_spe: int = 0) -> bool:
    return (int(coll or 0) > 0) or (int(coll_rev or 0) > 0) or (int(coll_spe or 0) > 0)

def calculer_valeur_carte(
    coll: int, cote_std: float,
    coll_rev: int = 0, cote_rev: float = 0.0,
    coll_spe: int = 0, cote_spe: float = 0.0
) -> float:
    c_std = float(cote_std or 0.0)
    c_rev = float(cote_rev or 0.0)
    c_spe = float(cote_spe or 0.0) if float(cote_spe or 0.0) > 0 else c_std
    val = 0.0
    if int(coll or 0) > 0:
        val += c_std
    if int(coll_rev or 0) > 0:
        val += c_rev
    if int(coll_spe or 0) > 0:
        val += c_spe
    return round(val, 2)

def calculer_valeur_doubles(
    dbles_std: int, cote_std: float,
    dbles_rev: int = 0, cote_rev: float = 0.0,
    coll_std: int = 0, coll_rev: int = 0, coll_spe: int = 0
) -> dict:
    q_std = max(0, int(dbles_std or 0))
    q_rev = max(0, int(dbles_rev or 0))
    valeur = round((q_std * float(cote_std or 0.0)) + (q_rev * float(cote_rev or 0.0)), 2)
    alerte = (q_std + q_rev) > 0 and not est_carte_unique(coll_std, coll_rev, coll_spe)
    return {"valeur_doubles": valeur, "alerte_sans_collection": alerte}

def filtrer_cote_valide(nouvelle_cote: float, ancienne_cote: float = 0.0) -> float:
    n_cote = float(nouvelle_cote or 0.0)
    a_cote = float(ancienne_cote or 0.0)
    return n_cote if n_cote > 0.0 else a_cote

def calculer_emplacement_classeur(position_dans_set: int, format_page: int, page_depart: int) -> dict:
    if not position_dans_set or position_dans_set < 1:
        return {"page": None, "case": None, "coord": "-", "resume": "Non défini"}
    fmt_brut = int(format_page or 9)
    fmt = fmt_brut if fmt_brut in (4, 9, 12, 16) else 9
    cols_par_format = {4: 2, 9: 3, 12: 3, 16: 4}
    nb_cols = cols_par_format[fmt]
    idx = int(position_dans_set) - 1
    page = int(page_depart) + (idx // fmt)
    case = (idx % fmt) + 1
    ligne = ((case - 1) // nb_cols) + 1
    colonne = ((case - 1) % nb_cols) + 1
    coord = f"L{ligne}-C{colonne}"
    return {
        "page": page,
        "case": case,
        "coord": coord,
        "resume": f"Page {page} • Case {case}/{fmt} ({coord})"
    }

def cle_tri_numero(numero) -> tuple:
    s = str(numero or "").strip().lower()
    if "/" in s:
        s = s.split("/")[0].strip()
    m_num = re.match(r"^(\d+)(.*)$", s)
    if m_num:
        return (0, int(m_num.group(1)), m_num.group(2).strip())
    m_pref = re.match(r"^([a-z]+)(\d+)(.*)$", s)
    if m_pref:
        return (1, int(m_pref.group(2)), m_pref.group(1) + m_pref.group(3).strip())
    return (2, 999999, s)
