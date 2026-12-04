# 🎬 Grand Angle 2.0 — Le ciné à la carte

Version 2.0 du projet de cinéma **Grand Angle** (Projet 2, Groupe 3) : un cinéma de **6 salles** au cœur du **3e arrondissement de Paris**, une salle par **émotion**, et une **application de recommandation** pour choisir sa séance.

**Ce que la version 2.0 apporte :**
- un **catalogue élargi** : au moins **2 000 votes** et une note d'au moins **7** (contre 5 000 votes et 7,5 dans le Projet 2) ;
- un catalogue **mis à jour automatiquement chaque nuit** à partir des bases en ligne (IMDb et API TMDB) ;
- des **résumés en français** et des **affiches françaises** quand TMDB en dispose.

**Application en ligne :** _[lien Streamlit Community Cloud]_

---

## 📁 Structure du dépôt

```
Projet 2.0/
├── .github/workflows/
│   └── mise_a_jour_catalogue.yml   # Tâche planifiée : reconstruit le catalogue chaque nuit
├── .streamlit/config.toml          # Thème sombre de l'application
├── app/
│   ├── app.py                      # Application Streamlit
│   └── assets/logo_grand_angle.png
├── catalogue/
│   ├── films.csv                   # Catalogue officiel (mis à jour automatiquement)
│   ├── tmdb_cache.csv              # Réponses de l'API TMDB déjà obtenues (créé au 1er passage)
│   └── derniere_mise_a_jour.txt    # Date du dernier catalogue
├── dashboard/Grand_Angle_Dashboard.pbix
├── notebooks/
│   ├── 01_preparation_donnees.ipynb   # La construction du catalogue, étape par étape
│   └── 02_recommandation.ipynb        # Le modèle de recommandation sur le catalogue élargi
├── pipeline/
│   └── construire_catalogue.py     # Le script de construction (utilisé par le robot et le notebook 01)
├── .env                            # Clé d'API TMDB personnelle (NON versionnée)
├── requirements.txt
└── README.md
```

---

## 🔄 La mise à jour automatique

```
Chaque nuit (GitHub Actions)
   │
   ├─ 1. IMDb en ligne : films, notes, titres français, distribution
   ├─ 2. API TMDB : uniquement les NOUVEAUX films (les autres sont dans le cache)
   ├─ 3. Contrôles qualité  ──► en cas d'échec, le catalogue de la veille reste en place
   ├─ 4. Enregistrement de catalogue/films.csv dans le dépôt
   │
   └─► Streamlit Cloud redémarre l'application avec le nouveau catalogue
```

**Garde-fous :**
- le catalogue n'est remplacé que si **tous les contrôles** passent (nombre de films, doublons, valeurs manquantes, seuils, colonnes) ;
- le cache TMDB est enregistré **au fur et à mesure** : un passage interrompu reprend là où il s'était arrêté ;
- les **colonnes sont identiques** au catalogue du Projet 2 : l'application et le dashboard fonctionnent sans modification.

### Mise en place (une seule fois)
1. Créer un dépôt GitHub pour ce dossier et y pousser le code.
2. **Settings → Secrets and variables → Actions → New repository secret** : `TMDB_API_KEY` = la clé d'API TMDB.
3. Onglet **Actions** → *Mise à jour du catalogue* → **Run workflow** pour le premier passage. Il interroge TMDB pour tout le catalogue : compter 1 à 2 heures. Les passages suivants prennent quelques minutes.
4. Déployer l'application sur Streamlit Community Cloud : fichier principal `app/app.py`.

> Le robot enregistre un commit chaque nuit : commencer chaque séance de travail par `git pull`.

---

## ⚙️ Installation locale

```bash
python -m venv .venv
source .venv/Scripts/activate      # Windows (Git Bash)
pip install -r requirements.txt
streamlit run app/app.py
```

Pour reconstruire le catalogue sur son ordinateur (facultatif) : créer un fichier `.env` à la racine contenant `TMDB_API_KEY=votre_cle` (clé d'API TMDB, pas le jeton d'accès en lecture), puis lancer `python pipeline/construire_catalogue.py`.

---

## 🗂️ Données sources

| Source | Données | Accès |
|---|---|---|
| **IMDb** | `title.basics`, `title.ratings`, `title.akas`, `title.principals`, `name.basics` | Lus en ligne depuis [datasets.imdbws.com](https://datasets.imdbws.com/), mis à jour chaque jour |
| **API TMDB** | Langue originale, pays, sociétés de production, résumé, affiche | `/find/{tconst}` puis `/movie/{id}` (avec traductions et affiches françaises) |

Le fichier TMDB figé du Projet 2 (antérieur à 2024) n'est plus utilisé : l'API couvre aussi les films récents.

---

## 🧹 Règles du catalogue

| Règle | Justification |
|---|---|
| `titleType == "movie"` | Un cinéma projette des longs métrages |
| `numVotes >= 2000` | Notoriété et fiabilité de la note |
| `averageRating >= 7` | Exigence de qualité |
| `isAdult == 0` | Cinéma tout public |
| Année, durée et genres renseignés | Indispensables au modèle de recommandation |

**Enrichissements :** titre France (`title.akas`, région FR), puis titre français TMDB, puis titre international · langue, pays, résumé et affiche (API TMDB) · 3 premiers acteurs ou actrices et réalisateurs (`title.principals`) · 6 émotions déduites des genres (Drama ne compte pour « s'émouvoir » que s'il est le seul genre).

---

## 🎯 La recommandation

Inchangée par rapport au Projet 2 : `NearestNeighbors` (apprentissage non supervisé, distance euclidienne) sur les **genres**, la **langue originale**, l'**année** et la **durée**. L'application cherche 300 voisins, garde ceux qui passent les filtres du spectateur et ont une affiche, puis en affiche 6.

Nouveauté : une langue manquante reste **vide** (et non plus `inconnue`), pour que ces films ne se ressemblent pas « par leur vide ».

---

## ⚠️ Limites et pistes d'amélioration

| Limite | Piste |
|---|---|
| Le modèle ne sait pas **de quoi parle** un film | Comparer les résumés (TF-IDF et distance cosinus) |
| Le genre n'est qu'une **approximation de l'émotion** | Affiner le dictionnaire des émotions |
| Le seuil de votes **défavorise les films anciens** | Un seuil de votes adapté à l'époque |
| Les coproductions comptent comme films français | Distinguer production majoritaire et coproduction |
| Le cinéma ne sait pas **ce que cherche son public** | Enregistrer les films recherchés (sans donnée personnelle) pour programmer des cycles |

---

## 🛠️ Outils

Python · pandas · scikit-learn · requests (API TMDB) · Streamlit · GitHub Actions · Power BI · Git / GitHub
