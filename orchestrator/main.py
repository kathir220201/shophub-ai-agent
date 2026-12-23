
import os
import uuid
import json
import traceback

from contextlib import asynccontextmanager
from typing import Optional

import httpx

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from orchestrator.graph import build_graph
from orchestrator.llm import understand_request

from shared.security import detect_prompt_injection


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

STORE_API_URL = os.getenv(
    "STORE_API_URL",
    "http://127.0.0.1:8001"
)

CHECKPOINT_DB_PATH = os.getenv(
    "CHECKPOINT_DB_PATH",
    "shophub_checkpoints.sqlite"
)

graph = None


# --------------------------------------------------
# REQUEST MODELS
# --------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    merchant_token: str
    thread_id: Optional[str] = None


class ApprovalRequest(BaseModel):
    thread_id: str
    merchant_token: str
    approved: bool


# --------------------------------------------------
# MERCHANT AUTHENTICATION
# --------------------------------------------------

async def verify_merchant(merchant_token: str):

    if not merchant_token or not merchant_token.strip():
        raise HTTPException(
            status_code=401,
            detail="Merchant authentication required."
        )

    headers = {
        "Authorization": f"Bearer {merchant_token}"
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{STORE_API_URL}/auth/me",
                headers=headers
            )

        if response.status_code in [401, 403]:
            raise HTTPException(
                status_code=response.status_code,
                detail="Invalid merchant authentication."
            )

        response.raise_for_status()

        data = response.json()

        merchant = data.get("merchant", {})
        merchant_id = merchant.get("id") if isinstance(merchant, dict) else None

        if not merchant_id:
            raise HTTPException(
                status_code=403,
                detail="Unable to identify merchant."
            )

        return merchant_id

    except HTTPException:
        raise

    except httpx.HTTPError:
        raise HTTPException(
            status_code=503,
            detail="Merchant authentication service unavailable."
        )


# --------------------------------------------------
# LIFESPAN AND SQLITE CHECKPOINTER
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):

    global graph

    async with AsyncSqliteSaver.from_conn_string(
        CHECKPOINT_DB_PATH
    ) as checkpointer:

        await checkpointer.setup()

        graph = build_graph(checkpointer=checkpointer)

        print("LangGraph initialized with Async SQLite Checkpointer")

        yield

        graph = None


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="ShopHub AI Orchestrator",
    description="LangGraph-based multi-agent support assistant",
    lifespan=lifespan
)


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/health")
async def health():

    return {
        "status": "healthy",
        "service": "ShopHub Orchestrator"
    }


# --------------------------------------------------
# NORMAL CHAT ENDPOINT
# --------------------------------------------------

@app.post("/chat")
async def chat(request: ChatRequest):

    if not request.message.strip():
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    merchant_id = await verify_merchant(
        request.merchant_token
    )

    thread_id = request.thread_id or str(uuid.uuid4())

    if detect_prompt_injection(request.message):
        return {
            "thread_id": thread_id,
            "status": "blocked",
            "message": "Potential prompt injection detected. Request rejected."
        }

    intent = understand_request(request.message)

    if intent["action"] == "unknown":
        return {
            "thread_id": thread_id,
            "message": intent["message"]
        }

    initial_state = {
        "action": intent["action"],
        "order_id": intent.get("order_id"),
        "status": intent.get("status"),
        "merchant_id": merchant_id,
        "approved": False
    }

    config = {
        "configurable": {
            "thread_id": thread_id,
            "merchant_token": request.merchant_token,
            "merchant_id": merchant_id
        }
    }

    try:
        result = await graph.ainvoke(
            initial_state,
            config=config
        )

        if result.get("__interrupt__"):
            return {
                "thread_id": thread_id,
                "status": "approval_required",
                "approval_request": result["__interrupt__"][0].value
            }

        return {
            "thread_id": thread_id,
            "status": "failed" if result.get("error") else "completed",
            "result": result.get("result"),
            "error": result.get("error")
        }

    except Exception:
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Unable to process the request."
        )


