import logging
import uuid

from langgraph.errors import GraphRecursionError
from langgraph.types import Command

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    handlers=[
        logging.FileHandler("team.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

from team import graph  # noqa: E402


def main() -> None:
    print(
        "TravelEase Team Ready. Type a customer message, or start with 'Owner:' for owner requests. 'quit' to stop."
    )
    while True:
        msg = input("\n> ").strip()
        if msg.lower() == "quit":
            break
        if not msg:
            continue

        config = {
            "configurable": {"thread_id": str(uuid.uuid4())},
            "recursion_limit": 15,
        }
        try:
            result = graph.invoke({"message": msg, "done": []}, config)
            if "__interrupt__" in result:
                b = result["__interrupt__"][0].value["booking"]
                print(
                    f"OWNER, approve? {b['customer_name']} · {b['destination']} · "
                    f"{b['travel_date']} · {b['travellers']} travellers · Rs {b['total_price']}"
                )
                result = graph.invoke(Command(resume=input("yes / no: ")), config)
            print("Bot:", result["reply"])
        except GraphRecursionError:
            print(
                "Bot: Sorry, that took longer than expected. Our travel team will reply personally."
            )
        except Exception:
            logging.getLogger("team").exception("error")
            print("Bot: Sorry, something went wrong. Please try again.")


if __name__ == "__main__":
    main()
