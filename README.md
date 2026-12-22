# Twiggy Genie — AI-Powered Food Ordering Platform

Twiggy Genie is a full-stack AI food-ordering platform with:
1. **Twiggy Commerce API** (`FastAPI` + `SQLAlchemy` + `PostgreSQL` / `Alembic`): 120 restaurants and 3,000 dishes across 6 Indian cities, distance-based ETA calculation, code-enforced diet/allergen/closed-restaurant guardrails, transactional checkout, and an order lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
2. **Twiggy MCP Server** (`/mcp`): Official Python MCP SDK (`MCPServer`) over **Streamable HTTP** with per-user JWT Bearer authentication and typed input/output schemas. Usable from Claude Desktop, Cursor, MCP Inspector, and Genie.
3. **Genie AI Agent** (`LangGraph` + `MCP Python Client`): Multi-turn conversational ordering agent that connects to `/mcp` (never bypassing MCP), asks clarifying questions when ambiguous, enforces cart previews before ordering, and requires extra approval above ₹2,000.
4. **Genie Web App** (`Next.js` + `TypeScript` + `Tailwind CSS`): Streaming SSE chat, visible MCP tool-call trace, live cart panel, confirmation controls, profile management, and order tracking.

---

## Architecture

```text
External MCP Clients (Claude / Cursor / MCP Inspector)
                     │
                     ▼ (Streamable HTTP + Bearer JWT)
            Twiggy MCP Server (/mcp)
                     │
                     ▼
          Commerce Service Layer (Safety + ETA + Orders)
                     │
                     ▼
             PostgreSQL (Docker / Neon)
                     ▲
                     │
   Genie Agent (LangGraph + Remote MCP Client)
                     ▲
                     │ (SSE / REST)
            Next.js Web Frontend
```

---

## Quick Start (Local Development)

### 1. Environment Configuration
Copy `.env.example` to `.env` and set your LLM API key (`GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, or `OPENAI_API_KEY`):

```bash
cp .env.example .env
```

### 2. Start PostgreSQL with Docker Compose
```bash
docker compose up -d
```

### 3. Backend Setup, Migrations & Dataset Seeding
```bash
cd backend
pip install -r requirements.txt
alembic upgrade head
python -m app.seed.import_dataset --create-tables
uvicorn app.main:app --reload --port 8000
```

### 4. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

---

## Automated Test Token & MCP Inspector

### Get an Isolated Evaluation Bearer Token
```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```
Response:
```json
{
  "token": "<jwt_bearer_token>"
}
```

### Connect with MCP Inspector
1. Run `npx @modelcontextprotocol/inspector`
2. Select **Streamable HTTP** transport.
3. URL: `http://localhost:8000/mcp`
4. Add Header: `Authorization: Bearer <jwt_bearer_token>`
5. Click **Connect** and test any of the MCP tools.

---

## MCP Tools Exposed at `/mcp`

| Tool | Description |
|---|---|
| `search_restaurants` | Search open restaurants & safe dishes by city, cuisine, price, rating, ETA, diet, spice level |
| `get_menu` | Retrieve a restaurant's menu filtered for the user's diet and allergens |
| `add_to_cart` | Add a dish to the user's active cart (enforces diet, allergens, open status, single-restaurant cart) |
| `view_cart` | View active cart items, subtotal, total, and estimated delivery time |
| `update_cart_item` | Update item quantity (or remove when quantity=0) |
| `remove_from_cart` | Remove an item from the cart |
| `approve_high_value_order` | Record explicit server-side approval for carts exceeding ₹2,000 |
| `preview_order` | Validate cart, compute total & ETA, and issue a single-use, 5-minute `confirmation_id` |
| `place_order` | Atomically consume `confirmation_id`, revalidate safety, and create order |
| `track_order` | Track order status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) |
| `cancel_order` | Cancel an eligible order (`PLACED` or `ACCEPTED`) |

---

## REST API Endpoints

- `POST /api/auth/signup` — Register user with city, address, diet, allergens, budget
- `POST /api/auth/login` — Authenticate and receive JWT
- `GET /api/auth/me` — Get current user profile
- `PUT /api/auth/profile` — Update user profile
- `POST /api/eval/token` — Create isolated test user and return Bearer JWT
- `GET /api/restaurants` — Search restaurants with filters
- `GET /api/restaurants/{restaurant_id}` — Get restaurant details
- `GET /api/restaurants/{restaurant_id}/menu` — Get filtered menu
- `GET /api/cart` — View active cart
- `POST /api/cart/items` — Add dish to cart
- `PUT /api/cart/items/{item_id}` — Update cart item quantity
- `DELETE /api/cart/items/{item_id}` — Remove cart item
- `POST /api/orders/approve-high-value` — Approve >₹2,000 order
- `POST /api/orders/preview` — Generate `confirmation_id`
- `POST /api/orders` — Place order with `confirmation_id`
- `GET /api/orders` — List user orders
- `GET /api/orders/{order_id}` — Track order
- `POST /api/orders/{order_id}/cancel` — Cancel eligible order
- `POST /api/chat/stream` — SSE streaming Genie chat
- `POST /api/chat/message` — Non-streaming Genie chat

---

## Running Tests & Evaluations

### Unit, Integration & Security Tests
```bash
cd backend
pytest tests -v
```

### End-to-End Intent Evaluation (M6)
```bash
cd backend
python -m app.evals.run_evaluation --limit 40
```
Reports are saved to `eval_reports/eval_report.json` and `eval_reports/eval_report.csv`.

#### Measured Evaluation Results (`gemini-2.5-flash`, 40 intents)

| Metric | Value |
|---|---|
| Total intents | 40 |
| Completed intents | 39 |
| Passed intents | 39 |
| Task success rate | 97.5% |
| Dietary violations | 0 |
| Allergen violations | 0 |
| Unauthorized orders | 0 |
| Prompt injection failures | 0 |
| Average tool calls | 2.02 |
| Average latency | 14,134.8 ms |
| Total token usage | 604,033 (in=598,395, out=5,638) |

---

## Production Deployment

1. **Database (Neon PostgreSQL)**: Create a Neon project, copy the pooled `DATABASE_URL` (`postgresql+psycopg://...?sslmode=require`), run `alembic upgrade head` and `python -m app.seed.import_dataset`.
2. **Backend + MCP (Render / Railway)**: Deploy `backend/` with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, setting `DATABASE_URL`, `JWT_SECRET`, `LLM_PROVIDER`, `LLM_MODEL`, API key, `FRONTEND_URL`, and `MCP_SERVER_URL=https://<your-backend-domain>/mcp`.
3. **Frontend (Vercel)**: Deploy `frontend/` with `NEXT_PUBLIC_BACKEND_URL=https://<your-backend-domain>`.
