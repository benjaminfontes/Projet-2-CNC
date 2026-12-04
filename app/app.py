"""
Grand Angle 2.0 — Le ciné à la carte (catalogue élargi, mis à jour automatiquement)
Application Streamlit : choisir un film selon son émotion (6 salles = 6 émotions).

Le catalogue (catalogue/films.csv) est reconstruit chaque nuit par pipeline/construire_catalogue.py
(GitHub Actions). L'application relit le fichier dès qu'il change.

Lancement, depuis la racine du projet :
    streamlit run app/app.py
"""

from pathlib import Path
import pandas as pd
import streamlit as st
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors
import streamlit.components.v1 as components



# =============================================================================
# 1. CONFIGURATION
# =============================================================================

st.set_page_config(page_title="Grand Angle", page_icon="🎬", layout="wide")

# Chemin calculé depuis app.py : fonctionne quel que soit le dossier de lancement
FICHIER = Path(__file__).parent.parent / "catalogue" / "films.csv"
FICHIER_DATE = Path(__file__).parent.parent / "catalogue" / "derniere_mise_a_jour.txt"
NOTE_MINIMALE = 7.0          # seuil du catalogue (voir pipeline/construire_catalogue.py)

LOGO = Path(__file__).parent / "assets" / "logo_grand_angle.png"

# Les 6 salles du cinéma : une émotion = une salle
SALLES = {
    "rire":       {"salle": 1, "nom": "Comédies", "icone": "😂", "couleur": "#F5C518",
                   "accroche": "Les genres pour rire ensemble : Comédies, Animation et films familiaux."},
    "frissonner": {"salle": 2, "nom": "Frissons",       "icone": "😱", "couleur": "#8E44AD",
                   "accroche": "Les genres pour avoir le cœur qui bat : Thrillers, Polars et films d'horreur."},
    "emouvoir":   {"salle": 3, "nom": "Émotions",       "icone": "😢", "couleur": "#E84393",
                   "accroche": "Les genres pour fondre d'émotions : Romances, Drames et films musicaux."},
    "evader":     {"salle": 4, "nom": "Évasion",        "icone": "🚀", "couleur": "#00B894",
                   "accroche": "Les genres pour partir ailleurs : Aventure, Fantastique et Science-Fiction."},
    "reflechir":  {"salle": 5, "nom": "Réflexion",      "icone": "🧠", "couleur": "#0984E3",
                   "accroche": "Les genres pour comprendre le monde : Documentaires, Biographies et films historiques."},
    "vibrer":     {"salle": 6, "nom": "Adrénaline",     "icone": "🔥", "couleur": "#E72629",
                   "accroche": "Les genres pour faire monter la pression : Action, Guerre, Sport et Westerns."},
}

# Traduction des genres IMDb pour l'affichage
GENRES_FR = {
    "Action": "Action", "Adventure": "Aventure", "Animation": "Animation",
    "Biography": "Biographie", "Comedy": "Comédie", "Crime": "Policier",
    "Documentary": "Documentaire", "Drama": "Drame", "Family": "Famille",
    "Fantasy": "Fantastique", "Film-Noir": "Film noir", "History": "Histoire",
    "Horror": "Horreur", "Music": "Musique", "Musical": "Comédie musicale",
    "Mystery": "Mystère", "News": "Actualités", "Romance": "Romance",
    "Sci-Fi": "Science-fiction", "Sport": "Sport", "Thriller": "Thriller",
    "War": "Guerre", "Western": "Western",
}

AFFICHE_VIDE = "https://placehold.co/500x750/1f1f1f/777777?text=Affiche%0Aindisponible"


def html(code):
    """Affiche du HTML. Les lignes sont aplaties : sinon Markdown prend le HTML indenté pour du code."""
    lignes_nettoyees = []
    for ligne in code.splitlines():
        lignes_nettoyees.append(ligne.strip())
    st.markdown(" ".join(lignes_nettoyees), unsafe_allow_html=True)

# =============================================================================
# 2. STYLE « SALLE DE CINÉMA »
# =============================================================================

