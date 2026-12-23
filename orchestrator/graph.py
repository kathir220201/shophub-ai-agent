
import json
from typing import TypedDict, Any

from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from langchain_core.runnables import RunnableConfig

from orchestrator.a2a_client import send_a2a_message

from shared.security import (
    redact_pii,
    create_approval_proof,
)


# --------------------------------------------------
# 1. SHARED WORKFLOW STATE
# --------------------------------------------------

class AgentState(TypedDict, total=False):
    action: str
    order_id: str
    status: str
    merchant_id: str
    result: Any
    error: str
    approved: bool
    approval_proof: str


# --------------------------------------------------
# 2. VALIDATE REQUEST
# --------------------------------------------------

async def validate_request(
    state: AgentState,
    config: RunnableConfig,
):

    action = state.get("action")

    allowed_actions = [
        "list_orders",
        "lookup_order",
        "refund_order",
        "cancel_order",
    ]

    if action not in allowed_actions:
        return {"error": "Unsupported action."}

    if action in ["lookup_order", "refund_order", "cancel_order"]:
        if not state.get("order_id"):
            return {"error": "Order ID is required."}

    configurable = config.get("configurable", {})

    merchant_token = configurable.get("merchant_token")
    configured_merchant_id = configurable.get("merchant_id")
    state_merchant_id = state.get("merchant_id")

    if not merchant_token:
        return {"error": "Merchant authentication required."}

    if not configured_merchant_id or not state_merchant_id:
        return {"error": "Merchant identity verification required."}

    if configured_merchant_id != state_merchant_id:
        return {"error": "Merchant identity mismatch."}

    return {"error": ""}


# --------------------------------------------------
# 3. ROUTE AFTER VALIDATION
# --------------------------------------------------

def route_after_validation(state: AgentState):

    if state.get("error"):
        return END

    if state.get("action") in ["refund_order", "cancel_order"]:
        return "human_approval"

    return "execute_order"


# --------------------------------------------------
# 4. HUMAN APPROVAL NODE
# --------------------------------------------------

def human_approval(state: AgentState):

    decision = interrupt({
        "message": "Human approval required.",
        "action": state.get("action"),
        "order_id": state.get("order_id"),
        "merchant_id": state.get("merchant_id"),
        "question": "Do you approve this operation?"
    })

    approved = (
        decision.get("approved", False)
        if isinstance(decision, dict)
        else decision is True
    )

    # Never create an approval proof for a rejected operation.
    if not approved:
        return {
            "approved": False,
            "approval_proof": "",
        }

    # Create a signed proof only after approval.
    proof = create_approval_proof(
        merchant_id=state["merchant_id"],
        action=state["action"],
        order_id=state["order_id"],
    )

    return {
        "approved": True,
        "approval_proof": proof,
    }


# --------------------------------------------------
# 5. ROUTE AFTER APPROVAL
# --------------------------------------------------

def route_after_approval(state: AgentState):

    if (
        state.get("approved") is True
        and state.get("approval_proof")
    ):
        return "execute_order"

    return END


# --------------------------------------------------
# 6. EXECUTE ORDER THROUGH A2A
# --------------------------------------------------

async def execute_order(
    state: AgentState,
    config: RunnableConfig,
):

    configurable = config.get("configurable", {})

    merchant_token = configurable.get("merchant_token")
    configured_merchant_id = configurable.get("merchant_id")

    if not merchant_token or not configured_merchant_id:
        return {"error": "Merchant authentication required."}

    if state.get("merchant_id") != configured_merchant_id:
        return {"error": "Merchant identity mismatch."}

    action = state.get("action")

    # Refund and cancellation must have a signed approval proof.
    approval_proof = state.get("approval_proof", "")

    if action in ["refund_order", "cancel_order"]:

        if state.get("approved") is not True or not approval_proof:
            return {
                "error": "Verified human approval is required."
            }

    try:

        response = await send_a2a_message(
            action=action,
            merchant_token=merchant_token,
            order_id=state.get("order_id"),
            status=state.get("status"),
            approval_proof=approval_proof,
        )

        task = response.get("task", {})
        task_status = task.get("status", {})

        if task_status.get("state") != "TASK_STATE_COMPLETED":

            message = task_status.get("message", {})
            parts = message.get("parts", [])

            error_message = (
                parts[0].get("text", "Order operation failed.")
                if parts
                else "Order operation failed."
            )

            return {"error": error_message}

        parts = task_status.get("message", {}).get("parts", [])

        if not parts:
            return {
                "error": "Orders Agent returned an empty response."
            }

        response_text = parts[0].get("text", "{}")

        # Redact customer PII before returning the result.
        response_text = redact_pii(response_text)

        result = json.loads(response_text)

        return {
            "result": result,
            "error": "",
        }

    except Exception:

        return {
            "error": "Unable to complete the order operation."
        }


# --------------------------------------------------
# 7. BUILD LANGGRAPH WORKFLOW
# --------------------------------------------------

def build_graph(checkpointer=None):

    workflow = StateGraph(AgentState)

    workflow.add_node("validate_request", validate_request)
    workflow.add_node("human_approval", human_approval)
    workflow.add_node("execute_order", execute_order)

    workflow.add_edge(START, "validate_request")

    workflow.add_conditional_edges(
        "validate_request",
        route_after_validation,
        {
            "human_approval": "human_approval",
            "execute_order": "execute_order",
            END: END,
        },
    )

    workflow.add_conditional_edges(
        "human_approval",
        route_after_approval,
        {
            "execute_order": "execute_order",
            END: END,
        },
    )

    workflow.add_edge("execute_order", END)

    return workflow.compile(checkpointer=checkpointer)
