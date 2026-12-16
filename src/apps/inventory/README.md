# FON-M09 Spare Parts & Inventory Management

Enterprise spare parts catalog, warehouse inventory management, and append-only transactional stock ledger for FieldOps Nexus.

---

## 1. Module Overview & Scope

The **Spare Parts & Inventory Management** module (`FON-M09`) provides centralized control over spare parts cataloging, multi-warehouse stock balances, transactional ledger accounting, technician part reservations, and automated min-max replenishment triggers.

### Key Capabilities:
- **Part Catalog**: SKU/Part number definitions, units of measure, categories, default reorder levels, cost tracking, and lifecycle status (`ACTIVE`/`INACTIVE`).
- **Warehouse Management**: Site-bound physical stores and mobile stock locations with active stock locking and deletion safeguards.
- **Append-Only Stock Ledger**: Immutable `StockMovement` records capturing every stock transition (`RECEIPT`, `ISSUE`, `RETURN`, `ADJUSTMENT`, `SCRAP`, `TRANSFER_OUT`, `TRANSFER_IN`).
- **Stock Invariant Guarantees**: Enforces `available = on_hand - reserved >= 0` and `reserved <= on_hand` via PostgreSQL check constraints and row-level pessimistic locking (`SELECT ... FOR UPDATE`).
- **6-Stage Work Order Part Lifecycle**: `REQUESTED` $\rightarrow$ `RESERVED` $\rightarrow$ `ISSUED` $\rightarrow$ `CONSUMED` / `RETURNED` $\rightarrow$ `RECONCILED`.
- **Automated Min-Max Alerts**: Periodic Celery tasks evaluating low stock conditions and notifying stores managers.
- **Audit & Compliance**: Every stock mutation is audited in `apps.audit.models.AuditLog` with actor attribution and metadata.

---

## 2. Domain Entities & Database Architecture

```mermaid
erDiagram
    Organization ||--o{ Warehouse : "owns"
    Organization ||--o{ Part : "defines"
    Warehouse ||--o{ StockBalance : "stores"
    Part ||--o{ StockBalance : "tracks"
    StockBalance ||--o{ StockMovement : "records"
    WorkOrder ||--o{ WorkOrderPart : "requests"
    Part ||--o{ WorkOrderPart : "specifies"
    WorkOrderPart ||--o{ PartReservation : "holds"
    Warehouse ||--o{ PartReservation : "reserves from"
    WorkOrderPart ||--o{ StockMovement : "links"
```

### Models:
1. `Part`: Organization-scoped catalog items with unique `part_number` (case-insensitive) and default min/reorder levels.
2. `Warehouse`: Site-scoped storage locations. Inactive warehouses cannot receive or issue stock; warehouses holding positive stock cannot be deactivated.
3. `StockBalance`: Composite unique record per `(organization, warehouse, part)` maintaining `on_hand`, `reserved`, and computed `available = on_hand - reserved`.
4. `StockMovement`: Append-only, immutable transaction ledger. Cannot be updated or deleted.
5. `WorkOrderPart`: Requirement line on a work order tracking `quantity_requested`, `quantity_issued`, `quantity_consumed`, and `quantity_returned`.
6. `PartReservation`: Active stock reservation holding parts in a warehouse for a specific work order line.

---

## 3. Work Order Part Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> REQUESTED : Technician requests parts on WO
    REQUESTED --> RESERVED : Stores reserves parts (holds available stock)
    REQUESTED --> ISSUED : Stores issues directly
    RESERVED --> ISSUED : Stores issues reserved stock (on_hand decreases, hold releases)
    RESERVED --> CANCELLED : Reservation released / line cancelled
    ISSUED --> CONSUMED : Technician uses part on asset (recorded to M06 materials)
    ISSUED --> RETURNED : Unused part returned to warehouse (on_hand increases)
    CONSUMED --> RECONCILED : Stores reconciles when issued == consumed + returned
    RETURNED --> RECONCILED : Stores reconciles when issued == consumed + returned
    RECONCILED --> [*]
