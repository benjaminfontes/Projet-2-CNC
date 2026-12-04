"""
Grand Angle 2.0 — Construction automatique du catalogue
====================================================

Reconstruit catalogue/films.csv à partir des bases EN LIGNE :
- IMDb (datasets.imdbws.com, mis à jour chaque jour) : films, notes, titres français, distribution ;
- API TMDB : langue, pays, sociétés de production, résumé (en français si disponible), affiche.

Lancement, depuis la racine du projet :
    python pipeline/construire_catalogue.py

Ce script est lancé chaque nuit par GitHub Actions (.github/workflows/mise_a_jour_catalogue.yml).
Il a besoin d'une clé d'API TMDB : variable d'environnement TMDB_API_KEY
(en local : fichier .env à la racine ; sur GitHub : secret du dépôt).

Sécurité : le catalogue officiel n'est remplacé que si tous les contrôles qualité passent.
"""

import os
import sys
import time
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import requests

# =============================================================================
# 1. PARAMÈTRES
# =============================================================================

SEUIL_VOTES = 2000          # notoriété : une note donnée par assez de monde pour être fiable
SEUIL_NOTE = 7.0            # exigence de qualité
NOMBRE_MINIMUM_FILMS = 2000 # garde-fou : en dessous, on considère que le téléchargement a échoué

RACINE = Path(__file__).resolve().parent.parent
FICHIER_CATALOGUE = RACINE / "catalogue" / "films.csv"
FICHIER_CACHE_TMDB = RACINE / "catalogue" / "tmdb_cache.csv"
FICHIER_DATE = RACINE / "catalogue" / "derniere_mise_a_jour.txt"

LIEN_BASICS = "https://datasets.imdbws.com/title.basics.tsv.gz"
LIEN_RATINGS = "https://datasets.imdbws.com/title.ratings.tsv.gz"
LIEN_AKAS = "https://datasets.imdbws.com/title.akas.tsv.gz"
LIEN_PRINCIPALS = "https://datasets.imdbws.com/title.principals.tsv.gz"
LIEN_NOMS = "https://datasets.imdbws.com/name.basics.tsv.gz"

URL_API_TMDB = "https://api.themoviedb.org/3"
URL_AFFICHE = "https://image.tmdb.org/t/p/w500"
JOURS_AVANT_NOUVEL_ESSAI = 7   # un film sans affiche est réinterrogé au plus une fois par semaine

TAILLE_MORCEAU = 2_000_000

# Une seule connexion réutilisée pour tous les appels TMDB : beaucoup plus rapide
SESSION_TMDB = requests.Session()

# Ordre des colonnes : identique au catalogue d'origine (le dashboard Power BI en dépend)
ORDRE_COLONNES = [
    "tconst", "titre_international", "titre_affiche", "annee_sortie", "duree_min", "genres",
    "note_moyenne", "nombre_votes", "original_language", "production_countries",
    "production_companies", "overview", "poster_path", "affiche_url", "film_francais",
    "acteurs", "realisateurs", "emo_rire", "emo_frissonner", "emo_emouvoir",
    "emo_evader", "emo_reflechir", "emo_vibrer",
]

COLONNES_CACHE = ["tconst", "tmdb_id", "original_language", "production_countries",
                  "production_companies", "overview", "poster_path", "titre_fr_tmdb", "date_maj"]

# Une salle = une émotion = une liste de genres IMDb (choix métier de l'équipe)
EMOTIONS = {
    "rire":       ["Comedy", "Animation", "Family"],
    "frissonner": ["Horror", "Thriller", "Mystery", "Crime", "Film-Noir"],
    "emouvoir":   ["Romance", "Music", "Musical"],
    "evader":     ["Adventure", "Fantasy", "Sci-Fi", "Animation", "Family"],
    "reflechir":  ["Documentary", "Biography", "History", "News"],
    "vibrer":     ["Action", "War", "Sport", "Western"],
}


def afficher(message):
    """Affiche un message horodaté (utile pour lire les journaux de GitHub Actions)."""
    heure = datetime.now().strftime("%H:%M:%S")
    print(f"[{heure}] {message}", flush=True)


# =============================================================================
# 2. IMDb : FILMS ET NOTES
# =============================================================================

