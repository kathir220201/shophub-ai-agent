from fastapi.testclient import TestClient
from store_api.main import app


def test_merchant_can_access_own_orders():
    with TestClient(app) as client:
        response = client.get(
            "/orders",
            headers={
                "Authorization": "Bearer merchant-a-token"
            }
        )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 6

    for order in data["orders"]:
        assert order["merchant"] == "merchant-a"


def test_merchant_cannot_access_other_merchant_order():
    with TestClient(app) as client:
        response = client.get(
            "/orders/lookup?id=2001",
            headers={
                "Authorization": "Bearer merchant-a-token"
            }
        )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] is False
    assert data["message"] == "Order not found"


def test_invalid_token_is_rejected():
    with TestClient(app) as client:
        response = client.get(
            "/orders",
            headers={
                "Authorization": "Bearer invalid-token"
            }
        )

    assert response.status_code == 401