```

---

## 4. REST API Endpoints

All endpoints are mounted directly under `/api/v1/` in [urls.py](../../config/urls.py) and require authentication plus site/org-scoped RBAC permissions (`inventory.part.view`, `inventory.part.manage`, `inventory.view`, `inventory.warehouse.manage`, `inventory.receive`, `inventory.adjust`, `inventory.transfer`, `inventory.request`, `inventory.reserve`, `inventory.issue`, `inventory.consume`, `inventory.return`, `inventory.reconcile`):

| Method | Endpoint | Description |
|---|---|---|
| `GET` / `POST` | `/api/v1/parts/` *(alias `/api/v1/spare-parts/`)* | List and create spare parts |
| `GET` / `PATCH` | `/api/v1/parts/{id}/` | Retrieve and update part details |
| `POST` | `/api/v1/parts/{id}/activate/` / `deactivate/` | Activate or deactivate a part |
| `GET` | `/api/v1/parts/{id}/stock/` | View stock balances for a part across warehouses |
| `GET` / `POST` | `/api/v1/warehouses/` | List and create warehouses |
| `GET` / `PATCH` | `/api/v1/warehouses/{id}/` | Retrieve and update warehouse details |
| `POST` | `/api/v1/warehouses/{id}/activate/` / `deactivate/` | Activate or deactivate an empty warehouse |
| `GET` | `/api/v1/stock-balances/` *(alias `/api/v1/stocks/`)* | Query real-time stock levels |
| `GET` | `/api/v1/stock-balances/{id}/movements/` | View movement ledger for a stock balance |
| `POST` | `/api/v1/stock-balances/receive/` | Receive new stock into warehouse |
| `POST` | `/api/v1/stock-balances/adjust/` | Perform cycle count adjustments |
| `POST` | `/api/v1/stock-balances/scrap/` | Decommission / scrap damaged stock |
| `POST` | `/api/v1/stock-balances/transfer/` | Inter-warehouse stock transfer |
| `POST` | `/api/v1/stock-balances/levels/` | Configure min/max reorder thresholds |
| `GET` | `/api/v1/stock-movements/` | Audit ledger of stock movements |
| `GET` | `/api/v1/part-reservations/` | List active/historical part reservations |
| `GET` / `POST` | `/api/v1/work-order-parts/` | Request parts for a work order |
| `POST` | `/api/v1/work-order-parts/{id}/reserve/` | Reserve parts for work order |
| `POST` | `/api/v1/work-order-parts/{id}/release/` | Release reserved parts back to available stock |
| `POST` | `/api/v1/work-order-parts/{id}/issue/` | Issue parts to technician |
| `POST` | `/api/v1/work-order-parts/{id}/consume/` | Record part consumption on job |
| `POST` | `/api/v1/work-order-parts/{id}/return/` | Return unused parts to store |
| `POST` | `/api/v1/work-order-parts/{id}/reconcile/` | Reconcile completed part line |
| `POST` | `/api/v1/work-order-parts/{id}/cancel/` | Cancel unissued part line |

---

## 5. Web UI Interface

Located under `/app/` ([urls.py](urls.py)):
- **Parts Catalog**: `/app/inventory/parts/` (`new/`, `<id>/edit/`, `<id>/active/`) — Search, filter, view stock across warehouses, create/edit parts.
- **Warehouses**: `/app/inventory/warehouses/` (`new/`, `<id>/edit/`, `<id>/active/`) — View site warehouses, stock breakdowns, and activity.
- **Stock Balances**: `/app/inventory/stock/` (`<id>/adjust/`, `<id>/scrap/`, `<id>/levels/`) — On-hand, reserved, and available indicators with low-stock badges.
- **Receive & Transfer Stock**: `/app/inventory/stock/receive/`, `/app/inventory/stock/transfer/` — Intake and inter-warehouse transfer forms.
- **Part Requests & Reservations**: `/app/inventory/requests/`, `/app/inventory/reservations/`.
- **Stock Movement Ledger**: `/app/inventory/movements/` — Complete audit trail filterable by warehouse, part, and type.
- **Work Order Parts Tab**: `/app/work-orders/{id}/parts/` — Interactive technician/storekeeper workspace for requesting, reserving, issuing, consuming, returning, and reconciling parts.

---

## 6. Celery Asynchronous Tasks

- `apps.inventory.tasks.check_reorder_alerts_for_org(org_id)`: Checks min/reorder thresholds per organization and dispatches warnings to stores managers.
- `apps.inventory.tasks.fan_out_reorder_alerts`: Periodic Beat schedule task running every 6 hours to fan out checks across all active tenants.

---

## 7. Verification & Test Suite

Run module tests against PostgreSQL:
```bash
python -m pytest tests/test_inventory.py tests/test_m09_inventory.py tests/test_m09_api.py tests/test_m09_concurrency.py tests/test_m09_ui.py -v
```
