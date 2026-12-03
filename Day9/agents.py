import logging
import os
from datetime import datetime
from typing import Literal, Optional

from langchain.agents import create_agent
from langgraph.types import interrupt
from pydantic import BaseModel, Field, ValidationError, field_validator

from tools import (
    PACKAGES,
    check_booking_notice,
    check_notice,
    get_package_price,
    llm,
    save_booking,
    search_travel_faq,
    send_invoice,
)

log = logging.getLogger("team")


class BookingEnquiry(BaseModel):
    """Validated TravelEase booking enquiry passed from Sales & Support to Operations."""

    customer_name: str = Field(
        min_length=1,
        description="Customer's name explicitly stated in the message",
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
    customer_email: Optional[str] = Field(
        default=None,
        description="Customer email address explicitly stated in the message, or null",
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

    @field_validator("customer_email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if "@" not in cleaned or "." not in cleaned.rsplit("@", 1)[-1]:
            raise ValueError("Customer email must be a valid email address.")
        return cleaned


class BookingCheck(BaseModel):
    """Checks whether a customer message contains a complete, valid booking enquiry."""

    complete: bool = Field(
        description=(
            "True ONLY if customer_name, destination (Goa/Kerala/Manali/Jaipur), "
            "travel_date (YYYY-MM-DD), and travellers (>=1) are ALL explicitly given"
        )
    )
    booking: Optional[BookingEnquiry] = Field(
        default=None,
        description="Fill only when complete is True; otherwise None",
    )


SALES_PROMPT = """You are Sales & Support for TravelEase travel agency.
Use get_package_price, check_booking_notice, and search_travel_faq; never invent prices or availability.
Supported destinations: Goa, Kerala, Manali, Jaipur.
If information is unavailable (such as other destinations, hotels, or flights), say: "I'll check with our travel team."
If the customer wants to book, verify they gave customer name, destination, travel date (YYYY-MM-DD), and number of travellers; ask for anything missing.
Also check the 48-hour advance booking rule when a date is provided.
If the customer explicitly provides an email address, include it as customer_email; otherwise leave it null.
When all details are complete and valid, tell them the total price (price per person x travellers) and that the owner will confirm it shortly. Keep replies under 80 words."""

CHECK_SYSTEM = (
    "Check whether the customer's message includes ALL four required TravelEase booking details "
    "explicitly stated: customer_name, destination (strictly Goa, Kerala, Manali, or Jaipur), "
    "travel_date (YYYY-MM-DD), and travellers (integer >= 1). "
    "Never invent or guess missing values. If any detail is missing or unsupported, set complete=False and booking=None."
    " If the customer explicitly provides an email address, include it in customer_email; otherwise set it to null."
)

MARKETING_PROMPT = """You write short, warm Instagram/social media posts for TravelEase travel agency.
Packages: Goa (3 days, Rs 5000/person), Kerala (4 days, Rs 8000/person), Manali (5 days, Rs 12000/person), Jaipur (3 days, Rs 6000/person).
Keep posts under 45 words. Never invent prices, discounts, or offers the owner did not mention."""

sales_agent = create_agent(
    model=llm,
    tools=[get_package_price, check_booking_notice, search_travel_faq],
    system_prompt=SALES_PROMPT,
)
checker = llm.with_structured_output(BookingCheck)


def sales(state: dict) -> dict:
    """Sales & Support: answer questions via tools and prepare a validated booking draft if complete."""
    result = sales_agent.invoke({"messages": [{"role": "user", "content": state["message"]}]})
    update: dict = {
        "reply": result["messages"][-1].content,
        "done": state.get("done", []) + ["sales"],
    }

    try:
        check = checker.invoke([("system", CHECK_SYSTEM), ("human", state["message"])])
        if check.complete and check.booking:
            ok, _ = check_notice(check.booking.travel_date)
            if ok:
                pkg = PACKAGES[check.booking.destination.lower()]
                b = check.booking.model_dump()
                b["days"] = pkg["days"]
                b["price_per_person"] = pkg["price"]
                b["total_price"] = pkg["price"] * b["travellers"]
                b["status"] = "Approved by owner"
                update["booking"] = b
    except (ValidationError, Exception) as exc:
        log.warning("sales: booking check skipped (%s)", exc)

    log.info("sales: booking=%s", update.get("booking"))
    return update


def marketing(state: dict) -> dict:
    """Marketing: draft promotional social media posts for the owner to review."""
    post = llm.invoke(
        [
            ("system", MARKETING_PROMPT),
            ("human", state["message"]),
        ]
    ).content
    log.info("marketing: draft post written")
    return {
        "post": post,
        "reply": "Draft post for you to review:\n" + post,
        "done": state.get("done", []) + ["marketing"],
    }


def owner_approval(state: dict) -> dict:
    """Pause the graph and ask the owner to approve or decline the booking enquiry."""
    decision = interrupt(
        {
            "question": "Approve this booking enquiry?",
            "booking": state["booking"],
        }
    )
    approved = str(decision).strip().lower() in ("yes", "y")
    log.info("owner_approval: approved=%s", approved)
    return {"approved": approved}


def operations(state: dict) -> dict:
    """Operations: save the owner-approved booking enquiry and generate an invoice."""
    b = state["booking"]
    save_booking(b)
    invoice = (
        f"INVOICE · TravelEase\n"
        f"{b['customer_name']} · {b['destination']} ({b['days']} days) · "
        f"{b['travellers']} traveller(s) · travel {b['travel_date']}\n"
        f"Total: Rs {b['total_price']}"
    )
    recipient_email = b.get("customer_email") or os.environ.get("OWNER_EMAIL", "").strip()
    if recipient_email:
        send_invoice(
            recipient_email,
            f"Invoice: {b['customer_name']} · Rs {b['total_price']}",
            invoice,
        )
    else:
        log.warning("operations: no customer email or OWNER_EMAIL configured; invoice email skipped")
    log.info("operations: saved and invoiced Rs %s", b["total_price"])
    return {
        "invoice": invoice,
        "reply": f"Confirmed, {b['customer_name']}!\n{invoice}",
        "done": state.get("done", []) + ["operations"],
    }


def decline(state: dict) -> dict:
    """Reply politely when the owner declines a booking enquiry."""
    log.info("decline: owner said no")
    return {
        "reply": (
            "Sorry, we can't confirm this booking enquiry right now. "
            "Our travel team will contact you shortly."
        )
    }
