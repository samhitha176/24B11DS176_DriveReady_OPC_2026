from datetime import datetime
from typing import Literal
from typing_extensions import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field, field_validator

from tools import PACKAGES, check_notice, llm, save_booking


class BookingEnquiry(BaseModel):
    """A validated TravelEase booking enquiry handed off from Sales & Support to Operations."""

    customer_name: str = Field(
        min_length=1,
        description="Customer's full or first name explicitly stated in the message",
    )
    destination: Literal["Goa", "Kerala", "Manali", "Jaipur"] = Field(
        description="Selected holiday destination (Goa, Kerala, Manali, or Jaipur)"
    )
    travel_date: str = Field(
        description="Travel date in YYYY-MM-DD format explicitly stated in the message"
    )
    travellers: int = Field(
        ge=1,
        description="Number of people travelling; must be at least 1",
    )

    @field_validator("customer_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned or cleaned.lower() in {"unknown", "none", "n/a", "customer"}:
            raise ValueError("Customer name must be explicitly provided.")
        return cleaned

    @field_validator("travel_date")
    @classmethod
    def validate_date_format(cls, v: str) -> str:
        cleaned = v.strip()
        datetime.strptime(cleaned, "%Y-%m-%d")
        return cleaned


class TravelState(TypedDict, total=False):
    message: str
    booking: dict
    approved: bool
    reply: str


EXTRACT_SYSTEM = (
    "Extract a TravelEase booking enquiry from the customer's message. "
    "Only use details explicitly stated by the customer. "
    "Never invent or guess a missing name, destination, travel date, or number of travellers. "
    "Supported destinations are strictly: Goa, Kerala, Manali, Jaipur."
)

extractor = llm.with_structured_output(BookingEnquiry)


def sales(state: TravelState) -> dict:
    """Sales & Support: extract, validate, check 48-hour notice, and price the draft booking."""
    enquiry = extractor.invoke(
        [
            ("system", EXTRACT_SYSTEM),
            ("human", state["message"]),
        ]
    )

    ok, notice_msg = check_notice(enquiry.travel_date)
    if not ok:
        raise ValueError(notice_msg)

    package = PACKAGES[enquiry.destination.lower()]
    price_per_person = package["price"]
    total_price = price_per_person * enquiry.travellers

    return {
        "booking": {
            **enquiry.model_dump(),
            "price_per_person": price_per_person,
            "total_price": total_price,
            "status": "Approved by owner",
        }
    }


def owner_approval(state: TravelState) -> dict:
    """Pause the graph and ask the owner to approve or decline the draft booking."""
    decision = interrupt(
        {
            "question": "Approve this booking enquiry?",
            "booking": state["booking"],
        }
    )
    return {"approved": str(decision).strip().lower() in ("yes", "y")}


def operations(state: TravelState) -> dict:
    """Operations: save the booking enquiry only after owner approval."""
    b = state["booking"]
    save_booking(b)
    return {
        "reply": (
            f"Confirmed, {b['customer_name']}! {b['destination']} package for "
            f"{b['travellers']} traveller(s) on {b['travel_date']}, Rs {b['total_price']}."
        )
    }


def decline(state: TravelState) -> dict:
    """Reply politely when the owner declines the booking enquiry."""
    return {
        "reply": (
            "Sorry, we can't confirm this booking enquiry right now. "
            "Our travel team will contact you shortly."
        )
    }


def after_approval(state: TravelState) -> str:
    return "operations" if state["approved"] else "decline"


builder = StateGraph(TravelState)
builder.add_node("sales", sales)
builder.add_node("owner_approval", owner_approval)
builder.add_node("operations", operations)
builder.add_node("decline", decline)

builder.add_edge(START, "sales")
builder.add_edge("sales", "owner_approval")
builder.add_conditional_edges(
    "owner_approval",
    after_approval,
    {"operations": "operations", "decline": "decline"},
)
builder.add_edge("operations", END)
builder.add_edge("decline", END)

graph = builder.compile(checkpointer=InMemorySaver())
