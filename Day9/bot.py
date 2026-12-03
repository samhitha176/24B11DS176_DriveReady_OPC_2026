import asyncio
import logging
import os
import uuid

from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    handlers=[
        logging.FileHandler("team.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logging.getLogger("httpx").setLevel(logging.WARNING)

from team import graph  # noqa: E402

log = logging.getLogger("team")


def run_team(payload: dict, thread_id: str) -> dict:
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 15,
    }
    return graph.invoke(payload, config)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Hi! I'm the TravelEase assistant. Ask about packages, FAQs, "
        "or submit a Goa, Kerala, Manali, or Jaipur booking."
    )


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        f"Your chat id is {update.effective_chat.id}"
    )


def require_owner_chat_id() -> int:
    value = os.environ.get("OWNER_CHAT_ID", "").strip()
    if not value:
        raise RuntimeError(
            "OWNER_CHAT_ID is missing. Put 0 in .env, run the bot, "
            "send /myid from the owner's phone, then update .env."
        )
    try:
        chat_id = int(value)
    except ValueError as exc:
        raise RuntimeError("OWNER_CHAT_ID must contain a numeric Telegram chat ID.") from exc
    if chat_id == 0:
        raise RuntimeError(
            "OWNER_CHAT_ID is still 0. Send /myid from the owner's phone "
            "and replace it in .env."
        )
    return chat_id


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    owner_chat_id = require_owner_chat_id()
    text = update.message.text.strip()

    if text.lower().startswith("owner:"):
        text = text[6:].strip()

    if chat_id == owner_chat_id:
        text = "Owner: " + text

    thread_id = str(uuid.uuid4())
    log.info(
        "telegram: new request from %s",
        "owner" if chat_id == owner_chat_id else "customer",
    )

    try:
        result = await asyncio.to_thread(
            run_team,
            {"message": text, "done": []},
            thread_id,
        )
    except GraphRecursionError:
        await update.message.reply_text(
            "Sorry, that took longer than expected. Our travel team will reply personally."
        )
        return
    except Exception:
        log.exception("team error")
        await update.message.reply_text(
            "Sorry, something went wrong. Please try again in a minute."
        )
        return

    if "__interrupt__" in result:
        booking = result["__interrupt__"][0].value["booking"]
        pending[thread_id] = chat_id
        buttons = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "Approve",
                        callback_data=f"yes|{thread_id}",
                    ),
                    InlineKeyboardButton(
                        "Decline",
                        callback_data=f"no|{thread_id}",
                    ),
                ]
            ]
        )
        await context.bot.send_message(
            owner_chat_id,
            "New TravelEase booking:\n"
            f"{booking['customer_name']} · {booking['destination']} · "
            f"{booking['travel_date']} · {booking['travellers']} traveller(s) · "
            f"Rs {booking['total_price']}",
            reply_markup=buttons,
        )

    await update.message.reply_text(
        result.get("reply", "Thanks! Our travel team will get back to you.")
    )


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    owner_chat_id = require_owner_chat_id()
    if query.from_user.id != owner_chat_id:
        return

    answer, thread_id = query.data.split("|", 1)
    customer_chat_id = pending.get(thread_id)
    if customer_chat_id is None:
        await query.edit_message_text("This booking was already handled.")
        return

    try:
        result = await asyncio.to_thread(
            run_team,
            Command(resume=answer),
            thread_id,
        )
    except GraphRecursionError:
        await query.edit_message_text(
            query.message.text + "\nCould not complete: processing took too long."
        )
        await context.bot.send_message(
            customer_chat_id,
            "Sorry, that took longer than expected. Our travel team will reply personally.",
        )
        return
    except Exception:
        log.exception("team resume error")
        await query.edit_message_text(
            query.message.text + "\nCould not complete due to a system error."
        )
        await context.bot.send_message(
            customer_chat_id,
            "Sorry, something went wrong. Please try again.",
        )
        return

    pending.pop(thread_id, None)
    status = "Approved" if answer == "yes" else "Declined"
    await query.edit_message_text(query.message.text + f"\n{status}")
    await context.bot.send_message(
        customer_chat_id,
        result.get("reply", "Our travel team will contact you shortly."),
    )


pending: dict[str, int] = {}


def main() -> None:
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing from .env.")

    application = Application.builder().token(bot_token).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("myid", myid))
    application.add_handler(CallbackQueryHandler(on_button))
    application.add_handler(
        MessageHandler(filters.TEXT & filters.Regex(r"^(?!/)"), on_message)
    )
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
