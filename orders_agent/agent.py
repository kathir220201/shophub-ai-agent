
import os
import uuid
import json
import httpx

from google.protobuf.json_format import MessageToDict

from shared.security import (
    detect_prompt_injection,
    verify_approval_proof,
)

from a2a.types import (
    AgentCard,
    AgentSkill,
    AgentCapabilities,
    AgentInterface,
    Message,
    Part,
    Role,
    Task,
    TaskStatus,
    TaskStatusUpdateEvent,
    TaskState,
)

from orders_agent.tools import (
    list_orders,
    lookup_order,
    refund_order,
    cancel_order,
)


STORE_API_URL = os.getenv(
    "STORE_API_URL",
    "http://127.0.0.1:8001"
)

ORDERS_AGENT_PUBLIC_URL = os.getenv(
    "ORDERS_AGENT_PUBLIC_URL",
    "http://127.0.0.1:8002"
)


# --------------------------------------------------
# AGENT CARD
# --------------------------------------------------

def create_orders_agent_card() -> AgentCard:

    skills = [
        AgentSkill(
            id="list_orders",
            name="List Orders",
            description="Retrieve authenticated merchant orders.",
            tags=["orders", "listing"],
            examples=["Show my recent orders"],
        ),
        AgentSkill(
            id="lookup_order",
            name="Lookup Order",
            description="Retrieve a specific merchant order.",
            tags=["orders", "lookup"],
            examples=["Find order 1001"],
        ),
        AgentSkill(
            id="refund_order",
            name="Refund Order",
            description="Execute an approved refund.",
            tags=["orders", "refund"],
            examples=["Refund order 1001 after approval"],
        ),
        AgentSkill(
            id="cancel_order",
            name="Cancel Order",
            description="Execute an approved cancellation.",
            tags=["orders", "cancellation"],
            examples=["Cancel order 1001 after approval"],
        ),
    ]

    return AgentCard(
        name="ShopHub Orders Agent",
        description="Merchant-scoped order management agent.",
        supported_interfaces=[
            AgentInterface(
                url=ORDERS_AGENT_PUBLIC_URL,
                protocol_binding="JSONRPC",
                protocol_version="1.0",
            )
        ],
        version="1.0.0",
        capabilities=AgentCapabilities(
            streaming=False,
            push_notifications=False,
        ),
        default_input_modes=["text"],
        default_output_modes=["text"],
        skills=skills,
    )


# --------------------------------------------------
# VERIFY MERCHANT IDENTITY
# --------------------------------------------------

async def get_authenticated_merchant_id(token: str) -> str:

    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with httpx.AsyncClient(timeout=10.0) as client:

        response = await client.get(
            f"{STORE_API_URL}/auth/me",
            headers=headers,
        )

        response.raise_for_status()

        data = response.json()

        merchant_id = data.get("merchant", {}).get("id")

        if not merchant_id:
            raise ValueError("Merchant identity could not be verified.")

        return merchant_id


# --------------------------------------------------
# ORDERS AGENT EXECUTOR
# --------------------------------------------------

class OrdersAgentExecutor:

    async def execute(self, context, event_queue):

        task_id = context.task_id or str(uuid.uuid4())
        context_id = context.context_id or str(uuid.uuid4())

        initial_task = Task(
            id=task_id,
            context_id=context_id,
            status=TaskStatus(
                state=TaskState.TASK_STATE_WORKING
            ),
        )

        await event_queue.enqueue_event(initial_task)

        try:

            user_input = context.get_user_input()
            metadata = {}

            if context.message and context.message.metadata:
                metadata = MessageToDict(context.message.metadata)

            token = metadata.get("merchant_token")
            approval_proof = metadata.get("approval_proof")

            if not token:
                raise ValueError("Merchant authentication token missing.")

            request = json.loads(user_input)

            if detect_prompt_injection(user_input):
                raise ValueError("Suspicious instructions detected.")

            action = request.get("action")
            order_id = request.get("order_id")
            status = request.get("status")

            if action not in [
                "list_orders",
                "lookup_order",
                "refund_order",
                "cancel_order",
            ]:
                raise ValueError("Unsupported order action.")

            if action in [
                "lookup_order",
                "refund_order",
                "cancel_order",
            ] and not order_id:
                raise ValueError("Order ID is required.")

            # Verify the merchant directly with the Store API.
            merchant_id = await get_authenticated_merchant_id(token)

            # Refund and cancellation require a valid signed proof.
            if action in ["refund_order", "cancel_order"]:

                if not approval_proof:
                    raise ValueError("Human approval proof is required.")

                valid_proof = verify_approval_proof(
                    proof=approval_proof,
                    merchant_id=merchant_id,
                    action=action,
                    order_id=str(order_id),
                )

                if not valid_proof:
                    raise ValueError("Invalid or expired approval proof.")

            # Execute the requested operation.
            if action == "list_orders":

                result = await list_orders(token, status)

            elif action == "lookup_order":

                result = await lookup_order(token, str(order_id))

            elif action == "refund_order":

                result = await refund_order(
                    token,
                    str(order_id),
                    approval_proof
                )

            elif action == "cancel_order":

                result = await cancel_order(token, str(order_id))

            response_text = json.dumps(result, default=str)

            response_message = Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_AGENT,
                parts=[Part(text=response_text)],
            )

            status_event = TaskStatusUpdateEvent(
                task_id=task_id,
                context_id=context_id,
                status=TaskStatus(
                    state=TaskState.TASK_STATE_COMPLETED,
                    message=response_message,
                ),
            )

        except Exception:

            # Do not expose internal exceptions or credentials.
            response_message = Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_AGENT,
                parts=[
                    Part(text="Order operation failed or authorization was rejected.")
                ],
            )

            status_event = TaskStatusUpdateEvent(
                task_id=task_id,
                context_id=context_id,
                status=TaskStatus(
                    state=TaskState.TASK_STATE_FAILED,
                    message=response_message,
                ),
            )

        await event_queue.enqueue_event(status_event)