html(
    """
    <style>
    /* Fond sombre et police */
    .stApp { background-color: #0f0f0f; color: #f2f2f2; }
    [data-testid="stSidebar"] { background-color: #161616; }
    h1, h2, h3, h4 { color: #ffffff !important; }

    /* Logo cliquable : retour à l'accueil */
    .st-key-bloc_logo { position: relative; width: fit-content !important; }
    .st-key-bouton_logo { position: absolute; inset: 0; z-index: 5; }
    .st-key-bouton_logo * { width: 100% !important; height: 100% !important; }
    .st-key-bouton_logo button { opacity: 0; cursor: pointer; }
    .st-key-bloc_logo [data-testid="stElementToolbar"],
    .st-key-bloc_logo [data-testid="StyledFullScreenButton"] { display: none !important; }

    /* Fil d'Ariane au-dessus de la fiche film */
    .ga-fil { margin: 0.8rem 0 1.8rem 0; font-size: 1.15rem; color: #a0a0a0; }
    .ga-fil .ga-salle { font-size: 1.05rem; padding: 0.35rem 0.9rem; margin-left: 0.4rem; }
    .ga-plus { color: #ffffff; font-weight: 800; margin: 0 0.2rem 0 0.6rem; }
    
    /* Boutons des émotions */
    .st-key-emotion_principale label p { font-size: 1.5rem !important; font-weight: 700; } 
    .st-key-emotion_principale button { padding: 0.9rem 1.3rem !important; }
    .st-key-emotion_principale button p { font-size: 1.1rem !important; }
    .st-key-recherche [data-testid="stWidgetLabel"] * { font-size: 1.7rem !important; font-weight: 700 !important; }

    /* Bandeau d'en-tête */
    .ga-logo { font-size: 2.4rem; font-weight: 900; letter-spacing: 0.08em; color: #E72629; margin: 0; }
    .ga-logo span { color: #ffffff; }
    .ga-tag { color: #9a9a9a; margin-top: -0.4rem; }

    /* Bannière de la salle */
    .ga-hero { border-radius: 14px; padding: 2rem 2.2rem; margin: 0.5rem 0 1.5rem 0;
               background-color: #161616;
               background-size: cover; background-position: center 25%; }
    .ga-salle { display: inline-block; padding: 0.25rem 0.8rem; border-radius: 6px;
                font-weight: 800; font-size: 0.9rem; color: #0f0f0f; }
    .ga-hero h2 { font-size: 2.6rem; margin: 0.6rem 0 0.3rem 0; }
    .ga-hero p { color: #d6d6d6; max-width: 640px; font-size: 1.05rem; }

    /* Titres de rangées */
    .ga-rangee { font-size: 2rem !important; font-weight: 700; margin: 3rem 0 1.5rem 0 !important; color: #ffffff; }

    /* Cartes d'affiche */
    .ga-carte img { width: 100%; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 8px;
                    transition: transform 0.25s ease, box-shadow 0.25s ease; }
    /* Affiche cliquable : un bouton invisible est posé par-dessus l'affiche */
    [class*="st-key-carte_"] { position: relative; }
    [class*="st-key-carte_"]:hover .ga-carte img { transform: scale(1.05); box-shadow: 0 8px 24px rgba(0,0,0,0.7); }
    [class*="st-key-affiche_"] { position: absolute; top: 0; left: 0; width: 100%; aspect-ratio: 2 / 3; z-index: 5; }
    [class*="st-key-affiche_"] .stButton, [class*="st-key-affiche_"] button { width: 100%; height: 100%; }
    [class*="st-key-affiche_"] button { opacity: 0; cursor: pointer; }
    .ga-titre { font-weight: 700; font-size: 1.2rem; margin-top: 0.5rem; color: #ffffff;
                line-height: 1.3; height: 3.15rem; overflow: hidden;
                display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
    .ga-meta { font-size: 0.95rem; color: #a0a0a0; }
    .ga-note { color: #F5C518; font-weight: 700; }

    /* Fiche film */
    .ga-fiche h2 { font-size: 2.4rem; margin-bottom: 0.2rem; }
    .ga-badge { display: inline-block; border: 1px solid #777; border-radius: 4px; padding: 0 0.45rem;
                margin-right: 0.4rem; font-size: 0.85rem; color: #d6d6d6; }
    .ga-label { color: #8a8a8a; }
    .ga-resume { font-size: 1.08rem; line-height: 1.6; color: #e6e6e6; }

    /* Grille rouge qui suit la souris (créée par le script plus bas) */
    #ga-grille { position: fixed; inset: 0; pointer-events: none; z-index: 999;
                 opacity: 0; transition: opacity 0.4s ease;          /* invisible au repos, fondu de sortie */
                 background-image:
                     linear-gradient(rgba(231, 38, 41, 0.30) 1px, transparent 1px),
                     linear-gradient(90deg, rgba(231, 38, 41, 0.30) 1px, transparent 1px);
                 background-size: 24px 24px;                         /* cases 2 fois plus petites */
                 -webkit-mask-image: radial-gradient(circle 220px at var(--x, -500px) var(--y, -500px), black, transparent);
                 mask-image: radial-gradient(circle 220px at var(--x, -500px) var(--y, -500px), black, transparent); }
    #ga-grille.active { opacity: 1; transition: opacity 0.1s ease; }  /* visible quand la souris bouge */

    /* Boutons */
    .stButton > button { background-color: #262626; color: #ffffff; border: 1px solid #3a3a3a; }
    .stButton > button:hover { border-color: #E72629; color: #E72629; }
    </style>
    """
)

