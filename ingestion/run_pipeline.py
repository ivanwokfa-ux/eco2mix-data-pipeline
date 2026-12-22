"""Pipeline d'ingestion complet : API éCO2mix -> fichier NDJSON -> BigQuery.

Usage :
    python -m ingestion.run_pipeline                    # hier (heure de Paris)
    python -m ingestion.run_pipeline --date 2026-12-20  # un jour précis
    python -m ingestion.run_pipeline --days 30          # rattrapage des 30 derniers jours
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime, timedelta, timezone

from google.cloud import bigquery

from ingestion.fetch_eco2mix import PARIS_TZ, fetch_day, save_ndjson, validate_records
from ingestion.load_bigquery import (
    TABLE_NAME,
    build_rows,
    count_rows,
    ensure_table,
    get_config,
    load_rows,
)

logger = logging.getLogger("run_pipeline")


def run_day(day: date, client: bigquery.Client, table_id: str) -> int:
    """Exécute le pipeline complet pour une journée. Renvoie le nombre de lignes chargées."""
    records = fetch_day(day)
    if not records:
        raise RuntimeError(f"Aucune donnée reçue de l'API pour le {day}.")

    valid, rejected = validate_records(records)
    if not valid:
        raise RuntimeError(f"Aucune ligne valide pour le {day}.")

    ingested_at = datetime.now(timezone.utc).isoformat()
    for record in valid:
        record["_ingested_at"] = ingested_at

    save_ndjson(valid, day)  # copie locale, utile pour le débogage

    rows = build_rows(valid, day)
    load_rows(client, table_id, rows, day)

    total = count_rows(client, table_id, day)
    if total != len(rows):
        raise RuntimeError(
            f"Écart pour le {day} : {len(rows)} lignes envoyées, {total} présentes."
        )

    logger.info("%s : %d lignes chargées (%d rejetées)", day, total, rejected)
    return total


def days_to_process(end_day: date, nb_days: int) -> list[date]:
    """Liste des jours à traiter, du plus ancien au plus récent."""
    return [end_day - timedelta(days=offset) for offset in range(nb_days - 1, -1, -1)]


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("--days doit être supérieur ou égal à 1")
    return number


def parse_args() -> argparse.Namespace:
    yesterday = datetime.now(PARIS_TZ).date() - timedelta(days=1)
    parser = argparse.ArgumentParser(description="Pipeline d'ingestion éCO2mix -> BigQuery.")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=yesterday,
        help="Dernier jour à traiter, AAAA-MM-JJ (défaut : hier, heure de Paris).",
    )
    parser.add_argument(
        "--days",
        type=positive_int,
        default=1,
        help="Nombre de jours à traiter en remontant depuis --date (défaut : 1).",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()

    project, dataset = get_config()
    table_id = f"{project}.{dataset}.{TABLE_NAME}"
    client = bigquery.Client(project=project)
    ensure_table(client, table_id)

    days = days_to_process(args.date, args.days)
    logger.info("Traitement de %d jour(s) : du %s au %s", len(days), days[0], days[-1])

    failures: list[date] = []
    for day in days:
        try:
            run_day(day, client, table_id)
        except Exception:  # on continue avec les jours suivants
            logger.exception("Échec pour le %s", day)
            failures.append(day)

    if failures:
        logger.error("%d jour(s) en échec : %s", len(failures), ", ".join(map(str, failures)))
        return 1

    logger.info("Pipeline terminé avec succès pour %d jour(s).", len(days))
    return 0


if __name__ == "__main__":
    sys.exit(main())