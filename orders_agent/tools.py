
import os
import httpx


STORE_API_URL = os.getenv(
    "STORE_API_URL",
    "http://127.0.0.1:8001"
)


async def _request(
    method: str,
    endpoint: str,
    token: str,
    approval_proof: str = None,
    **kwargs
):
    """
    Common HTTP request helper.

    Forwards:
    - Merchant bearer token
    - Signed approval proof, when required
    """

    if not token:
        raise ValueError("Merchant authentication token is required.")

    headers = {
        "Authorization": f"Bearer {token}"
    }

    if approval_proof:
        headers["X-Approval-Proof"] = approval_proof

    async with httpx.AsyncClient(timeout=15.0) as client:

        response = await client.request(
            method,
            f"{STORE_API_URL}{endpoint}",
            headers=headers,
            **kwargs
        )

        response.raise_for_status()

        return response.json()


# --------------------------------------------------
# LIST ORDERS
# --------------------------------------------------

async def list_orders(token: str, status: str = None):

    params = {}

    if status:
        params["status"] = status

    return await _request(
        "GET",
        "/orders",
        token,
        params=params
    )


# --------------------------------------------------
# LOOKUP ORDER
# --------------------------------------------------

async def lookup_order(token: str, order_id: str):

    return await _request(
        "GET",
        "/orders/lookup",
        token,
        params={"id": order_id}
    )


# --------------------------------------------------
# REFUND ORDER
# --------------------------------------------------

async def refund_order(
    token: str,
    order_id: str,
    approval_proof: str,
):

    if not approval_proof:
        raise ValueError("Human approval proof is required.")

    return await _request(
        "POST",
        "/orders/refund",
        token,
        approval_proof=approval_proof,
        json={"id": order_id}
    )


# --------------------------------------------------
# CANCEL ORDER
# --------------------------------------------------

async def cancel_order(
    token: str,
    order_id: str,
    approval_proof: str,
):

    if not approval_proof:
        raise ValueError("Human approval proof is required.")

    return await _request(
        "POST",
        "/orders/cancel",
        token,
        approval_proof=approval_proof,
        json={"id": order_id}
    )
