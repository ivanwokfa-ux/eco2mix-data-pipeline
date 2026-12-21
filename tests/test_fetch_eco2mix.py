"""Tests unitaires du script de collecte éCO2mix.

Aucun test n'appelle Internet : l'API est remplacée par une fausse session.
"""

from __future__ import annotations

import json
from datetime import date

import pytest
import requests

from ingestion import fetch_eco2mix
from ingestion.fetch_eco2mix import (
    PAGE_SIZE,
    build_where_clause,
    fetch_day,
    save_ndjson,
    validate_records,
)


# ---------------------------------------------------------------------------
# Outils de test
# ---------------------------------------------------------------------------

def make_record(**overrides) -> dict:
    """Fabrique un enregistrement valide, modifiable champ par champ."""
    record = {
        "perimetre": "France",
        "nature": "Données temps réel",
        "date": "2026-12-20",
        "date_heure": "2026-12-20T10:00:00+00:00",
        "consommation": 63526,
        "taux_co2": 40,
        "nucleaire": 48457,
        "hydraulique_fil_eau_eclusee": "5742",  # texte, comme dans l'API réelle
    }
    record.update(overrides)
    return record


class FakeResponse:
    """Imite un objet requests.Response."""

    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code
        self.ok = status_code < 400
        self.text = json.dumps(payload)

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        if not self.ok:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    """Imite requests.Session : renvoie les réponses préparées, dans l'ordre."""

    def __init__(self, responses: list[FakeResponse]):
        self._responses = list(responses)
        self.calls: list[dict] = []  # paramètres reçus à chaque appel

    def get(self, url: str, params: dict | None = None, timeout: int | None = None):
        self.calls.append(params)
        return self._responses.pop(0)


# ---------------------------------------------------------------------------
# Filtre de requête
# ---------------------------------------------------------------------------

def test_where_clause_compare_la_date_comme_du_texte():
    clause = build_where_clause(date(2026, 12, 20))
    assert clause == "`date` = '2026-12-20' and consommation is not null"


# ---------------------------------------------------------------------------
# Validation Pydantic
# ---------------------------------------------------------------------------

def test_une_ligne_valide_est_conservee():
    valid, rejected = validate_records([make_record()])
    assert len(valid) == 1
    assert rejected == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"consommation": -10},                          # consommation négative
        {"consommation": None},                         # consommation absente
        {"date_heure": "2026-12-20T10:00:00"},          # date sans fuseau horaire
    ],
    ids=["consommation_negative", "consommation_nulle", "date_sans_fuseau"],
)
def test_une_ligne_invalide_est_rejetee(overrides):
    valid, rejected = validate_records([make_record(**overrides)])
    assert valid == []
    assert rejected == 1


def test_les_donnees_brutes_ne_sont_pas_modifiees():
    """ELT : on charge la donnée telle quelle, le nettoyage se fera dans dbt."""
    valid, _ = validate_records([make_record()])
    assert valid[0]["hydraulique_fil_eau_eclusee"] == "5742"  # reste du texte
    assert valid[0]["date_heure"] == "2026-12-20T10:00:00+00:00"


# ---------------------------------------------------------------------------
# Pagination et erreurs API
# ---------------------------------------------------------------------------

def test_fetch_day_parcourt_toutes_les_pages():
    page_pleine = [make_record() for _ in range(PAGE_SIZE)]   # 100 lignes
    derniere_page = [make_record() for _ in range(3)]          # 3 lignes
    session = FakeSession([
        FakeResponse({"results": page_pleine}),
        FakeResponse({"results": derniere_page}),
    ])

    records = fetch_day(date(2026, 12, 20), session=session)

    assert len(records) == PAGE_SIZE + 3
    assert [call["offset"] for call in session.calls] == [0, PAGE_SIZE]


def test_fetch_day_leve_une_erreur_si_l_api_refuse():
    session = FakeSession([
        FakeResponse({"error_code": "BadRequest", "message": "filtre invalide"}, 400),
    ])
    with pytest.raises(requests.HTTPError):
        fetch_day(date(2026, 12, 20), session=session)


# ---------------------------------------------------------------------------
# Écriture du fichier
# ---------------------------------------------------------------------------

def test_save_ndjson_ecrit_une_ligne_json_par_enregistrement(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_eco2mix, "OUTPUT_DIR", tmp_path)
    records = [make_record(), make_record(consommation=60000)]

    path = save_ndjson(records, date(2026, 12, 20))

    assert path.name == "eco2mix_national_2026-12-20.ndjson"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[1])["consommation"] == 60000