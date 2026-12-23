
import pytest

from langgraph.graph import END
from orchestrator.graph import (
    validate_request,
    route_after_validation,
    route_after_approval,
)


@pytest.mark.asyncio
async def test_refund_requires_human_approval():
    state = {
        "action": "refund_order",
        "order_id": "1001",
        "merchant_id": "merchant-a",
    }

    config = {
        "configurable": {
            "merchant_token": "merchant-a-token",
            "merchant_id": "merchant-a",
        }
    }

    result = await validate_request(state, config)

    assert result["error"] == ""
    assert route_after_validation(state) == "human_approval"


@pytest.mark.asyncio
async def test_cancel_requires_human_approval():
    state = {
        "action": "cancel_order",
        "order_id": "1002",
        "merchant_id": "merchant-a",
    }

    config = {
        "configurable": {
            "merchant_token": "merchant-a-token",
            "merchant_id": "merchant-a",
        }
    }

    result = await validate_request(state, config)

    assert result["error"] == ""
    assert route_after_validation(state) == "human_approval"


def test_approved_operation_can_execute():
    state = {
        "approved": True,
        "approval_proof": "valid-test-proof",
    }

    assert route_after_approval(state) == "execute_order"


def test_rejected_operation_does_not_execute():
    state = {
        "approved": False,
        "approval_proof": "",
    }

    assert route_after_approval(state) == END


@pytest.mark.asyncio
async def test_missing_order_id_is_rejected():
    state = {
        "action": "refund_order",
        "merchant_id": "merchant-a",
    }

    config = {
        "configurable": {
            "merchant_token": "merchant-a-token",
            "merchant_id": "merchant-a",
        }
    }

    result = await validate_request(state, config)

    assert result["error"] == "Order ID is required."
