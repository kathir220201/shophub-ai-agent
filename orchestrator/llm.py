
import re


def understand_request(user_message: str) -> dict:
    """
    Simple offline intent detection for ShopHub support requests.
    Returns a structured action for the LangGraph workflow.
    """

    message = user_message.lower()

    # Detect order ID
    order_match = re.search(r"\b\d{4,}\b", message)
    order_id = order_match.group(0) if order_match else None

    # Detect order listing
    if any(word in message for word in [
        "list orders",
        "show orders",
        "my orders",
        "recent orders",
    ]):
        return {
            "action": "list_orders"
        }

    # Detect order lookup
    if any(word in message for word in [
        "find order",
        "track order",
        "check order",
        "order details",
    ]):
        return {
            "action": "lookup_order",
            "order_id": order_id,
        }

    # Detect refund
    if any(word in message for word in [
        "refund",
        "return my money",
        "money back",
    ]):
        return {
            "action": "refund_order",
            "order_id": order_id,
        }

    # Detect cancellation
    if any(word in message for word in [
        "cancel order",
        "cancel my order",
    ]):
        return {
            "action": "cancel_order",
            "order_id": order_id,
        }

    return {
        "action": "unknown",
        "message": "Sorry, I could not understand your request."
    }
