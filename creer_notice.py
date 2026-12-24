import os

SECTIONS = [
    ("1. Démarrer l'application & Comprendre l'écran principal", [
        "Lancement : double-cliquez sur le raccourci Bureau Pokédex Manager (ou Lancer_Pokemon.bat dans C:\\Pokemon_Manager).",
        "Fermeture : fermez simplement l'onglet du navigateur et la petite fenêtre noire de terminal.",
        "Interrupteur Mode Focus (tout en haut à droite) : masque la bannière, les alertes et les 6 KPI pour libérer 40 % de hauteur d'écran sur les grands tableaux.",
        "6 indicateurs clés (KPI) : Catalogue, Uniques possédées (1 seule comptée par numéro), Valeur Collection plafonnée, Doubles (qté), Valeur Doubles et Alertes (signale un double rangé alors que la case Collection est encore à 0)."
    ]),
    ("2. Onglet 1 : Accueil Hub", [
        "Affiche 4 indicateurs synthétiques : Complétion globale (%), Variantes Spéciales, Cartes abîmées à remplacer et Extensions suivies.",
        "Présente un résumé visuel de chacun des 8 modules de l'application.",
        "Raccourcis directs Cardmarket : deux boutons pour ouvrir directement les pages de téléchargement de price_guide_6.json et products_singles_6.json."
    ]),
    ("3. Onglet 2 : Collection (Saisie & Wishlist)", [
        "Wishlist & Radar de prix : dépliez Ma Wishlist & Alertes de Prix Max, choisissez une carte, sa version et votre prix cible. Une alerte jaune s'affiche au démarrage dès que la cote passe sous ce seuil.",
        "Filtres rapides : filtrez par Série, Extension, Statut (Possédées, Manquantes, À remplacer, Variantes Spéciales, Alertes) ou par recherche Nom / Numéro.",
        "Interrupteur Variante Spéciale : affiche ou masque les colonnes dédiées (Holo Cosmos, Poké Ball, Master Ball, Tampon) uniquement quand nécessaire.",
        "Saisie & Enregistrement : modifiez les quantités dans le tableau, cochez À remplacer si la carte est abîmée, puis cliquez impérativement sur Enregistrer les modifications."
    ]),
    ("4. Onglet 3 : Vue Extension (Avancement & Classeurs)", [
        "Sélectionnez une Série et une Extension : son symbole officiel PNG s'affiche en haut et les 7 compteurs détaillent l'avancement Standard vs Reverse / Édition 1 (séries Wizards).",
        "Configuration du classeur : dépliez Rangement Classeur, Photo de Tranche & Plan Interactif des Pages pour définir le nom du classeur, le format (9 ou 16 cases), la page de départ et la photo de tranche.",
        "Bilan financier du classeur : affiche la valeur possédée, le coût restant pour finir en Standard et la valeur potentielle une fois complet.",
        "Plan interactif page par page : Vert (présente), Bleu (Reverse / Édition 1), Rouge (manquante), Jaune (à remplacer) et badge étoile (Variante Spéciale).",
        "Fiche Carte Grand Format : cliquez sur Fiche N°... sous n'importe quelle case pour afficher le visuel HD, un lien Cardmarket et modifier rapidement les quantités."
    ])
]
SECTIONS += [
    ("5. Onglet 4 : Bilan & Classeurs (Vue Globale & Budget)", [
        "Bibliothèque de Classeurs (Vue Étagère) : affiche vos tranches de classeurs, les pages occupées par chaque extension et la progression financière de chaque classeur.",
        "Avancement Global par Extension : tableau récapitulatif avec l'icône officielle, le classeur associé, la barre de complétion, la valeur possédée et le budget restant.",
        "Conseiller de finalisation : identifie les 3 extensions commencées les plus proches du 100 % et compare le coût Set Simple vs Master Set.",
        "Calculateur d'achats optimisés sous budget : saisissez un budget (ex. 40 euros), choisissez une stratégie (Économique, Complétion ou Valeur) et envoyez la sélection dans votre Wishlist en 1 clic."
    ]),
    ("6. Onglet 5 : Top Valeur (Pépites, Tendances & Graphiques)", [
        "Répartition par tranches de prix et classement Top 10 de vos cartes les plus cotées.",
        "Indicateurs avancés de marché : Top 5 Extensions en hausse, détecteur de pics anormaux (> 2x la moyenne sur 6 mois) et liste des cotes dormantes (> 90 jours sans variation).",
        "Courbes Plotly longue durée : boutons rapides 1M / 3M / 6M / 1 An / Tout, frise chronologique en bas du graphique et ligne de moyenne (les ruptures à 0 euro sont ignorées)."
    ]),
    ("7. Onglet 6 : Doubles (Préparer un échange)", [
        "Filtrez vos doubles par Série, Extension ou cote minimum.",
        "Saisissez les quantités proposées dans Proposé Std et Proposé Rev : le panier à droite calcule automatiquement le nombre total de cartes et la valeur exacte du lot."
    ]),
    ("8. Onglet 7 : Maintenance (Mise à jour des prix & Sauvegardes)", [
        "Mise à jour Cardmarket : ouvrez Cardmarket (Price-Guide), téléchargez price_guide_6.json dans Téléchargements, puis cochez Utiliser automatiquement dans Pokédex Manager et lancez la mise à jour.",
        "Sécurité intégrée : sauvegarde automatique avant chaque opération, protection des prix existants contre les ruptures à 0 euro et enregistrement historique optimisé.",
        "Coffret-fort & Audit : restauration en 1 clic parmi les 15 dernières sauvegardes, copie miroir (clé USB / OneDrive), export Excel complet et audit de cohérence."
    ]),
    ("9. Onglet 8 : Extensions (Ajouter une extension ou une promo)", [
        "Import complet : téléchargez products_singles_6.json sur Cardmarket (Product-List), choisissez l'extension française dans le menu déroulant : traduction, numérotation et téléchargement du symbole PNG sont automatiques.",
        "Ajout rapide isolé : utilisez le panneau du bas pour ajouter manuellement une carte Promo ou isolée sans fichier JSON."
    ])
]

