# TravelEase — Day 7: VS Code, Hand-offs & Owner Approval

Multi-agent travel booking enquiry assistant for **TravelEase**, migrated from the Day 1–6 Colab notebook into a standalone VS Code Python project with LangGraph human-in-the-loop approval.

## Project Structure

```text
TravelEase/
├── app.py              # CLI runner (handles __interrupt__ & Command(resume=...))
├── graph.py            # TravelState, BookingEnquiry Pydantic hand-off, 4-node approval graph
├── tools.py            # ChatGroq LLM, PACKAGES, 48-hour check_notice, save_booking
├── requirements.txt    # Project dependencies
├── .env                # GROQ_API_KEY (never committed)
├── .gitignore          # Excludes .env, .venv/, __pycache__/, data/chroma/, credentials.json
└── data/
    └── bookings.csv    # Approved TravelEase booking enquiries
```

## Two-Role Split

- **Sales & Support (`sales` node):** Reads the customer's message, extracts and validates a structured `BookingEnquiry` (customer name, destination, `YYYY-MM-DD` travel date, travellers), verifies the 48-hour advance booking rule, and calculates package pricing.
- **Operations (`operations` node):** Saves only owner-approved booking enquiries to `data/bookings.csv` and sends the confirmation reply.

Between them sits **`owner_approval`**, which pauses execution with LangGraph's `interrupt()` and waits for the owner's `yes` / `no` decision (`Command(resume=...)`).

## Graph Flow

`START -> sales -> owner_approval -> (yes -> operations | no -> decline) -> END`

## Break It on Purpose (Experiment Explanation)

If `save_booking` is placed *before* `interrupt()` inside `owner_approval`:
1. On the first `graph.invoke(...)`, `owner_approval` runs from the top, **saves the booking before the owner has approved**, and then pauses at `interrupt()`.
2. When the owner resumes with `Command(resume="yes")` (or even `"no"`), LangGraph re-executes the interrupted node from its first line — so `save_booking` runs **a second time**, writing **2 rows** to `data/bookings.csv` (and even saving when declined!).
3. Therefore, side effects like `save_booking` must live in a separate `operations` node **after** the approval gate.

## Day 8 Prep (3 Roles)

1. **Marketing:** Promotes TravelEase holiday packages and drafts seasonal offers for owner review.
2. **Sales & Support:** Answers FAQs, checks pricing and the 48-hour notice policy, collects missing booking details, and prepares validated booking enquiries.
3. **Operations:** Logs owner-approved bookings and coordinates travel-team verification and confirmations.