def lire_films_notes(lien_basics=LIEN_BASICS, lien_ratings=LIEN_RATINGS,
                     seuil_votes=SEUIL_VOTES, seuil_note=SEUIL_NOTE):
    """Films IMDb filtrés selon les règles du cinéma. Renvoie (films, entonnoir)."""
    ratings = pd.read_csv(lien_ratings, sep="\t", na_values="\\N")
    entonnoir = []

    # title.basics est énorme : lecture par morceaux, on ne garde que les longs métrages tout public
    colonnes_basics = ["tconst", "titleType", "primaryTitle", "isAdult", "startYear", "runtimeMinutes", "genres"]
    morceaux_gardes = []
    nombre_titres = 0
    for morceau in pd.read_csv(lien_basics, sep="\t", na_values="\\N", usecols=colonnes_basics,
                               dtype=str, chunksize=TAILLE_MORCEAU):
        nombre_titres = nombre_titres + len(morceau)
        est_un_film = morceau["titleType"] == "movie"
        morceaux_gardes.append(morceau[est_un_film])
    films = pd.concat(morceaux_gardes)
    entonnoir.append(("Titres IMDb", nombre_titres))
    entonnoir.append(("Longs métrages (titleType = movie)", len(films)))

    films["isAdult"] = pd.to_numeric(films["isAdult"], errors="coerce")
    films["startYear"] = pd.to_numeric(films["startYear"], errors="coerce")
    films["runtimeMinutes"] = pd.to_numeric(films["runtimeMinutes"], errors="coerce")

    films = pd.merge(films, ratings, on="tconst", how="inner")
    entonnoir.append(("Longs métrages notés", len(films)))

    films = films[films["numVotes"] >= seuil_votes]
    entonnoir.append((f"Au moins {seuil_votes} votes", len(films)))

    films = films[films["averageRating"] >= seuil_note]
    entonnoir.append((f"Note d'au moins {seuil_note}", len(films)))

    films = films[films["isAdult"] == 0]
    entonnoir.append(("Tout public (isAdult = 0)", len(films)))

    # Sans année ni durée, un film ne peut pas être comparé par le modèle de recommandation
    films = films.dropna(subset=["startYear", "runtimeMinutes", "genres"])
    entonnoir.append(("Année, durée et genres renseignés", len(films)))

    films = films.drop(columns=["titleType", "isAdult"])
    films = films.rename(columns={
        "primaryTitle": "titre_international",
        "startYear": "annee_sortie",
        "runtimeMinutes": "duree_min",
        "averageRating": "note_moyenne",
        "numVotes": "nombre_votes",
    })
    films["annee_sortie"] = films["annee_sortie"].astype("Int64")
    films["duree_min"] = films["duree_min"].astype("Int64")
    films = films.reset_index(drop=True)
    return films, entonnoir


# =============================================================================
# 3. IMDb : TITRES FRANÇAIS
# =============================================================================

def ajouter_titres_francais(films, lien_akas=LIEN_AKAS):
    """Titre France (region == FR, et non language == fr qui renvoie des titres québécois)."""
    mes_films = set(films["tconst"])
    morceaux_gardes = []
    for morceau in pd.read_csv(lien_akas, sep="\t", na_values="\\N", usecols=["titleId", "title", "region"],
                               dtype=str, chunksize=TAILLE_MORCEAU):
        est_fr = morceau["region"] == "FR"
        est_a_moi = morceau["titleId"].isin(mes_films)
        morceaux_gardes.append(morceau[est_fr & est_a_moi])
    titres_fr = pd.concat(morceaux_gardes).drop_duplicates(subset="titleId")
    titres_fr = titres_fr.rename(columns={"titleId": "tconst", "title": "titre_affiche"})
    films = pd.merge(films, titres_fr[["tconst", "titre_affiche"]], on="tconst", how="left")
    return films


# =============================================================================
# 4. API TMDB (avec cache : on n'interroge que les nouveaux films)
# =============================================================================

def appeler_tmdb(chemin, parametres, cle_api):
    """Un appel à l'API TMDB, avec une nouvelle tentative si l'API demande de ralentir (erreur 429)."""
    parametres = dict(parametres)
    parametres["api_key"] = cle_api
    for tentative in range(4):
        try:
            reponse = SESSION_TMDB.get(URL_API_TMDB + chemin, params=parametres, timeout=15)
        except requests.RequestException:
            time.sleep(2 + tentative)          # coupure réseau passagère : on réessaie
            continue
        if reponse.status_code == 200:
            return reponse.json()
        if reponse.status_code == 429:
            attente = int(reponse.headers.get("Retry-After", 2))
            time.sleep(attente + tentative)
            continue
        if reponse.status_code == 401:
            raise RuntimeError("Clé d'API TMDB refusée (erreur 401) : vérifiez TMDB_API_KEY.")
        return None
    return None


