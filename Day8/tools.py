import csv
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import chromadb
from dotenv import load_dotenv
from langchain.tools import tool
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

TRAVEL_FAQS = {
    "goa_package": "Goa package costs Rs 5000 per person for 3 days.",
    "kerala_package": "Kerala package costs Rs 8000 per person for 4 days.",
    "manali_package": "Manali package costs Rs 12000 per person for 5 days.",
    "jaipur_package": "Jaipur package costs Rs 6000 per person for 3 days.",
    "pricing": "All TravelEase package prices are calculated per person.",
    "booking_notice": "Customers must submit booking enquiries at least 48 hours before travel.",
    "customer_name": "Customer name is required to save a booking enquiry.",
    "destination": "Customer must select Goa, Kerala, Manali or Jaipur.",
    "travel_date": "Customer must provide the intended travel date.",
    "travellers": "Customer must provide the number of travellers.",
    "supported_destinations": "TravelEase currently offers Goa, Kerala, Manali and Jaipur packages.",
    "availability": "Package availability must be verified by the TravelEase travel team.",
    "confirmation": "Saving a booking enquiry does not confirm the booking.",
    "pending_status": "New booking enquiries remain pending until travel-team verification.",
    "price_tool": "Use get_package_price to retrieve the actual package price.",
    "notice_tool": "Use check_booking_notice to verify the 48-hour advance booking policy.",
    "booking_tool": "Use log_booking_enquiry to save a complete booking enquiry.",
    "unknown_policy": "If the requested information is unavailable, ask the customer to contact the TravelEase travel team.",
}

os.makedirs("data", exist_ok=True)
chroma_client = chromadb.PersistentClient(path="data/chroma")
travel_faq = chroma_client.get_or_create_collection(
    name="travelease_knowledge",
    metadata={"hnsw:space": "cosine"},
)
travel_faq.upsert(
    ids=list(TRAVEL_FAQS.keys()),
    documents=list(TRAVEL_FAQS.values()),
)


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
            "Booking notice is less than 48 hours or the travel date is not in the future. "
            "Booking cannot proceed under the stated policy.",
        )

    return (
        True,
        f"Booking notice requirement is satisfied. There are {days_left} calendar days until travel. "
        "Final availability still needs travel-team verification.",
    )


@tool
def get_package_price(destination: str) -> str:
    """Get the actual per-person holiday package price and duration for Goa, Kerala, Manali or Jaipur."""
    package = PACKAGES.get(destination.lower().strip())
    if not package:
        return "Destination not available. Please choose Goa, Kerala, Manali or Jaipur."
    return (
        f"{destination.title()} package: "
        f"{package['days']} days, "
        f"Rs {package['price']} per person."
    )


@tool
def check_booking_notice(travel_date: str) -> str:
    """Check whether a customer's travel date (YYYY-MM-DD) satisfies TravelEase's 48-hour advance booking policy."""
    _, message = check_notice(travel_date)
    return message


@tool
def search_travel_faq(question: str) -> str:
    """Search the TravelEase knowledge base for packages, pricing, booking policies, destinations, and availability."""
    results = travel_faq.query(query_texts=[question], n_results=3)
    documents = results["documents"][0]
    distances = results["distances"][0]

    if not documents:
        return "No relevant information found in the TravelEase knowledge base."
    if distances[0] > 0.65:
        return "No reliable information found. Please contact the TravelEase travel team."

    return "Relevant TravelEase information:\n" + "\n".join(documents)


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