# Script de la grille : il ajoute la grille à la page et suit les mouvements de la souris
components.html(
    """
    <script>
    const page = window.parent.document;
    if (!page.getElementById("ga-grille")) {
        const grille = page.createElement("div");
        grille.id = "ga-grille";
        page.body.appendChild(grille);
        let minuteur = null;
        page.addEventListener("mousemove", function (evenement) {
            grille.style.setProperty("--x", evenement.clientX + "px");
            grille.style.setProperty("--y", evenement.clientY + "px");
            grille.classList.add("active");                  // la souris bouge : on montre la grille
            clearTimeout(minuteur);                          // on annule l'extinction prévue
            minuteur = setTimeout(function () {              // et on la reprogramme dans 150 ms
                grille.classList.remove("active");
            }, 150);
        });
    }
    </script>
    """,
    height=0,
)

# =============================================================================
# 3. DONNÉES
# =============================================================================


@st.cache_data(ttl=3600)
def charger_donnees(chemin, date_modification):
    """date_modification ne sert qu'au cache : si le fichier change, Streamlit le relit."""
    df = pd.read_csv(chemin)
    C = df["note_moyenne"].mean()
    m = df["nombre_votes"].median()
    df["score"] = (df["nombre_votes"] / (df["nombre_votes"] + m)) * df["note_moyenne"] + (m / (df["nombre_votes"] + m)) * C
    df["affiche_url"] = df["affiche_url"].fillna(AFFICHE_VIDE)
    df["overview"] = df["overview"].fillna("Résumé indisponible.")
    # Le symbole $ déclenche l'affichage de formules mathématiques dans Streamlit : on l'échappe
    df["overview"] = df["overview"].str.replace("$", "\\$", regex=False)
    for col in ["acteurs", "realisateurs", "production_countries", "genres"]:
        df[col] = df[col].fillna("")
    return df


@st.cache_data
def libelles_recherche(df):
    """« Titre (année) » pour chaque film, calculé une seule fois (le catalogue compte des milliers de films)."""
    libelles = {}
    for tconst, titre, annee in zip(df["tconst"], df["titre_affiche"], df["annee_sortie"]):
        libelles[tconst] = f"{titre} ({annee})"
    return libelles


@st.cache_data
def listes_options(df):
    return {
        "genres": valeurs_uniques(df["genres"], ","),
        "realisateurs": valeurs_uniques(df["realisateurs"], ","),
        "acteurs": valeurs_uniques(df["acteurs"], ","),
        "pays": valeurs_uniques(df["production_countries"], ","),
    }

@st.cache_resource
def preparer_modele(df):
    genres_encodes = df["genres"].str.get_dummies(sep=",")                                  # Encodage des genres (catégoriels)
    langues_encodees = pd.get_dummies(df["original_language"], prefix="langue", dtype=int)  # Création d'une colonne encodée pour les langues originales
    scaler = StandardScaler().set_output(transform="pandas")                                # Standardisation des données 
    numeriques_scalees = scaler.fit_transform(df[["annee_sortie", "duree_min"]])            # Standardisation des années et des durée (numériques)
    X = pd.concat([numeriques_scalees, genres_encodes, langues_encodees], axis=1)           # Encodage des données numériques, des genres et des langues
    neighbors = NearestNeighbors(n_neighbors=51, metric="euclidean")                        # Instance du modèle
    neighbors.fit(X)                                                                        # Entraînement du modèle
    return X, neighbors                                                                     # Retour : X et le modèle


