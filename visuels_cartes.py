import re
import unicodedata
import requests
import streamlit as st

TCGDEX_FR_SETS = "https://api." + "tcgdex.net/v2/fr/sets"
TCGDEX_FR_CARDS = "https://api." + "tcgdex.net/v2/fr/cards"
TCGDEX_EN_CARDS = "https://api." + "tcgdex.net/v2/en/cards"

def normaliser_texte(txt):
    s = str(txt).lower().strip()
    s = re.sub(r"^[a-z]{1,4}\d{0,2}(\.\d)?\s*[-:]\s*", "", s)
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    for ch in ["-", "'", ".", ":", "!", "?", "(", ")"]:
        s = s.replace(ch, " ")
    return " ".join(s.split())

def normaliser_num(num_str):
    txt = str(num_str).strip()
    if "/" in txt:
        txt = txt.split("/")[0].strip()
    if txt.isdigit():
        return str(int(txt))
    return txt.upper()

@st.cache_data(ttl=86400)
def charger_tous_sets_fr():
    try:
        resp = requests.get(TCGDEX_FR_SETS, timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return []

def trouver_set_id_fr(nom_extension, total_cartes=""):
    sets = charger_tous_sets_fr()
    if not sets:
        return None
    cible = normaliser_texte(nom_extension)
    if not cible:
        return None

    for s in sets:
        if normaliser_texte(s.get("name", "")) == cible:
            return s.get("id")

    candidats = []
    for s in sets:
        nom_s = normaliser_texte(s.get("name", ""))
        if cible in nom_s or nom_s in cible:
            candidats.append(s)

    if len(candidats) == 1:
        return candidats[0].get("id")
    elif len(candidats) > 1:
        for s in candidats:
            cc = s.get("cardCount", {})
            if isinstance(cc, dict) and str(cc.get("official", "")) == str(total_cartes).strip():
                return s.get("id")
        return candidats[0].get("id")

    return None

@st.cache_data(ttl=86400)
def recuperer_details_carte_fr(nom_extension, numero_carte, total_cartes=""):
    set_id = trouver_set_id_fr(nom_extension, total_cartes)
    if not set_id:
        return {"_debug": f"Extension '{nom_extension}' non trouvée sur TCGdex FR."}
    try:
        resp = requests.get(f"{TCGDEX_FR_SETS}/{set_id}", timeout=12)
        if resp.status_code != 200:
            return {"_debug": f"Erreur lecture set '{set_id}'."}
        data = resp.json()
        num_cible = normaliser_num(numero_carte)
        for c in data.get("cards", []):
            if normaliser_num(c.get("localId", "")) == num_cible:
                card_id = c.get("id")
                r_card = requests.get(f"{TCGDEX_FR_CARDS}/{card_id}", timeout=10)
                details = r_card.json() if r_card.status_code == 200 else dict(c)
                if not details.get("image") and c.get("image"):
                    details["image"] = c.get("image")
                if not details.get("image"):
                    r_en = requests.get(f"{TCGDEX_EN_CARDS}/{card_id}", timeout=10)
                    if r_en.status_code == 200:
                        details["image"] = r_en.json().get("image")
                return details
        return {"_debug": f"Numéro '{numero_carte}' introuvable dans le set '{set_id}'."}
    except Exception as e:
        return {"_debug": f"Erreur réseau : {e}"}

def afficher_carte_visuelle(row_carte):
    details = recuperer_details_carte_fr(
        row_carte["Extension"],
        row_carte["Numero"],
        row_carte.get("Total", "")
    )
    col_img, col_info = st.columns([1, 2])

    with col_img:
        img_base = details.get("image") if isinstance(details, dict) else None
        if img_base:
            url_finale = img_base if img_base.endswith((".png", ".webp", ".jpg")) else f"{img_base}/high.png"
            st.image(url_finale, use_container_width=True)
        else:
            msg_debug = details.get("_debug", "Visuel officiel non disponible.") if isinstance(details, dict) else "Visuel non disponible."
            st.info(f"🖼️ {msg_debug}")

    with col_info:
        st.markdown(f"### {row_carte['Nom']} (`{row_carte['Numero']}/{row_carte['Total']}`)")
        st.write(f"**Série :** {row_carte['Serie']} — **Extension :** {row_carte['Extension']}")
        if isinstance(details, dict) and "_debug" not in details:
            rarete = details.get("rarity", "Non précisée")
            illustrateur = details.get("illustrator", "Non précisé")
            st.write(f"**Rareté :** {rarete} | **Illustrateur :** {illustrateur}")
        c1, c2 = st.columns(2)
        c1.metric("Cote Standard", f"{row_carte['Cote Standard']:.2f} €", f"En coll. : {int(row_carte['Coll. Standard'])} | Dbles : {int(row_carte['Dbles Standard'])}")
        c2.metric("Cote Reverse", f"{row_carte['Cote Reverse']:.2f} €", f"En coll. : {int(row_carte['Coll. Reverse'])} | Dbles : {int(row_carte['Dbles Reverse'])}")
