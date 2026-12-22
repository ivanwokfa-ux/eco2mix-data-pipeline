"""Chargement d'une journée éCO2mix (fichier NDJSON) dans BigQuery.

La table brute est partitionnée par jour. Chaque chargement remplace la
partition du jour concerné (WRITE_TRUNCATE) : relancer le script pour le
même jour ne crée pas de doublons (chargement idempotent).

Usage :
    python -m ingestion.load_bigquery               # hier (heure de Paris)
    python -m ingestion.load_bigquery --date 2026-12-20
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from google.cloud import bigquery

from ingestion.fetch_eco2mix import OUTPUT_DIR, PARIS_TZ

TABLE_NAME = "eco2mix_national_raw"
SOURCE = "odre:eco2mix-national-tr"
BQ_LOCATION = "EU"

SCHEMA = [
    bigquery.SchemaField(
        "date_jour", "DATE", mode="REQUIRED",
        description="Jour des mesures (heure de Paris), clé de partition",
    ),
    bigquery.SchemaField(
        "ingested_at", "TIMESTAMP", mode="NULLABLE",
        description="Horodatage UTC de la collecte",
    ),
    bigquery.SchemaField(
        "source", "STRING", mode="REQUIRED",
        description="Jeu de données d'origine",
    ),
    bigquery.SchemaField(
        "payload", "STRING", mode="REQUIRED",
        description="Enregistrement brut renvoyé par l'API, au format JSON",
    ),
]

logger = logging.getLogger("load_bigquery")


def get_config() -> tuple[str, str]:
    """Lit la configuration dans les variables d'environnement (.env en local)."""
    load_dotenv()
    project = os.getenv("GCP_PROJECT_ID")
    dataset = os.getenv("BQ_DATASET_RAW", "raw_eco2mix")
    if not project:
        raise RuntimeError("Variable GCP_PROJECT_ID manquante (voir .env.example).")
    return project, dataset


def read_ndjson(path: Path) -> list[dict]:
    """Lit un fichier NDJSON : un objet JSON par ligne."""
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def build_rows(records: list[dict], day: date) -> list[dict]:
    """Transforme les enregistrements bruts en lignes de la table brute."""
    rows: list[dict] = []
    for record in records:
        payload = {key: value for key, value in record.items() if key != "_ingested_at"}
        rows.append(
            {
                "date_jour": day.isoformat(),
                "ingested_at": record.get("_ingested_at"),
                "source": SOURCE,
                "payload": json.dumps(payload, ensure_ascii=False),
            }
        )
    return rows


def ensure_table(client: bigquery.Client, table_id: str) -> None:
    """Crée la table partitionnée si elle n'existe pas encore."""
    table = bigquery.Table(table_id, schema=SCHEMA)
    table.time_partitioning = bigquery.TimePartitioning(
        type_=bigquery.TimePartitioningType.DAY,
        field="date_jour",
    )
    table.description = "Données éCO2mix nationales brutes (RTE / ODRÉ)"
    client.create_table(table, exists_ok=True)


def load_rows(
    client: bigquery.Client, table_id: str, rows: list[dict], day: date
) -> int:
    """Remplace la partition du jour par les nouvelles lignes."""
    destination = f"{table_id}${day:%Y%m%d}"   # ex. ...eco2mix_national_raw$20261220
    job_config = bigquery.LoadJobConfig(
        schema=SCHEMA,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    job = client.load_table_from_json(
        rows, destination, job_config=job_config, location=BQ_LOCATION
    )
    job.result()  # attend la fin du chargement (lève une erreur en cas d'échec)
    return job.output_rows


def count_rows(client: bigquery.Client, table_id: str, day: date) -> int:
    """Compte les lignes présentes pour un jour (contrôle après chargement)."""
    query = f"SELECT COUNT(*) AS n FROM `{table_id}` WHERE date_jour = @day"
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("day", "DATE", day)]
    )
    result = client.query(query, job_config=job_config, location=BQ_LOCATION).result()
    return next(iter(result)).n


def parse_args() -> argparse.Namespace:
    yesterday = datetime.now(PARIS_TZ).date() - timedelta(days=1)
    parser = argparse.ArgumentParser(description="Charge une journée éCO2mix dans BigQuery.")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=yesterday,
        help="Jour à charger au format AAAA-MM-JJ (défaut : hier, heure de Paris).",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    args = parse_args()
    day: date = args.date

    project, dataset = get_config()
    table_id = f"{project}.{dataset}.{TABLE_NAME}"

    path = OUTPUT_DIR / f"eco2mix_national_{day.isoformat()}.ndjson"
    if not path.exists():
        logger.error("Fichier introuvable : %s (lance d'abord la collecte).", path)
        return 1

    records = read_ndjson(path)
    rows = build_rows(records, day)
    logger.info("%d lignes lues depuis %s", len(rows), path)

    client = bigquery.Client(project=project)
    ensure_table(client, table_id)

    loaded = load_rows(client, table_id, rows, day)
    logger.info("%d lignes chargées dans %s (partition %s)", loaded, table_id, day)

    total = count_rows(client, table_id, day)
    logger.info("Contrôle : %d lignes présentes pour le %s", total, day)
    if total != len(rows):
        logger.error("Écart entre lignes lues (%d) et présentes (%d).", len(rows), total)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())