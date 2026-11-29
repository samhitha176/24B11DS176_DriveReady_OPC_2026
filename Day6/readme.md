# TravelEase AI – Day 6: Workflows, Planning & LangGraph

## 📌 Overview

Day 6 focuses on building a structured AI workflow using **LangGraph** for the TravelEase AI Travel Agent.

Instead of handling every customer message through a single agent, TravelEase uses an intent classifier to identify the customer's requirement and route the message to the appropriate agent or handler.

This implementation builds on the tools and knowledge base developed in Day 5.

## 🎯 Objectives

- Understand workflows and AI agents.
- Implement intent classification using structured output.
- Define shared workflow state using `TypedDict`.
- Create focused FAQ and Booking agents.
- Build a multi-branch workflow using LangGraph.
- Implement conditional routing.
- Visualize the workflow graph.
- Test each execution path using streaming.

## 🛠️ Tech Stack

- Python
- LangChain
- LangGraph
- Groq LLM
- Pydantic
- ChromaDB
- Google Sheets

## 🏗️ Workflow Architecture

```text
              Customer Message
                     |
                     v
              Intent Classifier
                     |
                     v
              Conditional Router
                     |
          +----------+----------+
          |          |          |
          v          v          v
        FAQ       Booking      Other
        Agent      Agent      Handler
          |          |          |
          v          v          v
         END        END        END
```

## ⚙️ Workflow Components

### 1. TravelState

A shared state structure used to maintain information throughout the workflow.

Fields:

- `message` – Customer's input.
- `intent` – Classified customer intent.
- `reply` – Final response.

### 2. Intent Classifier

Uses the Groq LLM with Pydantic structured output to classify incoming messages into three categories.

| Intent    | Purpose                                                         |
| --------- | --------------------------------------------------------------- |
| `booking` | Customer wants to make a travel booking enquiry.                |
| `faq`     | Customer asks about packages, prices, destinations or policies. |
| `other`   | Greetings or unrelated messages.                                |

### 3. FAQ Agent

Handles travel-related questions.

Tools:

- `search_travel_faq`
- `get_package_price`
- `check_booking_notice`

It retrieves relevant information from the existing TravelEase knowledge base and provides responses without inventing unavailable information.

### 4. Booking Agent

Handles customer booking enquiries.

Tools:

- `get_package_price`
- `check_booking_notice`
- `log_booking_enquiry`

It collects the required booking details:

1. Customer name
2. Destination
3. Travel date
4. Number of travellers

It checks the booking notice requirement and saves an enquiry only when the required details and conditions are satisfied.

**Note:** A saved enquiry is not a confirmed booking. It remains pending travel-team verification.

### 5. Other Handler

Handles greetings and messages that do not belong to the booking or FAQ categories.

### 6. Conditional Routing

The router checks the classified intent and directs the message to the correct workflow node.

```python
def route_by_intent(state):
    return state["intent"]
```

### 7. Graph Compilation

The workflow is created using LangGraph's `StateGraph`.

Main components:

- `START`
- `classify`
- `faq`
- `booking`
- `other`
- `END`

The graph is compiled using:

```python
travel_graph = builder.compile()
```

## 🔄 Execution Flow

1. Customer sends a message.
2. Intent classifier identifies the message category.
3. Conditional router selects the appropriate branch.
4. FAQ Agent, Booking Agent or Other Handler processes the request.
5. The selected node generates a response.
6. Workflow reaches the END node.

## 🧪 Test Cases

| Test | Customer Input                          | Expected Route     |
| ---- | --------------------------------------- | ------------------ |
| 1    | What is the price of a Kerala package?  | classify → faq     |
| 2    | I want to book a Goa trip for 2 people. | classify → booking |
| 3    | Hi, how are you?                        | classify → other   |

### Complete Booking Test

Example input:

```text
Hi, my name is Samhitha.
I want to visit Goa on 2026-12-20
with 2 travellers. Please save my enquiry.
```

Expected behaviour:

- Identify the booking intent.
- Check package price.
- Validate the booking notice requirement.
- Save the enquiry if all conditions are satisfied.
- Return the enquiry status without claiming booking confirmation.

## 📡 Streaming Execution

LangGraph streaming is used to observe individual node updates during workflow execution.

```python
for update in travel_graph.stream(
    initial_state,
    stream_mode="updates"
):
    print(update)
```

This helps understand which node is executing and how the workflow progresses.

## 🚀 Key Learnings

- Difference between workflows and autonomous agents.
- Intent classification using structured LLM output.
- Defining shared state using `TypedDict`.
- Creating nodes and edges in LangGraph.
- Implementing conditional routing.
- Building workflows with multiple focused agents.
- Visualizing and streaming graph execution.

## ✅ Day 6 Outcome

Successfully designed a multi-branch LangGraph workflow for TravelEase AI that routes customer messages to specialized FAQ and Booking agents or a general response handler.

This makes the travel assistant more modular, organized and easier to extend with additional agents and workflow branches in future implementations.

