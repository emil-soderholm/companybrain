# Company Brain — HTTP API Specification

> **Status:** Synchronized with FastAPI routers and schemas in `backend/app/` (Sprint 1, Sprint 2, and Sprint 3 `POST /api/ask` complete).
> Once the backend is running, interactive OpenAPI/Swagger documentation is available at `/api/docs`.

**Base URL (via LXC 1 Nginx):** `http://vamk.net:33019/api`  
**Local Dev Base URL:** `http://localhost:8000/api`

---

## 1. Health

### `GET /api/health`
Checks API availability and PostgreSQL connectivity. Returns `200` when connected or `503` (`"database": "unavailable"`) when PostgreSQL cannot be reached.

**Example Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "companybrain-api",
  "database": "connected"
}
```

---

## 2. Customers

### `GET /api/customers`
Search customers by organisation name or customer ID.
- **Query params**: `q` (required, 1–100 chars, e.g. `West Quay` or `CUST-002`).

**Example Response (`200 OK`):**
```json
{
  "items": [
    {
      "customer_id": "CUST-002",
      "organisation_name": "West Quay Accounting",
      "support_email": "it@westquay.example",
      "site": "Central Office"
    }
  ],
  "count": 1
}
```

### `GET /api/customers/{customer_id}`
Returns the full customer record, registered laptops, support agreements (with computed `status`: `Current`, `Expired`, or `Upcoming` using inclusive `valid_until`), and support tickets (including device-less tickets where `device_id` is `null`).
- **Query params**: `as_of` (optional ISO date `YYYY-MM-DD`, defaults to current date in `Europe/Helsinki`).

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
      "pdf_filename": "agr-002-2026b.pdf",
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
      "opened_at": "2026-11-20T15:30:00Z",
      "title": "Laptop fails on Friday evening",
      "description": "Laptop stays off with an approved charger connected directly. Customer needs a loan laptop for Monday morning. No loan unit has been allocated.",
      "status": "open",
      "resolution": null
    }
  ]
}
```

---

## 3. Laptops & Tickets

### `GET /api/laptops`
Search laptops by `device_id`, `serial_number`, `manufacturer`, `model`, or `status`.
- **Query params**: `q` (required, 1–100 chars, e.g. `LT-1042`).

**Example Response (`200 OK`):**
```json
{
  "items": [
    {
      "device_id": "LT-1042",
      "customer_id": "CUST-002",
      "organisation_name": "West Quay Accounting",
      "manufacturer": "Dell",
      "model": "Latitude 5450",
      "serial_number": "EI-SAMPLE-1042",
      "operating_system": "Windows 11 Pro",
      "site": "Central Office",
      "status": "in_repair"
    }
  ],
  "count": 1
}
```

### `GET /api/laptops/{device_id}`
Returns laptop details, owning customer name, and linked tickets (e.g., `HD-230` and `HD-218` for `LT-1042`).

### `GET /api/tickets/{ticket_id}`
Returns full ticket details (supporting `device_id: null` such as `HD-210` and `HD-221`) plus any linked shift handover notes.

**Example Response (`200 OK`):**
```json
{
  "ticket_id": "HD-230",
  "customer_id": "CUST-002",
  "organisation_name": "West Quay Accounting",
  "device_id": "LT-1042",
  "device_model": "Dell Latitude 5450",
  "device_status": "in_repair",
  "opened_at": "2026-11-20T15:30:00Z",
  "title": "Laptop fails on Friday evening",
  "description": "Laptop stays off with an approved charger connected directly. Customer needs a loan laptop for Monday morning. No loan unit has been allocated.",
  "status": "open",
  "resolution": null,
  "handovers": [
    {
      "source_filename": "shift-handover-2026-11-20.txt",
      "recorded_at": "2026-11-20T15:55:00Z",
      "note_text": "Duty queue accepted the case at 17:38. A technician confirmed that the customer needs a spare laptop for Monday morning. The stock export is from 15:45. The duty technician still needs to confirm a suitable unit and arrange pickup. No pickup time has been promised."
    }
  ]
}
```

---

## 4. Support Agreements & PDFs

### `GET /api/agreements/{agreement_id}`
Returns support agreement metadata and computed `Current`/`Expired`/`Upcoming` status (`?as_of=YYYY-MM-DD` optional).

### `GET /api/agreements/{agreement_id}/pdf`
Streams the agreement PDF (`Content-Type: application/pdf`, `Content-Disposition: inline; filename="..."`) stored in PostgreSQL `agreements.pdf_bytes`.

---

## 5. Support Guides (Markdown & PostgreSQL Full-Text Search)