def interroger_tmdb(tconst, cle_api):
    """Toutes les informations TMDB d'un film, à partir de son identifiant IMDb."""
    resultat = {"tconst": tconst, "tmdb_id": None, "original_language": None, "production_countries": None,
                "production_companies": None, "overview": None, "poster_path": None, "titre_fr_tmdb": None,
                "date_maj": date.today().isoformat()}

    # Étape 1 : identifiant IMDb -> identifiant TMDB
    trouve = appeler_tmdb(f"/find/{tconst}", {"external_source": "imdb_id"}, cle_api)
    if trouve is None or len(trouve.get("movie_results", [])) == 0:
        return resultat
    tmdb_id = trouve["movie_results"][0]["id"]
    resultat["tmdb_id"] = tmdb_id

    # Étape 2 : la fiche complète, en anglais (noms de pays en anglais, comme le catalogue d'origine),
    # avec les traductions (résumé et titre français) et les affiches françaises
    fiche = appeler_tmdb(f"/movie/{tmdb_id}",
                         {"language": "en-US", "append_to_response": "translations,images",
                          "include_image_language": "fr"}, cle_api)
    if fiche is None:
        return resultat

    resultat["original_language"] = fiche.get("original_language") or None

    noms_pays = []
    for pays in fiche.get("production_countries", []):
        noms_pays.append(pays["name"])
    resultat["production_countries"] = ", ".join(noms_pays) or None

    noms_societes = []
    for societe in fiche.get("production_companies", []):
        noms_societes.append(societe["name"])
    resultat["production_companies"] = ", ".join(noms_societes) or None

    # Résumé et titre en français s'ils existent, sinon résumé anglais
    resume_francais = None
    for traduction in fiche.get("translations", {}).get("translations", []):
        if traduction.get("iso_639_1") == "fr" and traduction.get("iso_3166_1") == "FR":
            resume_francais = traduction["data"].get("overview") or None
            resultat["titre_fr_tmdb"] = traduction["data"].get("title") or None
    resultat["overview"] = resume_francais or fiche.get("overview") or None

    # Affiche française si elle existe, sinon l'affiche principale
    affiches_francaises = fiche.get("images", {}).get("posters", [])
    if len(affiches_francaises) > 0:
        resultat["poster_path"] = affiches_francaises[0]["file_path"]
    else:
        resultat["poster_path"] = fiche.get("poster_path") or None
    return resultat


def mettre_a_jour_cache_tmdb(films, cle_api, fichier_cache=FICHIER_CACHE_TMDB):
    """Interroge TMDB pour les films absents du cache (et réessaie les films encore sans affiche)."""
    if fichier_cache.exists():
        cache = pd.read_csv(fichier_cache, dtype=str)
    else:
        cache = pd.DataFrame(columns=COLONNES_CACHE)

    deja_connus = set(cache["tconst"])
    aujourd_hui = pd.Timestamp(date.today())
    a_interroger = []
    for tconst in films["tconst"]:
        if tconst not in deja_connus:
            a_interroger.append(tconst)
    # Films déjà connus mais sans affiche : nouvel essai après quelques jours (TMDB se complète)
    films_du_catalogue = set(films["tconst"])
    sans_affiche = cache[cache["poster_path"].isna()]
    for position, ligne in sans_affiche.iterrows():
        anciennete = (aujourd_hui - pd.Timestamp(ligne["date_maj"])).days
        if anciennete >= JOURS_AVANT_NOUVEL_ESSAI and ligne["tconst"] in films_du_catalogue:
            a_interroger.append(ligne["tconst"])

    afficher(f"TMDB : {len(a_interroger)} films à interroger ({len(cache)} déjà en cache).")
    nouvelles_lignes = []
    for numero, tconst in enumerate(a_interroger, start=1):
        nouvelles_lignes.append(interroger_tmdb(tconst, cle_api))
        time.sleep(0.02)            # politesse envers l'API
        if numero % 500 == 0:
            afficher(f"TMDB : {numero} / {len(a_interroger)}")
            # Sauvegarde intermédiaire : si la tâche est interrompue, le travail déjà fait n'est pas perdu
            cache = fusionner_cache(cache, nouvelles_lignes, fichier_cache)
            nouvelles_lignes = []

    cache = fusionner_cache(cache, nouvelles_lignes, fichier_cache)
    return cache


