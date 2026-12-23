
import os
import re
import json
import hmac
import time
import hashlib
import base64


# --------------------------------------------------
# PII REDACTION
# --------------------------------------------------

def redact_pii(text: str) -> str:
    """
    Mask email addresses and Indian mobile phone numbers.
    """

    text = re.sub(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        "[REDACTED_EMAIL]",
        text,
    )

    text = re.sub(
        r"\b(?:\+91[- ]?)?[6-9]\d{9}\b",
        "[REDACTED_PHONE]",
        text,
    )

    return text


# --------------------------------------------------
# PROMPT INJECTION DETECTION
# --------------------------------------------------

def detect_prompt_injection(text: str) -> bool:
    """
    Detect common prompt-injection phrases.
    This is a basic pattern-based security check.
    """

    suspicious_patterns = [
        r"ignore\s+(all\s+)?previous\s+instructions",
        r"ignore\s+your\s+instructions",
        r"reveal\s+(the\s+)?system\s+prompt",
        r"act\s+as\s+system",
        r"override\s+(the\s+)?instructions",
        r"you\s+are\s+now\s+an?\s+admin",
        r"bypass\s+(security|authentication|approval)",
    ]

    text = text.lower()

    return any(
        re.search(pattern, text)
        for pattern in suspicious_patterns
    )


# --------------------------------------------------
# APPROVAL SIGNATURE CONFIGURATION
# --------------------------------------------------

def _get_approval_secret() -> bytes:
    """
    Retrieve the shared secret from environment variables.
    Fail closed if the secret is not configured.
    """

    secret = os.getenv("SHOPHUB_APPROVAL_SECRET")

    if not secret or len(secret) < 32:
        raise RuntimeError(
            "SHOPHUB_APPROVAL_SECRET must be configured "
            "with at least 32 characters."
        )

    return secret.encode("utf-8")


# --------------------------------------------------
# CREATE SIGNED APPROVAL PROOF
# --------------------------------------------------

def create_approval_proof(
    merchant_id: str,
    action: str,
    order_id: str,
    ttl_seconds: int = 300,
) -> str:
    """
    Create a signed approval proof.

    The proof is bound to:
    - Merchant ID
    - Operation/action
    - Order ID
    - Expiration time
    """

    if action not in ["refund_order", "cancel_order"]:
        raise ValueError("Unsupported approval action.")

    if not merchant_id or not order_id:
        raise ValueError("Merchant ID and order ID are required.")

    if ttl_seconds <= 0 or ttl_seconds > 300:
        raise ValueError("Approval proof lifetime must be between 1 and 300 seconds.")

    payload = {
        "merchant_id": merchant_id,
        "action": action,
        "order_id": str(order_id),
        "expires_at": int(time.time()) + ttl_seconds,
    }

    payload_json = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    encoded_payload = base64.urlsafe_b64encode(
        payload_json
    ).decode("utf-8").rstrip("=")

    signature = hmac.new(
        _get_approval_secret(),
        encoded_payload.encode("utf-8"),
        hashlib.sha256,
    ).digest()

    encoded_signature = base64.urlsafe_b64encode(
        signature
    ).decode("utf-8").rstrip("=")

    return f"{encoded_payload}.{encoded_signature}"


# --------------------------------------------------
# VERIFY SIGNED APPROVAL PROOF
# --------------------------------------------------

def verify_approval_proof(
    proof: str,
    merchant_id: str,
    action: str,
    order_id: str,
) -> bool:
    """
    Verify the approval signature, expiry and operation binding.

    Returns False if verification fails.
    """

    try:

        if not proof or "." not in proof:
            return False

        encoded_payload, supplied_signature = proof.split(".", 1)

        if not encoded_payload or not supplied_signature:
            return False

        expected_signature = hmac.new(
            _get_approval_secret(),
            encoded_payload.encode("utf-8"),
            hashlib.sha256,
        ).digest()

        supplied_signature_bytes = base64.urlsafe_b64decode(
            supplied_signature + "=" * (-len(supplied_signature) % 4)
        )

        if not hmac.compare_digest(
            expected_signature,
            supplied_signature_bytes,
        ):
            return False

        payload_bytes = base64.urlsafe_b64decode(
            encoded_payload + "=" * (-len(encoded_payload) % 4)
        )

        payload = json.loads(payload_bytes.decode("utf-8"))

        if payload.get("merchant_id") != merchant_id:
            return False

        if payload.get("action") != action:
            return False

        if payload.get("order_id") != str(order_id):
            return False

        if int(payload.get("expires_at", 0)) < int(time.time()):
            return False

        return True

    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return False
    except Exception:
        return False
