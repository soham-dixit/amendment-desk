"""Three sample emails: one inside the mandate, one outside, one incomplete."""

from datetime import date, timedelta

from .models import Email


def build_samples(today: date) -> dict[str, dict]:
    start = today + timedelta(days=7)
    when = f"{start.day} {start:%B %Y}"
    return {
        "inside": {
            "title": "A similar car",
            "hint": "Inside the mandate",
            "email": Email(
                "sanne@vandijk.example",
                "Plate change MOT-204817",
                "Hi team,\n\n"
                "Bakkerij De Vries has swapped their delivery car. Could you update policy MOT-204817?\n\n"
                "Old plate: XV-068-V\n"
                "New plate: J-230-KK\n"
                f"Starting {when}, please.\n\n"
                "Thanks,\nSanne\nVan Dijk Assurantiën",
            ),
        },
        "outside": {
            "title": "A much bigger car",
            "hint": "Outside the mandate",
            "email": Email(
                "joris@haven.example",
                "New car for Studio Meerkerk",
                "Hello,\n\n"
                "Our client Studio Meerkerk (policy MOT-402963) is trading in the Yaris, GZS-95-Z, for a new car. "
                f"The plate is GZS-97-K and they pick it up on {when}, so cover should start that day.\n\n"
                "Can you confirm today?\n\n"
                "Joris\nHaven Verzekeringen",
            ),
        },
        "incomplete": {
            "title": "A missing plate",
            "hint": "The broker forgot something",
            "email": Email(
                "sanne@vandijk.example",
                "Jansen Interieurbouw, other vehicle",
                "Hi,\n\n"
                "Jansen Interieurbouw is replacing the Golf on policy MOT-318552. "
                f"The new one arrives on {when}. Please put it on the policy from that date.\n\n"
                "Best,\nSanne",
            ),
        },
    }