# --------------------------------------------------
# SSE STREAMING ENDPOINT
# --------------------------------------------------

@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):

    if not request.message.strip():
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    merchant_id = await verify_merchant(
        request.merchant_token
    )

    thread_id = request.thread_id or str(uuid.uuid4())

    if detect_prompt_injection(request.message):
        raise HTTPException(
            status_code=400,
            detail="Potential prompt injection detected."
        )

    intent = understand_request(request.message)

    if intent["action"] == "unknown":
        raise HTTPException(
            status_code=400,
            detail=intent["message"]
        )

    initial_state = {
        "action": intent["action"],
        "order_id": intent.get("order_id"),
        "status": intent.get("status"),
        "merchant_id": merchant_id,
        "approved": False
    }

    config = {
        "configurable": {
            "thread_id": thread_id,
            "merchant_token": request.merchant_token,
            "merchant_id": merchant_id
        }
    }

    async def event_generator():

        try:
            yield (
                "event: started\n"
                f"data: {json.dumps({
                    'thread_id': thread_id,
                    'message': 'Request received'
                })}\n\n"
            )

            async for update in graph.astream(
                initial_state,
                config=config,
                stream_mode="updates"
            ):
                yield (
                    "event: progress\n"
                    f"data: {json.dumps(update, default=str)}\n\n"
                )

            snapshot = await graph.aget_state(config)

            if snapshot and snapshot.tasks:
                for task in snapshot.tasks:
                    if task.interrupts:
                        yield (
                            "event: approval_required\n"
                            f"data: {json.dumps({
                                'thread_id': thread_id,
                                'message': 'Human approval required.'
                            })}\n\n"
                        )
                        break

            yield (
                "event: finished\n"
                f"data: {json.dumps({
                    'thread_id': thread_id,
                    'message': 'Workflow finished'
                })}\n\n"
            )

        except Exception:
            traceback.print_exc()

            yield (
                "event: error\n"
                f"data: {json.dumps({
                    'message': 'Unable to process the request.'
                })}\n\n"
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


# --------------------------------------------------
# HUMAN APPROVAL ENDPOINT
# --------------------------------------------------

@app.post("/approve")
async def approve(request: ApprovalRequest):

    merchant_id = await verify_merchant(
        request.merchant_token
    )

    lookup_config = {
        "configurable": {
            "thread_id": request.thread_id
        }
    }

    try:
        snapshot = await graph.aget_state(
            lookup_config
        )

        if not snapshot or not snapshot.values:
            raise HTTPException(
                status_code=404,
                detail="Workflow thread not found."
            )

        saved_state = snapshot.values

        if saved_state.get("merchant_id") != merchant_id:
            raise HTTPException(
                status_code=403,
                detail="You are not authorized to approve this workflow."
            )

        if not snapshot.next or saved_state.get("action") not in [
            "refund_order",
            "cancel_order"
        ]:
            raise HTTPException(
                status_code=409,
                detail="No pending approval found for this workflow."
            )

        config = {
            "configurable": {
                "thread_id": request.thread_id,
                "merchant_token": request.merchant_token,
                "merchant_id": merchant_id
            }
        }

        result = await graph.ainvoke(
            Command(
                resume={
                    "approved": request.approved
                }
            ),
            config=config
        )

        if result.get("__interrupt__"):
            return {
                "thread_id": request.thread_id,
                "status": "approval_required"
            }

        return {
            "thread_id": request.thread_id,
            "status": "failed" if result.get("error") else "completed",
            "approved": request.approved,
            "result": result.get("result"),
            "error": result.get("error")
        }

    except HTTPException:
        raise

    except Exception as exc:
        print("\n========== APPROVAL DEBUG ERROR ==========", flush=True)
        print("Error type:", type(exc).__name__, flush=True)
        print("Error message:", str(exc), flush=True)

        traceback.print_exc()

        print("==========================================\n", flush=True)

        raise HTTPException(
            status_code=500,
            detail=f"Approval failed: {type(exc).__name__}: {str(exc)}"
        )