def valeurs_uniques(serie, separateur):
    """Liste triée des valeurs d'une colonne multi-valeurs (ex. 'Drama,Crime')."""
    valeurs = serie.str.split(separateur).explode().str.strip()
    valeurs_gardees = []
    for valeur in valeurs.dropna().unique():
        if valeur:
            valeurs_gardees.append(valeur)
    return sorted(valeurs_gardees)


def contient_un_de(serie, choix, separateur):
    """Vrai si la case contient au moins une des valeurs choisies (comparaison exacte)."""
    choix = set(choix)
    resultats = []
    for case in serie:
        trouve = False
        for valeur in str(case).split(separateur):
            if valeur.strip() in choix:
                trouve = True
                break
        resultats.append(trouve)
    return pd.Series(resultats, index=serie.index)


def duree_lisible(minutes):
    return f"{int(minutes) // 60} h {int(minutes) % 60:02d}"


def genres_fr(genres):
    genres_traduits = []
    for genre in genres.split(","):
        if genre:
            genres_traduits.append(traduire_genre(genre))
    return ", ".join(genres_traduits)


def traduire_genre(genre):
    return GENRES_FR.get(genre, genre)


df = charger_donnees(FICHIER, FICHIER.stat().st_mtime)
if FICHIER_DATE.exists():
    date_catalogue = FICHIER_DATE.read_text(encoding="utf-8").strip()
else:
    date_catalogue = "date inconnue"

if "film_choisi" not in st.session_state:
    st.session_state["film_choisi"] = None
if "tirage" not in st.session_state:
    st.session_state["tirage"] = 0          # 0 = les plus proches ; 1, 2, 3… = tirages au hasard

options = listes_options(df)

X, neighbors = preparer_modele(df)

def recommander(tconst, films_autorises, tirage=0):
    """
    Les films les plus proches du film choisi, parmi les films autorisés par les filtres
    (émotions + barre latérale + affiche obligatoire : c'est le tableau `selection`).
    tirage = 0 : les 6 plus proches (toujours les mêmes).
    tirage > 0 : 6 films tirés au hasard parmi les 20 plus proches.
                 Le numéro du tirage sert de graine (random_state) : le résultat ne change
                 qu'au clic sur « Autres suggestions », pas à chaque clic ailleurs dans l'app.
    """
    position = df[df["tconst"] == tconst].index[0]                      # Position du film choisi
    # 300 voisins : assez pour qu'il en reste après des filtres stricts (un réalisateur, un pays…)
    nombre_voisins = min(301, len(X))                                   # jamais plus que le catalogue
    distances, indices = neighbors.kneighbors(X.iloc[[position]], n_neighbors=nombre_voisins)
    positions_voisins = indices[0][1:]                                  # On retire le film lui-même
    voisins = df.iloc[positions_voisins]                                # Les voisins, du plus proche au plus loin
    voisins = voisins[voisins["tconst"].isin(films_autorises["tconst"])]  # On ne garde que ceux qui passent les filtres
    if tirage == 0:
        return voisins.head(6)                                          # Les 6 plus proches
    candidats = voisins.head(20)                                        # Les 20 plus proches
    nombre = min(6, len(candidats))                                     # Au cas où il en reste moins de 6
    return candidats.sample(n=nombre, random_state=tirage)              # Tirage reproductible

# =============================================================================
# 4. EN-TÊTE ET CHOIX DE L'ÉMOTION (OBLIGATOIRE)
# =============================================================================

# Logo cliquable : un bouton invisible posé dessus ramène à l'accueil
with st.container(key="bloc_logo"):
    st.image(LOGO, width=300)
    if st.button("Accueil", key="bouton_logo"):
        st.session_state["film_choisi"] = None      # on quitte la fiche film
        st.session_state["recherche"] = None        # on vide la barre de recherche
        st.session_state["tirage"] = 0
        st.rerun()
html('<p class="ga-tag">Le ciné à la carte · Paris 3e · 6 salles, 6 émotions</p>')


def libelle(cle):
    s = SALLES[cle]
    return f"{s['icone']} {s['nom']}"


emotion = st.segmented_control(
    "Quelle émotion vous tente ?",
    options=list(SALLES.keys()),
    format_func=libelle,
    selection_mode="single",
    default="rire",
    key="emotion_principale",
)

