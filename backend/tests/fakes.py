"""Stand-ins for Claude and RDW, so tests are free, offline and repeatable."""

from datetime import date, timedelta

from app.extraction import ExtractedEmail, ExtractedValue, ExtractionUnavailable
from app.models import Email, Vehicle
from app.registry import RegistryUnavailable


def vehicle(plate="J230KK", mass_kg=1365, list_price_eur=30687, category="Personenauto") -> Vehicle:
    return Vehicle(
        plate,
        category,
        "TOYOTA",
        "TOYOTA COROLLA",
        "GRIJS",
        date(2020, 8, 31),
        mass_kg,
        list_price_eur,
        False,
    )


REGISTER = {"J230KK": vehicle(), "GZS97K": vehicle("GZS97K", mass_kg=2420, list_price_eur=127464)}


def said(value: str | None, quote: str | None = None) -> ExtractedValue:
    return ExtractedValue(value=value, quote=quote if quote is not None else value)


def plate_change_email(
    new_plate="J-230-KK", sender="sanne@vandijk.example", policy="MOT-204817", days_ahead=7
) -> tuple[Email, ExtractedEmail]:
    start = (date.today() + timedelta(days=days_ahead)).isoformat()
    body = f"Policy {policy}: please replace XV-068-V with {new_plate or 'the new car'} from {start}."
    extracted = ExtractedEmail(
        request_type="plate_change",
        policy_number=said(policy),
        current_plate=said("XV-068-V"),
        new_plate=said(new_plate),
        effective_date=said(start),
    )
    return Email(sender, "Plate change", body), extracted


class FakeExtractor:
    model = "fake"

    def __init__(self) -> None:
        self.answer: ExtractedEmail | None = None

    async def extract(self, email, received_on):
        if self.answer is None:
            raise ExtractionUnavailable("offline")
        return self.answer


class FakeRegistry:
    def __init__(self) -> None:
        self.down = False

    async def find(self, plate):
        if self.down:
            raise RegistryUnavailable("offline")
        return REGISTER.get(plate)

    async def close(self):
        pass