def generer_fichiers():
    html_parts = [
        "<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'>",
        "<title>Notice Pokédex Manager V2</title>",
        "<style>body{font-family:Segoe UI,Arial,sans-serif;max-width:850px;margin:30px auto;line-height:1.55;color:#1e293b;padding:0 20px;}",
        "h1{color:#b91c1c;border-bottom:3px solid #e3350d;padding-bottom:8px;}h2{color:#0f172a;margin-top:24px;border-left:4px solid #e3350d;padding-left:10px;}",
        "li{margin-bottom:6px;}@media print{body{margin:10px;}}</style></head><body>",
        "<h1>Manuel d'utilisation — Pokédex Manager V2</h1>",
        "<p><i>Guide complet des fonctionnalités, de la gestion des classeurs et des mises à jour Cardmarket.</i></p>"
    ]
    rtf_parts = [r"{\rtf1\ansi\deff0{\fonttbl{\f0 Segoe UI;}}{\colortbl;\red185\green28\blue28;\red15\green23\blue42;}"]
    rtf_parts.append(r"\cf1\b\fs36 Manuel d'utilisation - Pok\'e9dex Manager V2\b0\cf0\fs22\par\par ")

    for titre, items in SECTIONS:
        html_parts.append(f"<h2>{titre}</h2><ul>")
        t_rtf = titre.encode("ascii", "backslashreplace").decode("ascii").replace("\\u00", "\\'")
        rtf_parts.append(rf"\cf2\b\fs26 {t_rtf}\b0\cf0\fs22\par ")
        for it in items:
            html_parts.append(f"<li>{it}</li>")
            it_rtf = it.replace("\\", "\\\\").encode("ascii", "backslashreplace").decode("ascii").replace("\\u00", "\\'")
            rtf_parts.append(rf"\bullet  {it_rtf}\par ")
        html_parts.append("</ul>")
        rtf_parts.append(r"\par ")

    html_parts.append("</body></html>")
    rtf_parts.append("}")

    with open("Notice_Pokedex_Manager_V2.html", "w", encoding="utf-8") as f:
        f.write("\n".join(html_parts))
    with open("Notice_Pokedex_Manager_V2.rtf", "w", encoding="ascii") as f:
        f.write("".join(rtf_parts))
    print("OK : Notice_Pokedex_Manager_V2.html et Notice_Pokedex_Manager_V2.rtf créés !")

if __name__ == "__main__":
    generer_fichiers()
