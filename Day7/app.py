import uuid
from langgraph.types import Command
from graph import graph


def main() -> None:
    print("TravelEase Approval Assistant ready. Type 'quit' to exit.")
    while True:
        msg = input("\nCustomer (or 'quit'): ").strip()
        if msg.lower() == "quit":
            break
        if not msg:
            continue

        config = {"configurable": {"thread_id": str(uuid.uuid4())}}
        try:
            result = graph.invoke({"message": msg}, config)
            if "__interrupt__" in result:
                b = result["__interrupt__"][0].value["booking"]
                print(
                    f"OWNER, approve? {b['customer_name']} · {b['destination']} · "
                    f"{b['travel_date']} · {b['travellers']} travellers · Rs {b['total_price']}"
                )
                answer = input("yes / no: ")
                result = graph.invoke(Command(resume=answer), config)
            print("Bot:", result["reply"])
        except Exception as e:
            print(
                "Bot: Sorry, I couldn't read that booking enquiry. "
                "Please send your name, destination (Goa, Kerala, Manali, or Jaipur), "
                "travel date (YYYY-MM-DD), and number of travellers."
            )
            print("   (error:", e, ")")


if __name__ == "__main__":
    main()
