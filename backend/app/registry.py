"""Vehicle lookups in the open data of RDW, the Dutch vehicle authority."""

from datetime import date, datetime
from typing import Protocol

import httpx

from .models import Vehicle

RDW_URL = "https://opendata.rdw.nl/resource/m9d7-ebf2.json"


class RegistryUnavailable(Exception):
    pass


class Registry(Protocol):
    async def find(self, plate: str) -> Vehicle | None: ...


class RdwRegistry:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=6, transport=httpx.AsyncHTTPTransport(retries=1))

    async def find(self, plate: str) -> Vehicle | None:
        try:
            response = await self._client.get(RDW_URL, params={"kenteken": plate})
            response.raise_for_status()
            rows = response.json()
            return _parse(rows[0]) if rows else None
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            raise RegistryUnavailable(type(error).__name__) from error

    async def close(self) -> None:
        await self._client.aclose()


def _parse(row: dict[str, str]) -> Vehicle:
    registered = row.get("datum_eerste_toelating")
    return Vehicle(
        plate=row["kenteken"],
        category=row["voertuigsoort"],
        make=row["merk"],
        model=row.get("handelsbenaming", ""),
        colour=row.get("eerste_kleur"),
        first_registered=_date(registered) if registered else None,
        mass_kg=_positive(row.get("massa_rijklaar")),
        list_price_eur=_positive(row.get("catalogusprijs")),
        export_flag=row.get("export_indicator") == "Ja",
    )


def _date(value: str) -> date:
    return datetime.strptime(value, "%Y%m%d").date()


def _positive(value: str | None) -> int | None:
    number = int(float(value)) if value else 0
    return number if number > 0 else None