if emotion is None:
    st.info("Choisissez une émotion : elle vous indique votre salle.")
    st.stop()

salle = SALLES[emotion]

# =============================================================================
# 5. FILTRES (BARRE LATÉRALE)
# =============================================================================

with st.sidebar:
    st.markdown("## 🎟️ Affiner ma séance")

    autres = []
    for cle_salle in SALLES:
        if cle_salle != emotion:
            autres.append(cle_salle)
    emotion_2 = st.pills(
        "Une 2e émotion ? (optionnel)",
        options=autres,
        format_func=libelle,
        selection_mode="single",
        key="emotion_secondaire",
    )

    annee_min, annee_max = st.slider(
        "📅 Années de sortie",
        int(df["annee_sortie"].min()), int(df["annee_sortie"].max()),
        (int(df["annee_sortie"].min()), int(df["annee_sortie"].max())),
    )

    note_min = st.slider("⭐ Note minimale", NOTE_MINIMALE, 10.0, NOTE_MINIMALE, 0.1)

    genres_choisis = st.multiselect(
        "🎭 Genres", options["genres"],
        format_func=traduire_genre, placeholder="Tous les genres",
    )
    realisateurs_choisis = st.multiselect(
        "🎬 Réalisateurs / réalisatrices", options["realisateurs"],
        placeholder="Tapez un nom…",
    )
    acteurs_choisis = st.multiselect(
        "🌟 Acteurs / actrices", options["acteurs"],
        placeholder="Tapez un nom…",
    )
    pays_choisis = st.multiselect(
        "🌍 Pays de production", options["pays"],
        placeholder="Tous les pays",
    )
    seulement_fr = st.toggle("🇫🇷 Productions et coproductions françaises")

# =============================================================================
# 6. APPLICATION DES FILTRES
# =============================================================================

selection = df[df[f"emo_{emotion}"]]
if emotion_2:
    selection = selection[selection[f"emo_{emotion_2}"]]

selection = selection[selection["annee_sortie"].between(annee_min, annee_max)]
selection = selection[selection["note_moyenne"] >= note_min]
selection = selection[selection["poster_path"].notna()]          # Pas de film sans affiche, ils restent trouvables par la recherche mais ne sont plus dans les rangées

if genres_choisis:
    selection = selection[contient_un_de(selection["genres"], genres_choisis, ",")]
if realisateurs_choisis:
    selection = selection[contient_un_de(selection["realisateurs"], realisateurs_choisis, ",")]
if acteurs_choisis:
    selection = selection[contient_un_de(selection["acteurs"], acteurs_choisis, ",")]
if pays_choisis:
    selection = selection[contient_un_de(selection["production_countries"], pays_choisis, ",")]
if seulement_fr:
    selection = selection[selection["film_francais"]]

# =============================================================================
# 7. COMPOSANTS D'AFFICHAGE
# =============================================================================


def rangee(titre, films, nb=6, cle=""):
    """Une rangée d'affiches façon plateforme, avec un bouton « Fiche » par film."""
    if films.empty:
        return
    html(f'<p class="ga-rangee">{titre}</p>')
    colonnes = st.columns(nb)
    for col, (_, film) in zip(colonnes, films.head(nb).iterrows()):
        with col:
            # Le conteneur nommé « carte_… » permet au CSS de poser le bouton invisible sur l'affiche
            with st.container(key=f"carte_{cle}_{film['tconst']}"):
                html(
                    f"""
                    <div class="ga-carte">
                        <img src="{film['affiche_url']}" alt="Affiche de {film['titre_affiche']}">
                        <div class="ga-titre">{film['titre_affiche']}</div>
                        <div class="ga-meta">{film['annee_sortie']} ·
                            <span class="ga-note">★ {film['note_moyenne']:.1f}</span></div>
                    </div>
                    """
                )
                # Bouton invisible, de la taille de l'affiche : cliquer sur l'image ouvre la fiche
                clic_affiche = st.button("Ouvrir la fiche", key=f"affiche_{cle}_{film['tconst']}")
                # Bouton visible, sous l'affiche
                clic_bouton = st.button("Voir la fiche", key=f"{cle}_{film['tconst']}", width="stretch")
                if clic_affiche or clic_bouton:
                    st.session_state["film_choisi"] = film["tconst"]
                    st.session_state["tirage"] = 0      # nouveau film : on repart des plus proches
                    st.rerun()


