"""Collecte des données éCO2mix nationales (RTE, via ODRÉ) pour une journée.

Usage :
    python -m ingestion.fetch_eco2mix               # hier (heure de Paris)
    python -m ingestion.fetch_eco2mix --date 2026-12-20
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

API_URL = (
    "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
    "eco2mix-national-tr/records"
)
PAGE_SIZE = 100          # maximum autorisé par l'API
TIMEOUT_SECONDS = 30
OUTPUT_DIR = Path("data/raw")
PARIS_TZ = ZoneInfo("Europe/Paris")

logger = logging.getLogger("fetch_eco2mix")


class Eco2mixRecord(BaseModel):
    """Contrat minimal attendu pour chaque enregistrement.

    On ne valide que les champs indispensables. Les autres champs sont
    acceptés tels quels (extra="allow") : ils seront nettoyés dans dbt.
    """

    model_config = ConfigDict(extra="allow")

    perimetre: str
    nature: str
    date_heure: AwareDatetime          # doit contenir un fuseau horaire
    consommation: int = Field(ge=0)    # en MW, jamais négative
    taux_co2: int | None = Field(default=None, ge=0)   # en gCO2/kWh
    nucleaire: int | None = Field(default=None, ge=0)  # en MW


def build_where_clause(day: date) -> str:
    """Filtre ODSQL.

    - `date` est un mot réservé d'ODSQL, d'où les backquotes.
    - Ce champ est stocké en TEXTE par l'API ("AAAA-MM-JJ"), on le compare
      donc à une chaîne et non à un littéral date'...'.
    """
    return f"`date` = '{day.isoformat()}' and consommation is not null"


def fetch_day(day: date, session: requests.Session | None = None) -> list[dict]:
    """Récupère toutes les lignes d'une journée, page par page."""
    session = session or requests.Session()
    records: list[dict] = []
    offset = 0

    while True:
        params = {
            "where": build_where_clause(day),
            "order_by": "date_heure",
            "limit": PAGE_SIZE,
            "offset": offset,
        }
        response = session.get(API_URL, params=params, timeout=TIMEOUT_SECONDS)

        if not response.ok:
            # L'API explique ses refus dans le corps de la réponse : on l'affiche
            logger.error(
                "Erreur API %d : %s", response.status_code, response.text[:500]
            )
            response.raise_for_status()

        page = response.json()["results"]
        records.extend(page)
        logger.info("Page offset=%d : %d lignes reçues", offset, len(page))

        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE

    return records


def validate_records(records: list[dict]) -> tuple[list[dict], int]:
    """Sépare les lignes valides des lignes rejetées. Renvoie les données brutes."""
    valid: list[dict] = []
    rejected = 0

    for raw in records:
        try:
            Eco2mixRecord.model_validate(raw)
            valid.append(raw)
        except ValidationError as exc:
            rejected += 1
            first_error = exc.errors()[0]
            logger.warning(
                "Ligne rejetée (date_heure=%s) : champ %s -> %s",
                raw.get("date_heure"),
                first_error["loc"],
                first_error["msg"],
            )

    return valid, rejected


def save_ndjson(records: list[dict], day: date) -> Path:
    """Écrit une ligne JSON par enregistrement (format chargé par BigQuery)."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"eco2mix_national_{day.isoformat()}.ndjson"

    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    return path


def parse_args() -> argparse.Namespace:
    yesterday = datetime.now(PARIS_TZ).date() - timedelta(days=1)
    parser = argparse.ArgumentParser(description="Collecte éCO2mix pour une journée.")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=yesterday,
        help="Jour à collecter au format AAAA-MM-JJ (défaut : hier, heure de Paris).",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    args = parse_args()
    day: date = args.date
    logger.info("Collecte des données éCO2mix du %s", day)

    records = fetch_day(day)
    if not records:
        logger.error("Aucune donnée reçue pour le %s.", day)
        return 1

    valid, rejected = validate_records(records)
    logger.info("%d lignes valides, %d rejetées", len(valid), rejected)
    if not valid:
        logger.error("Aucune ligne valide : arrêt.")
        return 1

    # Métadonnée d'ingestion : utile pour tracer quand chaque ligne est arrivée
    ingested_at = datetime.now(timezone.utc).isoformat()
    for record in valid:
        record["_ingested_at"] = ingested_at

    path = save_ndjson(valid, day)
    logger.info("Fichier écrit : %s", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())