def fusionner_cache(cache, nouvelles_lignes, fichier_cache):
    """Ajoute les nouvelles réponses TMDB au cache (en remplaçant les anciennes) et l'enregistre."""
    if len(nouvelles_lignes) > 0:
        nouvelles = pd.DataFrame(nouvelles_lignes, columns=COLONNES_CACHE).astype(str).replace("None", pd.NA)
        cache = cache[~cache["tconst"].isin(nouvelles["tconst"])]       # on remplace les anciennes versions
        cache = pd.concat([cache, nouvelles], ignore_index=True)
    cache = cache.sort_values("tconst").reset_index(drop=True)
    fichier_cache.parent.mkdir(parents=True, exist_ok=True)
    cache.to_csv(fichier_cache, index=False)
    return cache


def ajouter_donnees_tmdb(films, cache):
    """Jointure du catalogue avec les données TMDB (left : aucun film perdu)."""
    colonnes_utiles = ["tconst", "original_language", "production_countries", "production_companies",
                       "overview", "poster_path", "titre_fr_tmdb"]
    films = pd.merge(films, cache[colonnes_utiles], on="tconst", how="left")
    films["affiche_url"] = URL_AFFICHE + films["poster_path"]

    # Titre : France (IMDb) en priorité, puis titre français TMDB, puis titre international
    films["titre_affiche"] = films["titre_affiche"].fillna(films["titre_fr_tmdb"])
    films["titre_affiche"] = films["titre_affiche"].fillna(films["titre_international"])
    films = films.drop(columns="titre_fr_tmdb")

    # Coproductions comprises (limite assumée)
    films["film_francais"] = films["production_countries"].str.contains("France", na=False)
    return films


# =============================================================================
# 5. IMDb : DISTRIBUTION
# =============================================================================

def ajouter_distribution(films, lien_principals=LIEN_PRINCIPALS, lien_noms=LIEN_NOMS):
    """Les 3 premiers acteurs ou actrices au générique, et le ou les réalisateurs."""
    mes_films = set(films["tconst"])
    morceaux_gardes = []
    for morceau in pd.read_csv(lien_principals, sep="\t", na_values="\\N",
                               usecols=["tconst", "ordering", "nconst", "category"],
                               dtype={"tconst": str, "nconst": str, "category": str},
                               chunksize=TAILLE_MORCEAU):
        est_a_moi = morceau["tconst"].isin(mes_films)
        bon_role = morceau["category"].isin(["actor", "actress", "director"])
        morceaux_gardes.append(morceau[est_a_moi & bon_role])
    principals = pd.concat(morceaux_gardes)

    mes_personnes = set(principals["nconst"])
    morceaux_gardes = []
    for morceau in pd.read_csv(lien_noms, sep="\t", na_values="\\N", usecols=["nconst", "primaryName"],
                               dtype=str, chunksize=TAILLE_MORCEAU):
        morceaux_gardes.append(morceau[morceau["nconst"].isin(mes_personnes)])
    noms = pd.concat(morceaux_gardes)

    principals = pd.merge(principals, noms, on="nconst", how="left")
    principals = principals.dropna(subset="primaryName")
    # Film + personne + rôle : sinon un réalisateur qui joue aussi perd l'un de ses deux rôles
    principals = principals.drop_duplicates(subset=["tconst", "nconst", "category"])
    principals = principals.sort_values(["tconst", "ordering"])

    acteurs = principals[principals["category"].isin(["actor", "actress"])]
    acteurs = acteurs.groupby("tconst").head(3)
    acteurs = acteurs.groupby("tconst")["primaryName"].agg(", ".join).reset_index()
    acteurs = acteurs.rename(columns={"primaryName": "acteurs"})

    realisateurs = principals[principals["category"] == "director"]
    realisateurs = realisateurs.groupby("tconst")["primaryName"].agg(", ".join).reset_index()
    realisateurs = realisateurs.rename(columns={"primaryName": "realisateurs"})

    films = pd.merge(films, acteurs, on="tconst", how="left")
    films = pd.merge(films, realisateurs, on="tconst", how="left")
    return films


# =============================================================================
# 6. ÉMOTIONS
# =============================================================================