def fiche(tconst):
    film = df[df["tconst"] == tconst].iloc[0]
    if st.button("← Retour à la salle"):
        st.session_state["film_choisi"] = None
        st.session_state["recherche"] = None    # vide la barre de recherche
        st.session_state["tirage"] = 0
        st.rerun()

    # Fil d'Ariane : la ou les émotions choisies avant d'ouvrir la fiche
    etiquettes = (f'<span class="ga-salle" style="background-color:{salle["couleur"]}">'
                  f'SALLE {salle["salle"]} · {salle["icone"]} {salle["nom"].upper()}</span>')
    if emotion_2:
        salle_2 = SALLES[emotion_2]
        etiquettes += (f'<span class="ga-plus">+</span>'
                       f'<span class="ga-salle" style="background-color:{salle_2["couleur"]}">'
                       f'{salle_2["icone"]} {salle_2["nom"].upper()}</span>')
    html(f'<div class="ga-fil">Vous venez de : {etiquettes}</div>')

    gauche, droite = st.columns([1, 2.2], gap="large")
    with gauche:
        html(f'<div class="ga-carte"><img src="{film["affiche_url"]}"></div>')
    with droite:
        badge_fr = '<span class="ga-badge">🇫🇷 (Co)production française</span>' if film["film_francais"] else ""
        votes = f"{int(film['nombre_votes']):,}".replace(",", "\u202f")   # espace fine : 1 234 567
        html(
            f"""
            <div class="ga-fiche">
                <h2>{film['titre_affiche']}</h2>
                <p class="ga-meta">{film['titre_international']}</p>
                <p>
                    <span class="ga-badge">{film['annee_sortie']}</span>
                    <span class="ga-badge">{duree_lisible(film['duree_min'])}</span>
                    <span class="ga-badge ga-note">★ {film['note_moyenne']:.1f} / 10</span>
                    <span class="ga-badge">{votes} votes</span>
                    {badge_fr}
                </p>
                <p class="ga-resume">{film['overview']}</p>
                <p><span class="ga-label">Réalisation : </span>{film['realisateurs'] or 'non renseigné'}</p>
                <p><span class="ga-label">Distribution : </span>{film['acteurs'] or 'non renseignée'}</p>
                <p><span class="ga-label">Genres : </span>{genres_fr(film['genres'])}</p>
                <p><span class="ga-label">Pays : </span>{film['production_countries'] or 'non renseigné'}</p>
            </div>
            """
        )

    tirage = st.session_state["tirage"]
    recos = recommander(film["tconst"], selection, tirage)
    if recos.empty:
        st.info("Aucun film proche de ce titre ne correspond à vos filtres. Élargissez-les dans la barre latérale.")
        return

    if tirage == 0:
        titre_rangee = "Si vous avez aimé ce film, vous aimerez…"
    else:
        titre_rangee = "D'autres films dans le même esprit…"
    rangee(titre_rangee, recos, cle="similaires")

    # Boutons de variété : le hasard n'intervient qu'au clic
    bouton_gauche, bouton_droite, espace = st.columns([1, 1, 3])
    with bouton_gauche:
        if st.button("🎲 Autres suggestions", width="stretch"):
            st.session_state["tirage"] = tirage + 1
            st.rerun()
    with bouton_droite:
        if tirage > 0:
            if st.button("↩ Les plus proches", width="stretch"):
                st.session_state["tirage"] = 0
                st.rerun()

    # Encadré repliable : la méthode expliquée au spectateur (US08)
    langue = film["original_language"] if pd.notna(film["original_language"]) else "non renseignée"
    with st.expander("🔍 Pourquoi ces recommandations ?"):
        lignes = [
            f"**Ce que le modèle a regardé pour « {film['titre_affiche']} »** : "
            f"{genres_fr(film['genres'])} · langue originale : {langue} · "
            f"{film['annee_sortie']} · {duree_lisible(film['duree_min'])}.",
            "",
            "**1. Les caractéristiques comparées**",
            "- les **genres** (23 genres IMDb) : la nature du film ;",
            "- la **langue originale** : la sensibilité culturelle ;",
            "- l'**année de sortie** : l'époque ;",
            "- la **durée** : le format.",
            "",
            "Volontairement écartées : la note et le nombre de votes (ils mesurent la qualité, "
            "pas la ressemblance), les émotions (déjà déduites des genres), les pays (redondants "
            "avec la langue), les réalisateurs et les acteurs (trop nombreux : un nom par colonne "
            "noierait le calcul).",
            "",
            "**2. La méthode**",
            "- chaque film est traduit en nombres : les genres et la langue en colonnes de 0 et de 1, "
            "l'année et la durée remises à la même échelle (StandardScaler) ;",
            "- un modèle de plus proches voisins (NearestNeighbors, apprentissage non supervisé) "
            "mesure la distance entre ce film et tous les autres du catalogue (distance euclidienne) ;",
            "- on garde les plus proches qui passent vos filtres (salle, années, note…) et qui ont "
            "une affiche, puis on affiche les 6 premiers. « Autres suggestions » tire 6 films au "
            "hasard parmi les 20 plus proches.",
            "",
            "**3. Les limites**",
            "- le modèle ne sait pas **de quoi parle** un film : deux drames de la même époque se "
            "ressemblent pour lui, même si l'un se passe en prison et l'autre sur la route ;",
            "- le genre n'est qu'une approximation de l'émotion : un film d'animation n'est pas toujours drôle ;",
            "- quelques films très récents n'ont pas encore de fiche TMDB : sans langue, ils sont moins bien comparés.",
            "",
            "*Piste d'amélioration : comparer aussi les résumés des films (TF-IDF et distance cosinus).*",
        ]
        st.markdown("\n".join(lignes))

