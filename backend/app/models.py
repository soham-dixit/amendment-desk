"""Domain types shared by extraction, rules and storage. No I/O here."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum


class Outcome(StrEnum):
    PASS = "pass"
    REFER = "refer"
    ASK = "ask"
    NOT_RUN = "not_run"


class Status(StrEnum):
    ACCEPTED = "accepted"
    REFERRED = "referred"
    INFO_REQUESTED = "info_requested"
    APPROVED = "approved"
    DECLINED = "declined"


@dataclass(frozen=True)
class Email:
    sender: str
    subject: str
    body: str


@dataclass(frozen=True)
class TracedField:
    """A value the model read, and where in the email it came from."""

    name: str
    value: str | None = None
    quote: str | None = None
    source: str | None = None
    start: int | None = None
    end: int | None = None
    traced: bool = False

    @property
    def usable(self) -> str | None:
        return self.value if self.traced else None


@dataclass(frozen=True)
class Reading:
    is_plate_change: bool
    policy_number: TracedField
    current_plate: TracedField
    new_plate: TracedField
    effective_date: TracedField

    @property
    def fields(self) -> list[TracedField]:
        return [self.policy_number, self.current_plate, self.new_plate, self.effective_date]


@dataclass(frozen=True)
class Vehicle:
    plate: str
    category: str
    make: str
    model: str
    colour: str | None
    first_registered: date | None
    mass_kg: int | None
    list_price_eur: int | None
    export_flag: bool
    fetched_at: datetime | None = None
    id: int | None = None

    @property
    def label(self) -> str:
        model = self.model.removeprefix(self.make).strip()
        return f"{self.make} {model}".title()


@dataclass(frozen=True)
class Policy:
    id: int
    policy_number: str
    holder_name: str
    broker_name: str
    broker_email: str
    starts_on: date
    ends_on: date
    vehicle: Vehicle


@dataclass(frozen=True)
class RuleResult:
    code: str
    title: str
    outcome: Outcome
    detail: str


def compact(text: str) -> str:
    """Uppercase letters and digits only, so 'j-230-kk' and 'J230KK' compare equal."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())
