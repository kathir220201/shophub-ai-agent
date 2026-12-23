ShopHub AI Agent – Design :

1. Project Overview :
      ShopHub is ai based support system. merchants can check their orders, search for a particular order, and request refunds or cancellations. for refunds and cancellations, the system            
      asks for approval before taking action.

2.Project Architecture :
 
Store API (Port 8001): Handles merchant login and order details. It also processes refund and cancellation requests
Orders Agent (Port 8002) : Handles order-related tasks and communicates with the Store API
Orchestrator (Port 8003):  Receives user messages, understands the request, and manages the workflow using LangGraph

3.How the Services Communicate :
  The merchant sends a request to the Orchestrator.
  The Orchestrator checks the merchant's authentication.
  It identifies what the merchant wants to do.
  It sends the request to the Orders Agent using the A2A protocol.
  The Orders Agent communicates with the Store API.
  The result is returned to the merchant.
   


4.LangGraph Workflow :

I used LangGraph to manage the workflow

Main steps :
 1.Validate the request
 2.Identify the required action
 3.Check whether approval is needed
 4.Wait for approval when required
 5.Execute the action through the orders agent
 6.Return result

5.Human Approval:

Refund and cancellation requests need merchant approval


6.Security:

Each merchant can access only their own orders
the system checks the bearer token for authentication
Prompt injection
Email and phone numbers are hidden in response
Refund and cancellation require - approval proof


7. Conversation History:

I used SQLite with a LangGraph checkpointer to save workflow state

This helps the system continue a paused workflow using the same thread ID, after orchestrator restarts.


8. Streaming:

I added Server-Sent Events (SSE) to send workflow updates to the client.


9. Docker Deployment:

I used Docker Compose to run all three services.
Each service has its own dockerfile, and docker Compose manages the communication between them.


10.Limitations:

  1.The project uses mock merchant and order data
  2. Current fake llm use simple rule to identify user request. Not real llm
  3.The system has basic security checks, but it still needs more testing for real-world security threats
  4.The project has basic automated tests and evaluation cases - more test scenerio's needed