### `GET /api/guides`
Lists or searches support guides using PostgreSQL Full-Text Search (`websearch_to_tsquery`, `ts_rank`, `ts_headline`).
- **Query params**:
  - `q` (optional search string, e.g. `loan`; omitting `q` lists guides matching `status`).
  - `status` (optional: `published` | `archived` | `draft` | `all`; defaults to `published` so ordinary searches exclude archived and unpublished draft versions).

**Example Response (`200 OK`):**
```json
{
  "items": [
    {
      "guide_id": "GUIDE-101",
      "title": "Loan device policy",
      "version": "2.0",
      "status": "published",
      "effective_from": "2026-11-16",
      "effective_until": null,
      "updated_at": null,
      "filename_slug": "loan-device-policy-v2.md",
      "snippet": "Check the current support agreement before offering a loan laptop...",
      "rank": 0.9973
    }
  ],
  "count": 1
}
```

### `GET /api/guides/{guide_ref}`
Returns guide frontmatter metadata, Markdown body (`body_markdown`), and all available revisions (`versions`).
- **Path param**: `guide_ref` (`guide_id` such as `GUIDE-101` or `filename_slug` such as `after-hours-support.md`).
- **Query params**:
  - `version` (optional, e.g. `1.0` or `3.0`).
  - `as_of` (optional ISO date `YYYY-MM-DD`; returns the published/archived revision effective on that date, excluding drafts).

---

## 6. Loan Inventory (Optional Sample Data)

### `GET /api/loan-inventory`
Returns loaner unit snapshot records (`LOAN-301`..`LOAN-304`), `last_checked_at`, and `snapshot_warning` reminding technicians to confirm live stock before promising pickup.

**Example Response (`200 OK`):**
```json
{
  "items": [
    {
      "loan_device_id": "LOAN-301",
      "model": "Dell Latitude 5440",
      "pickup_site": "Office B",
      "status": "available",
      "last_checked_at": "2026-11-20T13:45:00Z"
    }
  ],
  "count": 1,
  "last_checked_at": "2026-11-20T13:45:00Z",
  "snapshot_warning": "Inventory status reflects the last recorded snapshot. Confirm live availability and pickup arrangement with the Service Desk or duty technician before promising a pickup time."
}
```

---

## 7. RAG Assistant (`POST /api/ask`)

### `POST /api/ask`
Accepts a natural-language technician question, performs exact ID lookups (`LT-*`, `CUST-*`, `HD-*`, `AGR-*`) plus PostgreSQL Full-Text Search across active agreements, `published` guides (strictly excluding `draft` revisions unless explicitly asked), shift handovers, and loan inventory snapshots, and calls the configured LLM provider (`LLM_PROVIDER`: `ollama`, `gemini`, `openai`/`cloud`, or offline `extractive`).

Returns `422` if `question` is empty/whitespace, and `503` if PostgreSQL or the configured LLM service is unavailable.

**Request Body:**
```json
{
  "question": "Laptop LT-1042 will not start. Does the customer's agreement include a loan laptop, and who handles the request on Friday evening?",
  "as_of": "2026-11-20T17:30:00+02:00"
}
```

**Example Response (`200 OK`):**
```json
{
  "answer": "West Quay Accounting (CUST-002) holds the Premium IT support agreement (AGR-002-2026B), which includes one loan laptop for an eligible failed company laptop and duty technician handling outside staffed hours [2][3]. Because the loan stock export is an earlier snapshot from 15:45, the duty technician still needs to confirm availability and arrange pickup [5].",
  "citations": [
    {
      "index": 1,
      "source_type": "laptop",
      "source_id": "LT-1042",
      "title": "LT-1042 — Dell Latitude 5450",
      "section": null,
      "version": null,
      "status": "in_repair",
      "link": "/devices/LT-1042",
      "excerpt": "Laptop LT-1042 (Dell Latitude 5450, status: in_repair, site: Central Office) belongs to West Quay Accounting (CUST-002)."
    },
    {
      "index": 2,
      "source_type": "agreement",
      "source_id": "AGR-002-2026B",
      "title": "Premium IT support agreement",
      "section": "Loan laptop coverage",
      "version": "1.0",
      "status": "Current",
      "link": "/customers/CUST-002?agreement=AGR-002-2026B",
      "excerpt": "One loan laptop is included for an eligible failed company laptop..."
    },
    {
      "index": 3,
      "source_type": "guide",
      "source_id": "GUIDE-103",
      "title": "After-hours support",
      "section": "Escalate eligible cases",
      "version": "1.0",
      "status": "published",
      "link": "/guides/GUIDE-103?version=1.0",
      "excerpt": "Use the internal duty queue..."
    }
  ],
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "used_fallback": false
}
```
