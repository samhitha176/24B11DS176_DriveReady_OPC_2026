import json
import logging
from typing import Literal
from typing_extensions import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from agents import decline, marketing, operations, owner_approval, sales
from tools import llm

log = logging.getLogger("team")


class TeamState(TypedDict, total=False):
    message: str      # written by: app               read by: supervisor, sales, marketing
    reply: str        # written by: each agent        read by: app (sent to user)
    booking: dict     # written by: sales ONLY        read by: owner_approval, operations
    approved: bool    # written by: owner_approval    read by: supervisor, after_approval
    invoice: str      # written by: operations ONLY   read by: app
    post: str         # written by: marketing ONLY    read by: owner / app
    done: list        # written by: each worker       read by: supervisor
    next: str         # written by: supervisor ONLY   read by: routing edge


class Decision(BaseModel):
    next: Literal["marketing", "sales", "operations", "FINISH"]
    reason: str = Field(description="One short reason")


SUPERVISOR_PROMPT = """You manage the TravelEase AI team. Choose who works next.
- marketing: the OWNER asks for a post, offer, or promotion text (messages starting with "Owner:").
- sales: a CUSTOMER asks a question or wants to book a trip (only if "sales" is not already in done).
- operations: a complete valid booking exists (has_booking is true) and hasn't been processed yet.
- FINISH: the request has been fully handled.
Each worker acts at most once per request."""

decider = llm.with_structured_output(Decision)


def supervisor(state: TeamState) -> dict:
    """Coordinate the TravelEase team using deterministic code rules first, then LLM judgement."""
    done = state.get("done", [])
    if "approved" in state:
        nxt, why = "FINISH", "booking handled"
    elif "marketing" in done:
        nxt, why = "FINISH", "post drafted"
    elif "sales" in done and not state.get("booking"):
        nxt, why = "FINISH", "customer answered"
    else:
        summary = {
            "message": state["message"],
            "done": done,
            "has_booking": "booking" in state,
        }
        d = decider.invoke([("system", SUPERVISOR_PROMPT), ("human", json.dumps(summary))])
        nxt, why = d.next, d.reason

    log.info("supervisor -> %s (%s)", nxt, why)
    return {"next": nxt}


def route(state: TeamState) -> str:
    return state["next"]


def after_approval(state: TeamState) -> str:
    return "operations" if state["approved"] else "decline"


builder = StateGraph(TeamState)
for name, fn in [
    ("supervisor", supervisor),
    ("sales", sales),
    ("marketing", marketing),
    ("owner_approval", owner_approval),
    ("operations", operations),
    ("decline", decline),
]:
    builder.add_node(name, fn)

builder.add_edge(START, "supervisor")
builder.add_conditional_edges(
    "supervisor",
    route,
    {
        "sales": "sales",
        "marketing": "marketing",
        "operations": "owner_approval",  # operations ALWAYS goes through owner approval
        "FINISH": END,
    },
)
builder.add_conditional_edges(
    "owner_approval",
    after_approval,
    {"operations": "operations", "decline": "decline"},
)
for name in ["sales", "marketing", "operations", "decline"]:
    builder.add_edge(name, "supervisor")  # every worker reports back to supervisor

graph = builder.compile(checkpointer=InMemorySaver())
