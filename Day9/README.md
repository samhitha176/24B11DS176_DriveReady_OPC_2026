# TravelEase — Day 8/9: AI Workforce with Telegram Integrations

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

## Day 9 Telegram Setup

Add these values to `.env`:

```text
TELEGRAM_BOT_TOKEN=<BotFather token>
OWNER_CHAT_ID=<owner Telegram chat ID>
SHEET_ID=<Google Sheet ID>
GMAIL_ADDRESS=<Gmail address>
GMAIL_APP_PASSWORD=<Gmail 16-character app password>
OWNER_EMAIL=<invoice recipient>
```

Place the Google service-account JSON as `credentials.json` in the project root.
Share the Sheet with the service account email and ensure the first row uses:

```text
customer_name | destination | travel_date | travellers | price_per_person | total_price | status
```

To obtain `OWNER_CHAT_ID` for the first time:

1. Set `OWNER_CHAT_ID=0` in `.env`.
2. Run `python bot.py`.
3. Send `/myid` from the owner's Telegram account.
4. Replace `OWNER_CHAT_ID` with the returned numeric ID and restart the bot.

Run the Telegram front door with:

```text
python bot.py
```

Approved bookings are written to Google Sheets. If Sheets or `credentials.json` is unavailable,
TravelEase logs the failure and falls back to `data/bookings.csv`.

If a customer explicitly includes an email address in the complete booking message, approved
invoices are sent to that address. Otherwise, the bot uses `OWNER_EMAIL` as the invoice recipient.
