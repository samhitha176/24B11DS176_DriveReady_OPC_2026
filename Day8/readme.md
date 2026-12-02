# TravelEase — Day 8: An AI Workforce with a Supervisor

Multi-agent AI workforce for **TravelEase**, coordinating **Marketing**, **Sales & Support**, and **Operations** under a **Supervisor** with LangGraph human-in-the-loop approval, recursion limits, ChromaDB RAG, and file logging.

## Project Structure

```text
TravelEase/
├── app.py              # CLI runner, logging setup, interrupt resume, recursion guard
├── team.py             # TeamState contract, supervisor (rules + LLM), full graph
├── agents.py           # marketing, sales, owner_approval, operations, decline
├── tools.py            # ChatGroq LLM, PACKAGES, ChromaDB FAQ RAG, 48h notice, save_booking
├── requirements.txt    # Project dependencies
├── .env                # GROQ_API_KEY (never committed)
├── .gitignore          # Excludes .env, .venv/, __pycache__/, data/chroma/, credentials.json, team.log
├── team.log            # Runtime audit log (excluded from Git)
└── data/
    ├── bookings.csv    # Owner-approved booking enquiries
    └── chroma/         # Persistent ChromaDB vector store
```

## Role Cards

| | Marketing | Sales & Support | Operations |
|---|---|---|---|
| **Job** | Draft short, warm promotional posts for the owner | Answer FAQs, check prices & 48h notice, collect complete booking enquiries | Save owner-approved enquiries and generate invoices |
| **Tools** | None (drafting only) | `get_package_price`, `check_booking_notice`, `search_travel_faq` | `save_booking` |
| **Reads** | `message` | `message` | `booking` |
| **Writes** | `post`, `reply`, `done` | `reply`, `booking`, `done` | `invoice`, `reply`, `done` |
| **Needs approval?** | Yes, before publishing externally | Only via owner approval before saving | Yes, always gated by `owner_approval` |
| **Never** | Invent prices/discounts or publish directly | Confirm bookings, invent availability, or save enquiries | Change booking details or chat beyond confirmation/invoice |

## Shared-State Contract (`TeamState`)

| Key | Written by | Read by |
|---|---|---|
| `message` | `app.py` | `supervisor`, `sales`, `marketing` |
| `reply` | `sales`, `marketing`, `operations`, `decline` | `app.py` |
| `booking` | `sales` **ONLY** | `owner_approval`, `operations`, `supervisor` |
| `approved` | `owner_approval` **ONLY** | `supervisor`, `after_approval` |
| `invoice` | `operations` **ONLY** | `app.py` |
| `post` | `marketing` **ONLY** | owner / `app.py` |
| `done` | each worker appends its name | `supervisor` |
| `next` | `supervisor` **ONLY** | routing edge |

## Supervisor Architecture

```text
START -> supervisor
           ├── "marketing"  -> marketing  -> supervisor
           ├── "sales"      -> sales      -> supervisor
           ├── "operations" -> owner_approval -> (yes -> operations | no -> decline) -> supervisor
           └── "FINISH"     -> END
```

- **Code rules first:** `supervisor` immediately returns `FINISH` when `"approved" in state`, `"marketing" in done`, or `"sales" in done and not state.get("booking")`.
- **Model judgement second:** When no deterministic rule applies, `ChatGroq` structured output picks from `Literal["marketing", "sales", "operations", "FINISH"]` with a short `reason` logged to `team.log`.

## Break It on Purpose (Recursion Limit Experiment)

Removing the deterministic code rules from `supervisor` and setting `recursion_limit=6` on a booking request causes the LLM supervisor to keep routing back into workers without terminating cleanly:
- LangGraph hits step 6 and raises `GraphRecursionError`.
- `team.log` records repeated `supervisor -> ...` transitions instead of a clean `FINISH` after `approved` is set.
- `app.py` catches `GraphRecursionError` and replies politely (`"Sorry, that took longer than expected. Our travel team will reply personally."`).

## Day 9 Prep

- Telegram account + bot token (front door for TravelEase customers).
- Dedicated Gmail account with 2-Step Verification and App Password + Google Sheets service account credentials for live integrations.
