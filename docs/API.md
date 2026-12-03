# Company Brain — HTTP API Specification

> **Status:** Planned contract template (Track B — Neea). Keep synchronized with FastAPI routers and schemas in `backend/app/`.
> Once the backend is running, interactive OpenAPI/Swagger documentation is available at `/api/docs`.

**Base URL (via LXC 1 Nginx):** `https://<LXC1_HOST>/api`  
**Local Dev Base URL:** `http://localhost:8000/api`

---

## 1. Health

### `GET /api/health`
Checks API availability and PostgreSQL connectivity.

**Example Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "companybrain-api"
}
```

---

## 2. Customers

### `GET /api/customers`
Search customers by organisation name or customer ID.
- **Query params**: `q` (optional string, e.g. `West Quay` or `CUST-002`).

**Example Response (`200 OK`):**
```json
[
  {
    "customer_id": "CUST-002",
    "organisation_name": "West Quay Accounting",
    "support_email": "it@westquay.example",
    "site": "Central Office"
  }
]
```

### `GET /api/customers/{customer_id}`
Returns the full customer record, registered laptops, support agreements (with computed `status`: `Current` or `Expired`), and support tickets (including tickets where `device_id` is `null`).
- **Query params**: `as_of` (optional ISO date `YYYY-MM-DD`, defaults to current date).

**Example Response (`200 OK`):**
```json
{
  "customer_id": "CUST-002",
  "organisation_name": "West Quay Accounting",
  "support_email": "it@westquay.example",
  "site": "Central Office",
  "agreements": [
    {
      "agreement_id": "AGR-002-2026B",
      "title": "Premium IT support",
      "support_plan": "Premium",
      "valid_from": "2026-10-01",
      "valid_until": "2027-09-30",
      "status": "Current",
      "pdf_url": "/api/agreements/AGR-002-2026B/pdf"
    }
  ],
  "laptops": [
    {
      "device_id": "LT-1042",
      "manufacturer": "Dell",
      "model": "Latitude 5450",
      "serial_number": "EI-SAMPLE-1042",
      "operating_system": "Windows 11 Pro",
      "site": "Central Office",
      "status": "in_repair"
    }
  ],
  "tickets": [
    {
      "ticket_id": "HD-230",
      "device_id": "LT-1042",
      "opened_at": "2026-11-20T17:30:00+02:00",
      "title": "Laptop fails on Friday evening",
      "status": "open"
    }
  ]
}
```

---

## 3. Laptops & Tickets

### `GET /api/laptops`
Search laptops by `device_id`, `serial_number`, `model`, or filter by `status`.
- **Query params**: `q` (optional string, e.g. `LT-1042`).

### `GET /api/laptops/{device_id}`
Returns laptop details, owning customer summary, current agreement status, and linked tickets (e.g., `HD-218` and `HD-230` for `LT-1042`).

### `GET /api/tickets/{ticket_id}`
Returns full ticket details (supporting `device_id: null` such as `HD-210` and `HD-221`) plus any linked shift handover notes.

---

## 4. Support Agreements (PDF)

### `GET /api/agreements/{agreement_id}/pdf`
Streams the agreement PDF (`Content-Type: application/pdf`, `Content-Disposition: inline`) stored in PostgreSQL `agreements.pdf_bytes`.

---

## 5. Support Guides (Markdown)

### `GET /api/guides`
Full-text / keyword search across support guides.
- **Query params**:
  - `q` (optional search string, e.g. `loan`).
  - `status` (optional; defaults to `published` so ordinary searches exclude `archived` and `draft` versions).

### `GET /api/guides/{guide_ref}`
Returns guide frontmatter metadata, Markdown content, available versions, and resolved internal `.md` links.
- **Path param**: `guide_ref` (`guide_id` such as `GUIDE-101` or `filename_slug` such as `after-hours-support.md`).
- **Query params**: `version` (optional, e.g. `1.0`; defaults to the current `published` version).

---

## 6. Loan Inventory (Optional Sample Data)

### `GET /api/loan-inventory`
Returns loaner unit records (`LOAN-301`..`LOAN-304`), `last_checked_at` timestamp, and a snapshot warning indicating availability must be confirmed with the Service Desk or duty technician.

---

## 7. RAG Assistant (`POST /api/ask`)

### `POST /api/ask`
Accepts a natural-language technician question, performs exact ID lookups (`LT-*`, `CUST-*`, `HD-*`) plus PostgreSQL Full-Text Search across active agreements and `published` guides (excluding `draft` revisions), and returns a grounded answer with clickable source citations.

**Request Body:**
```json
{
  "question": "Does LT-1042 qualify for a loan laptop on Friday evening?",
  "as_of": "2026-11-20T17:30:00+02:00"
}
```

**Example Response (`200 OK`):**
```json
{
  "answer": "Yes. West Quay Accounting (CUST-002) holds the Premium IT support agreement (AGR-002-2026B), which includes one loan laptop for an eligible failed device and duty technician handling outside staffed hours [1][2]. Because the stock export is an earlier snapshot from 15:45, the duty technician must still confirm unit availability and arrange pickup [3].",
  "citations": [
    {
      "index": 1,
      "source_type": "agreement",
      "source_id": "AGR-002-2026B",
      "title": "Premium IT support agreement",
      "link": "/customers/CUST-002?agreement=AGR-002-2026B"
    },
    {
      "index": 2,
      "source_type": "guide",
      "source_id": "GUIDE-103",
      "title": "After-hours support",
      "version": "1.0",
      "link": "/guides/GUIDE-103?version=1.0"
    },
    {
      "index": 3,
      "source_type": "guide",
      "source_id": "GUIDE-101",
      "title": "Loan device policy",
      "version": "2.0",
      "link": "/guides/GUIDE-101?version=2.0"
    }
  ]
}
```
