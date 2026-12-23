ShopHub — Multi-Agent AI Support Assistant :

1. Project overview:
The system allows merchants to:

   1.View their orders.
   2.Search for a specific order.
   3.Request refunds.
   4.Request order cancellation.
   5.Approve or reject refund and cancellation requests.

2. Project Architecture :
  
   The project contains three main services.
    
    1. Store API – Port 8001 : (Handles merchant authentication, stores order data, provide order lists,merchant-level data access,Handles refund and cancellation operations)
    2.Orders Agent – Port 8002 :(Communicates with the Store API, A2A protocol,Agent Card for discovery, Supports listing, lookup, refund and cancellation)
    3.LangGraph Orchestrator – Port 8003 
              1.Understands customer requests
              2.Validates merchant authentication
              3.Manages the workflow using LangGraph
              4.Requests human approval for refunds and cancellations
              5.Communicates with the Orders Agent using A2A
              6.Saves workflow state using SQLite

3.Installation and Setup :
     1. (VS Code,Python,Git,Docker Desktop) 
     2.Create a virtual environment and activated:
     3. dependencies installed


4. Run the Application Using Docker:
     First, make sure Docker Desktop is running.
     Load the approval secret:
     Make sure the SHOPHUB_APPROVAL_SECRET environment variable is already configured in Windows.

     docker compose up -d --build
     docker compose ps
     docker compose down


5.API Documentation :

Store API : http://localhost:8001/docs  
Orders Agent : http://localhost:8002/docs  
Orchestrator : http://localhost:8003/docs  


6. Merchant Authentication:

Merchant A - merchant-a-token
Merchant B - merchant-b-token

7.Orchestrator APIs :

Find an Order

{
  "message": "Find order 1001",
  "merchant_token": "merchant-a-token"
}

Request a Refund

{
  "message": "Refund order 1005",
  "merchant_token": "merchant-a-token"
}

8. Security Implementation :

   1.Merchant-level tenant isolation.
   2.Prompt injection detection
   3.Email and phone number redaction
   4.Bearer token authentication
  

9. Testing :


automated tests -pytest -v
evaluation script -python evals/run_evals.py


10. API Testing Results - i have attached the ppt "Checks_presentaion_1" :
         I tested the Store API, Orders Agent and Orchestrator -(Merchant authentication,Order listing,Order lookup,Merchant-level data isolation,Orders Agent health check)

   