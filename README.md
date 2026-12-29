# ⚡ eco2mix-data-pipeline

![Pipeline quotidien](https://github.com/ivanwokfa-ux/eco2mix-data-pipeline/actions/workflows/daily_pipeline.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.14-blue)
![dbt](https://img.shields.io/badge/dbt-1.12-orange)
![BigQuery](https://img.shields.io/badge/Google%20BigQuery-sandbox-4285F4)

Pipeline de données **de bout en bout** sur l'électricité en France (RTE éCO2mix) :
collecte Python → Google BigQuery → transformations et tests dbt → tableau de bord Looker Studio,
**automatisé chaque jour** avec GitHub Actions.

📊 **[Voir le tableau de bord en ligne]https://datastudio.google.com/reporting/3ec9a735-79a8-423a-b996-3fb156b4688d**

![Tableau de bord](docs/dashboard.png)

---

## 🎯 Question métier

> **À quels moments l'électricité française est-elle la moins carbonée, et quelles filières l'expliquent ?**

**Résultats sur la période observée (novembre-décembre 2026) :**
- 🌙 **Les heures les moins carbonées se situent entre 2 h et 5 h** (environ 37 gCO2/kWh) : la consommation est faible et le nucléaire couvre l'essentiel de la demande.
- 🌆 **La pointe du soir (17 h-19 h) est la plus carbonée** (environ 45 gCO2/kWh) : la demande culmine après le coucher du soleil et les centrales au gaz complètent le mix.
- 🎄 **Pendant les fêtes de fin d'année, l'intensité carbone chute à environ 15 gCO2/kWh**, contre près de 50 en semaine ordinaire : la baisse de l'activité industrielle réduit le recours au gaz.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    A["API ODRÉ<br/>(éCO2mix - RTE)"] -->|"Python : pagination<br/>+ validation Pydantic"| B["Fichier NDJSON"]
    B -->|"Chargement idempotent<br/>(remplacement de partition)"| C[("BigQuery<br/>raw_eco2mix")]
    C -->|dbt| D["staging<br/>(vue typée)"]
    D --> E["intermediate<br/>(mix au 1/4 d'heure)"]
    E --> F[("marts<br/>(tables)")]
    F --> G["Looker Studio"]
    H["GitHub Actions<br/>(cron quotidien)"] -.->|orchestre| A
```

| Couche | Outil | Rôle |
|---|---|---|
| **Extract** | Python (`requests`, `pydantic`) | Collecte paginée de l'API, validation d'un contrat minimal |
| **Load** | `google-cloud-bigquery` | Chargement dans une table brute partitionnée par jour |
| **Transform** | dbt (staging → intermediate → marts) | Typage, calculs du mix, agrégats métier |
| **Qualité** | pytest + 25 tests dbt | Tests unitaires du code et tests de qualité des données |
| **Orchestration** | GitHub Actions | Exécution quotidienne, secrets chiffrés, rattrapage à la demande |
| **Visualisation** | Looker Studio | Tableau de bord public |

---

## 🧠 Choix techniques

- **ELT plutôt qu'ETL.** La donnée brute est chargée telle quelle (JSON dans une colonne `payload`) et transformée ensuite dans l'entrepôt. Si l'API ajoute ou renomme un champ, l'ingestion ne casse pas (*schema-on-read*).
- **Chargement idempotent.** Chaque journée remplace sa propre partition (`WRITE_TRUNCATE` sur `table$AAAAMMJJ`). Relancer le pipeline ne crée jamais de doublons.
- **Adapté aux contraintes du bac à sable BigQuery** (gratuit, sans carte bancaire) : pas de `MERGE`, tables expirées après 60 jours. Le pipeline sait tout reconstruire grâce à une option de rattrapage (`--days N`).
- **Qualité des données à chaque couche** : unicité et non-nullité des clés, valeurs acceptées, plages plausibles (`dbt_utils.accepted_range`), complétude des journées (92 à 100 mesures selon les changements d'heure).
- **Rigueur métier** : conversion puissance → énergie (MW × 0,25 h → MWh), intensité carbone quotidienne **pondérée par la production**, horodatage de référence en UTC.
- **Sécurité** : aucun secret dans le code. Variables d'environnement en local (`.env`), secrets chiffrés dans GitHub, compte de service limité au strict nécessaire (moindre privilège).

---

## 🗂️ Structure du dépôt

```
├── .github/workflows/daily_pipeline.yml   # orchestration quotidienne
├── ingestion/
│   ├── fetch_eco2mix.py                   # collecte + validation Pydantic
│   ├── load_bigquery.py                   # chargement idempotent BigQuery
│   └── run_pipeline.py                    # point d'entrée (option --days)
├── tests/                                 # tests unitaires pytest (API simulée)
├── transform/                             # projet dbt
│   ├── models/staging/                    # source + modèle typé
│   ├── models/intermediate/               # calculs du mix au 1/4 d'heure
│   ├── models/marts/                      # tables finales du tableau de bord
│   ├── macros/                            # macro json_int
│   └── tests/                             # tests singuliers
└── scripts/load-env.ps1                   # chargement du .env (Windows)
```

---

## 🚀 Lancer le projet en local

**Prérequis :** Python 3.12+, un projet Google Cloud avec BigQuery (le bac à sable suffit) et un compte de service ayant les rôles *BigQuery Data Editor* et *BigQuery Job User*.

```powershell
git clone https://github.com/ivanwokfa-ux/eco2mix-data-pipeline.git
cd eco2mix-data-pipeline
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Configuration : copier le modèle puis renseigner les valeurs
Copy-Item .env.example .env

# Tests unitaires
python -m pytest -v

# Ingestion (rattrapage des 30 derniers jours)
python -m ingestion.run_pipeline --days 30

# Transformations et tests dbt
. .\scripts\load-env.ps1
cd transform
dbt deps
dbt build
```

--- 

## 🔭 Limites et améliorations possibles

- **Authentification sans clé** : remplacer la clé JSON par la *Workload Identity Federation* entre GitHub et Google Cloud.
- **Données consolidées** : RTE remplace les données temps réel par des données consolidées (M+1), puis définitives (A+1). Recharger ces versions améliorerait la précision de l'historique.
- **Environnements séparés** : une cible dbt `prod` distincte de `dev`.
- **Supervision** : tests de fraîcheur des sources (`dbt source freshness`) et alertes en cas d'échec du pipeline.

---

## 👤 Auteur

**Ivan Beauvillier Wokfa** - étudiant ingénieur en Data Engineering à l'ESEO Paris
Recherche un **stage (juillet 2027)** et une **alternance (septembre 2027)** en data.