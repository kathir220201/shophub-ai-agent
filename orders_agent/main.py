
from fastapi import FastAPI

from a2a.server.request_handlers.default_request_handler_v2 import (
    DefaultRequestHandlerV2,
)
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from a2a.server.routes import (
    create_agent_card_routes,
    create_jsonrpc_routes,
    add_a2a_routes_to_fastapi,
)

from orders_agent.agent import (
    create_orders_agent_card,
    OrdersAgentExecutor,
)


app = FastAPI(title="ShopHub A2A Orders Agent")


agent_card = create_orders_agent_card()


task_store = InMemoryTaskStore()


agent_executor = OrdersAgentExecutor()


request_handler = DefaultRequestHandlerV2(
    agent_executor=agent_executor,
    task_store=task_store,
    agent_card=agent_card,
)


add_a2a_routes_to_fastapi(
    app,
    agent_card_routes=create_agent_card_routes(agent_card),
    jsonrpc_routes=create_jsonrpc_routes(
        request_handler,
        rpc_url="/",
    ),
)


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "agent": "ShopHub Orders Agent",
    }