# =============================================================================
# 8. PAGE
# =============================================================================

if st.session_state["film_choisi"]:
    fiche(st.session_state["film_choisi"])
    st.stop()

# Bannière de la salle, illustrée par l'affiche du film le mieux noté de la sélection
vedette = selection.sort_values(["score", "nombre_votes"], ascending=False).head(1)
degrade = "linear-gradient(90deg, rgba(0,0,0,0.92) 35%, rgba(0,0,0,0.35))"
if vedette.empty:
    fond = degrade
else:
    fond = f"{degrade}, url('{vedette['affiche_url'].iloc[0]}')"
sous_titre = f" · avec {libelle(emotion_2)}" if emotion_2 else ""

html(
    f"""
    <div class="ga-hero" style="background-image: {fond};">
        <span class="ga-salle" style="background-color:{salle['couleur']}">SALLE {salle['salle']}</span>
        <h2>{salle['icone']} {salle['nom']}{sous_titre}</h2>
        <p>{salle['accroche']}</p>
        <p><b>{len(selection)}</b> films à l'affiche pour vous.</p>
    </div>
    """
)

if selection.empty:
    st.warning("Aucun film ne correspond à ces critères. Essayez d'élargir vos filtres.")
    st.stop()

# Recherche directe d'un film
libelles = libelles_recherche(df)
choix = st.selectbox(
    "🔎 Vous avez un film en tête ?",
    options=df.sort_values(["annee_sortie", "score"], ascending=False)["tconst"],   # Les plus récents d'abord
    format_func=libelles.get,
    index=None,
    placeholder="Tapez un titre…",
    key="recherche",
)
if choix:
    st.session_state["film_choisi"] = choix
    st.session_state["tirage"] = 0
    st.rerun()

# Rangées thématiques
rangee("⭐ Les mieux notés de la salle",
       selection.sort_values(["score", "nombre_votes"], ascending=False), cle="top")
rangee("🔥 Les plus populaires",
       selection.sort_values("nombre_votes", ascending=False), cle="pop")
rangee("🆕 Sortis depuis 2015",
       selection[selection["annee_sortie"] >= 2015].sort_values("score", ascending=False), cle="recents")
rangee("🎞️ Les grands classiques (avant 1970)",
       selection[selection["annee_sortie"] < 1970].sort_values("score", ascending=False), cle="classiques")
rangee("🇫🇷 Productions et coproductions françaises",
       selection[selection["film_francais"]].sort_values("score", ascending=False), cle="fr")
rangee("💎 Pépites méconnues (moins de 5 000 votes)",
       selection[selection["nombre_votes"] < 5000].sort_values("note_moyenne", ascending=False), cle="pepites")


st.caption(f"Sources : IMDb et TMDB · {len(df)} films · catalogue mis à jour le {date_catalogue} · Grand Angle, Groupe 3")