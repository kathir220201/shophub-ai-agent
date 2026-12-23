
import os
import json
import uuid
import httpx


ORDERS_AGENT_URL = os.getenv(
    "ORDERS_AGENT_URL",
    "http://127.0.0.1:8002"
)


async def discover_orders_agent():
    """
    Discover Orders Agent capabilities using its Agent Card.
    """

    async with httpx.AsyncClient(timeout=15.0) as client:

        response = await client.get(
            f"{ORDERS_AGENT_URL}/.well-known/agent-card.json"
        )

        response.raise_for_status()

        return response.json()


async def send_a2a_message(
    action: str,
    merchant_token: str,
    order_id: str | None = None,
    status: str | None = None,
    approval_proof: str | None = None,
):
    """
    Send an order request through Google's A2A protocol.

    Merchant authentication and approval proof are forwarded
    through A2A message metadata.
    """

    # Discover the remote agent.
    agent_card = await discover_orders_agent()

    if not agent_card:
        raise RuntimeError("Orders Agent discovery failed.")

    # Prepare the order request.
    payload = {
        "action": action
    }

    if order_id is not None:
        payload["order_id"] = str(order_id)

    if status is not None:
        payload["status"] = status

    # Prepare A2A metadata.
    metadata = {
        "merchant_token": merchant_token
    }

    if approval_proof:
        metadata["approval_proof"] = approval_proof

    # Create A2A JSON-RPC message.
    request_body = {
        "jsonrpc": "2.0",
        "id": str(uuid.uuid4()),
        "method": "SendMessage",
        "params": {
            "message": {
                "messageId": str(uuid.uuid4()),
                "role": "ROLE_USER",
                "parts": [
                    {
                        "text": json.dumps(payload)
                    }
                ],
                "metadata": metadata,
            }
        },
    }

    # Send request to Orders Agent.
    async with httpx.AsyncClient(timeout=30.0) as client:

        response = await client.post(
            ORDERS_AGENT_URL,
            json=request_body,
            headers={
                "A2A-Version": "1.0"
            },
        )

        response.raise_for_status()

        result = response.json()

    if "error" in result:
        raise RuntimeError(
            f"A2A error: {result['error']}"
        )

    return result.get("result", {})