def ajouter_emotions(films):
    """Une colonne emo_… par salle. Drama ne compte pour « s'émouvoir » que s'il est le seul genre."""
    for emotion, genres_emotion in EMOTIONS.items():
        motif_recherche = "|".join(genres_emotion)
        films[f"emo_{emotion}"] = films["genres"].str.contains(motif_recherche, na=False)
    drame_seul = films["genres"] == "Drama"
    films["emo_emouvoir"] = films["emo_emouvoir"] | drame_seul
    return films


# =============================================================================
# 7. CONTRÔLES QUALITÉ ET SAUVEGARDE
# =============================================================================

def controler(films):
    """Renvoie la liste des problèmes bloquants (liste vide = catalogue valide)."""
    problemes = []
    if len(films) < NOMBRE_MINIMUM_FILMS:
        problemes.append(f"Seulement {len(films)} films (minimum attendu : {NOMBRE_MINIMUM_FILMS}).")
    if films["tconst"].duplicated().sum() > 0:
        problemes.append("Doublons sur tconst.")
    for colonne in ["tconst", "titre_affiche", "annee_sortie", "duree_min", "genres", "note_moyenne", "nombre_votes"]:
        if films[colonne].isna().sum() > 0:
            problemes.append(f"Valeurs manquantes dans {colonne}.")
    if (films["note_moyenne"] < SEUIL_NOTE).sum() > 0 or (films["nombre_votes"] < SEUIL_VOTES).sum() > 0:
        problemes.append("Des films ne respectent pas les seuils.")
    colonnes_emotions = []
    for colonne in films.columns:
        if colonne.startswith("emo_"):
            colonnes_emotions.append(colonne)
    if (films[colonnes_emotions].sum(axis=1) == 0).sum() > 0:
        problemes.append("Des films n'ont aucune émotion.")
    if list(films.columns) != ORDRE_COLONNES:
        problemes.append("Les colonnes ne correspondent pas au format attendu par l'app et le dashboard.")
    return problemes


def construire_catalogue(cle_api, liens=None, fichier_cache=FICHIER_CACHE_TMDB):
    """Enchaîne toutes les étapes. Renvoie (catalogue, entonnoir)."""
    if liens is None:
        liens = {"basics": LIEN_BASICS, "ratings": LIEN_RATINGS, "akas": LIEN_AKAS,
                 "principals": LIEN_PRINCIPALS, "noms": LIEN_NOMS}
    afficher("IMDb : films et notes…")
    films, entonnoir = lire_films_notes(liens["basics"], liens["ratings"])
    for etape, nombre in entonnoir:
        afficher(f"   {etape} : {nombre}")
    afficher("IMDb : titres français…")
    films = ajouter_titres_francais(films, liens["akas"])
    afficher("TMDB : langue, pays, résumé, affiche…")
    cache = mettre_a_jour_cache_tmdb(films, cle_api, fichier_cache)
    films = ajouter_donnees_tmdb(films, cache)
    afficher("IMDb : distribution…")
    films = ajouter_distribution(films, liens["principals"], liens["noms"])
    films = ajouter_emotions(films)
    films = films[ORDRE_COLONNES].sort_values("annee_sortie").reset_index(drop=True)
    return films, entonnoir


def lire_cle_api():
    """Clé TMDB : variable d'environnement, ou fichier .env à la racine en local."""
    try:
        from dotenv import load_dotenv
        load_dotenv(RACINE / ".env")
    except ImportError:
        pass
    cle_api = os.getenv("TMDB_API_KEY")
    if not cle_api:
        raise RuntimeError("TMDB_API_KEY introuvable : créez un fichier .env ou un secret GitHub.")
    return cle_api


def main():
    cle_api = lire_cle_api()
    films, entonnoir = construire_catalogue(cle_api)

    problemes = controler(films)
    if len(problemes) > 0:
        afficher("ÉCHEC des contrôles : le catalogue officiel n'est PAS modifié.")
        for probleme in problemes:
            afficher(f"   - {probleme}")
        sys.exit(1)

    films.to_csv(FICHIER_CATALOGUE, index=False)
    FICHIER_DATE.write_text(date.today().isoformat(), encoding="utf-8")
    sans_affiche = films["poster_path"].isna().sum()
    afficher(f"Catalogue enregistré : {len(films)} films, {sans_affiche} sans affiche.")


if __name__ == "__main__":
    main()
