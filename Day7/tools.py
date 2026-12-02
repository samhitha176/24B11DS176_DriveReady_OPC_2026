import csv
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

llm = ChatGroq(
    model="openai/gpt-oss-20b",
    temperature=0.2,
    max_retries=3,
)

PACKAGES = {
    "goa": {"days": 3, "price": 5000},
    "kerala": {"days": 4, "price": 8000},
    "manali": {"days": 5, "price": 12000},
    "jaipur": {"days": 3, "price": 6000},
}


def check_notice(date_text: str) -> tuple[bool, str]:
    """Check TravelEase's minimum 48-hour advance booking policy (YYYY-MM-DD)."""
    try:
        travel_date = datetime.strptime(date_text.strip(), "%Y-%m-%d").date()
    except ValueError:
        return False, "Invalid travel date. Please use YYYY-MM-DD format."

    try:
        ist = ZoneInfo("Asia/Kolkata")
    except ZoneInfoNotFoundError:
        ist = timezone(timedelta(hours=5, minutes=30))
    today = datetime.now(ist).date()
    days_left = (travel_date - today).days

    if days_left < 2:
        return (
            False,
            "Booking notice is less than 48 hours or the travel date is not in the future.",
        )

    return (
        True,
        f"Booking notice requirement is satisfied ({days_left} calendar days until travel).",
    )


def save_booking(booking: dict, path: str = "data/bookings.csv") -> None:
    """Append one owner-approved TravelEase booking enquiry to the CSV file."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    is_new = not os.path.exists(path)
    fieldnames = [
        "customer_name",
        "destination",
        "travel_date",
        "travellers",
        "price_per_person",
        "total_price",
        "status",
    ]
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if is_new:
            writer.writeheader()
        writer.writerow({k: booking.get(k, "") for k in fieldnames})
