
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from store_api.data import MERCHANTS, TOKENS, ORDERS
from shared.security import verify_approval_proof


app = FastAPI(title="ShopHub Mock Store API")

security = HTTPBearer()


# --------------------------------------------------
# MERCHANT AUTHENTICATION
# --------------------------------------------------

def get_current_merchant(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials

    if token not in TOKENS:
        raise HTTPException(status_code=401, detail="Invalid token")

    merchant_id = TOKENS[token]

    if merchant_id is None:
        raise HTTPException(status_code=403, detail="No merchant assigned")

    return merchant_id


# --------------------------------------------------
# APPROVAL VERIFICATION
# --------------------------------------------------

def require_approval(
    approval_proof: str,
    merchant_id: str,
    action: str,
    order_id: str
):
    if not approval_proof:
        raise HTTPException(
            status_code=403,
            detail="Human approval is required"
        )

    valid = verify_approval_proof(
        approval_proof,
        merchant_id,
        action,
        order_id
    )

    if not valid:
        raise HTTPException(
            status_code=403,
            detail="Invalid or expired approval proof"
        )


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/health")
def health():
    return {"status": "healthy"}


# --------------------------------------------------
# AUTHENTICATED MERCHANT
# --------------------------------------------------

@app.get("/auth/me")
def auth_me(
    merchant_id: str = Depends(get_current_merchant)
):
    return {
        "user": "merchant_staff",
        "merchant": MERCHANTS[merchant_id]
    }


# --------------------------------------------------
# LIST ORDERS
# --------------------------------------------------

@app.get("/orders")
def get_orders(
    status: str = None,
    merchant_id: str = Depends(get_current_merchant)
):
    results = [
        order for order in ORDERS
        if order["merchant"] == merchant_id
    ]

    if status:
        results = [
            order for order in results
            if order["status"].upper() == status.upper()
        ]

    return {
        "orders": results,
        "count": len(results)
    }


# --------------------------------------------------
# LOOKUP ORDER
# --------------------------------------------------

@app.get("/orders/lookup")
def lookup_order(
    id: str,
    merchant_id: str = Depends(get_current_merchant)
):
    order = next(
        (
            item for item in ORDERS
            if str(item["id"]) == str(id)
            and item["merchant"] == merchant_id
        ),
        None
    )

    if not order:
        return {
            "status": False,
            "message": "Order not found"
        }

    return {
        "status": True,
        "order": order
    }


# --------------------------------------------------
# REFUND ORDER
# --------------------------------------------------

@app.post("/orders/refund")
def refund_order(
    payload: dict,
    x_approval_proof: str = Header(
        default=None,
        alias="X-Approval-Proof"
    ),
    merchant_id: str = Depends(get_current_merchant)
):
    order_id = str(payload.get("id", ""))

    if not order_id:
        raise HTTPException(
            status_code=400,
            detail="Order ID is required"
        )

    require_approval(
        x_approval_proof,
        merchant_id,
        "refund_order",
        order_id
    )

    order = next(
        (
            item for item in ORDERS
            if str(item["id"]) == order_id
            and item["merchant"] == merchant_id
        ),
        None
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order["status"] not in ["PAID", "SHIPPED", "DELIVERED"]:
        raise HTTPException(
            status_code=409,
            detail="Order cannot be refunded in current state"
        )

    order["status"] = "REFUNDED"

    return {
        "success": True,
        "message": "Refund completed",
        "order_id": order["id"],
        "amount": order["total"]
    }


# --------------------------------------------------
# CANCEL ORDER
# --------------------------------------------------

@app.post("/orders/cancel")
def cancel_order(
    payload: dict,
    x_approval_proof: str = Header(
        default=None,
        alias="X-Approval-Proof"
    ),
    merchant_id: str = Depends(get_current_merchant)
):
    order_id = str(payload.get("id", ""))

    if not order_id:
        raise HTTPException(
            status_code=400,
            detail="Order ID is required"
        )

    require_approval(
        x_approval_proof,
        merchant_id,
        "cancel_order",
        order_id
    )

    order = next(
        (
            item for item in ORDERS
            if str(item["id"]) == order_id
            and item["merchant"] == merchant_id
        ),
        None
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order["status"] not in ["PLACED", "PAID"]:
        raise HTTPException(
            status_code=409,
            detail="Order cannot be cancelled in current state"
        )

    order["status"] = "CANCELLED"

    return {
        "success": True,
        "message": "Order cancelled",
        "order_id": order["id"]
    }
