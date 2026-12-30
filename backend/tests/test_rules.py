from datetime import date, timedelta

from app.extraction import trace
from app.models import Policy, Status
from app.rules import Facts, decide, evaluate

from .fakes import plate_change_email, said, vehicle

TODAY = date.today()
POLICY = Policy(
    1,
    "MOT-204817",
    "Bakkerij De Vries",
    "Van Dijk Assurantiën",
    "sanne@vandijk.example",
    TODAY - timedelta(days=400),
    TODAY + timedelta(days=400),
    vehicle("XV068V", mass_kg=1245, list_price_eur=28000),
)


def status_for(new_vehicle, **email_options) -> Status:
    email, extracted = plate_change_email(**email_options)
    return decide(evaluate(Facts(email.sender, TODAY, trace(extracted, email), POLICY, new_vehicle)))


def test_accepts_up_to_the_limit_and_refers_above_it():
    assert status_for(vehicle(mass_kg=1556, list_price_eur=35000)) is Status.ACCEPTED  # +25%
    assert status_for(vehicle(mass_kg=1557)) is Status.REFERRED
    assert status_for(vehicle(list_price_eur=35001)) is Status.REFERRED


def test_anything_unverified_is_not_accepted():
    assert status_for(vehicle(mass_kg=None)) is Status.REFERRED
    assert status_for(vehicle(category="Bedrijfsauto")) is Status.REFERRED
    assert status_for(vehicle(), days_ahead=-1) is Status.REFERRED
    assert status_for(None) is Status.INFO_REQUESTED  # plate unknown to RDW


def test_a_value_the_email_does_not_contain_is_rejected():
    email, extracted = plate_change_email()
    extracted.new_plate = said("GZS97K", "J-230-KK")  # quote exists, value does not match it
    extracted.policy_number = said("MOT-999999")  # quote is invented
    reading = trace(extracted, email)
    assert reading.new_plate.usable is None
    assert reading.policy_number.usable is None


def test_a_quote_is_located_across_a_wrapped_line():
    email, extracted = plate_change_email()
    extracted.current_plate = said("XV068V", "replace  XV-068-V")
    field = trace(extracted, email).current_plate
    assert email.body[field.start : field.end] == "replace XV-068-V"
