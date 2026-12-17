# Design and threat model

```mermaid
flowchart LR
Browser --> Flask --> BookingService
BookingService --> Policy
BookingService --> SQLite
BookingService --> SimulatedPayment[Simulated payment record]
Presenter --> Flask
```

```mermaid
erDiagram
 CUSTOMER ||--o{ RESERVATION : owns
 HALL ||--o{ SEAT : contains
 HALL ||--o{ SCREENING : hosts
 SCREENING ||--o{ RESERVATION : has
 RESERVATION ||--o{ RESERVATION_SEAT : contains
 RESERVATION ||--o{ PAYMENT : receives
 SCREENING ||--o{ ALLOCATION : has
 SEAT ||--o{ ALLOCATION : allocated
```

The application sells fictional €12 tickets for three halls. Customers select seats, reserve, pay or cancel; the presenter changes mode and demonstrates time. Both modes use the same schema and workflow. Insecure policy tests `requested <= 15`; secure policy tests `existing unpaid + requested <= 15`. Secure unpaid holds expire after five minutes by default. Insecure holds intentionally do not expire. A deposit is 50% of the entire reservation, recorded atomically with allocation.

Transitions: UNPAID → EXPIRED, CANCELLED or FULLY_PAID; DEPOSIT_PAID → CANCELLED or FULLY_PAID. A new deposit-backed booking enters DEPOSIT_PAID only with a successful simulated payment. Cancellation releases seats; no refunds are simulated. Historical records remain until presenter reset.

Assets are seating capacity, ticket revenue, availability, reservation integrity and fair access. The actor is a fictional customer repeatedly using legitimate booking actions. Trust boundaries are browser/backend, backend/SQLite, booking/simulated payment, and customer/presenter controls. Local presenter controls and customer switching are not authentication and are unsuitable for production.

The invariants are one active allocation per seat and screening; at most 15 active unpaid seats per customer in secure mode; expired holds do not block seats; deposit-backed reservations have a successful payment; and prices and deposits are computed server-side. `BEGIN IMMEDIATE` serializes checks and allocation. SQLite unique constraints protect active seats. Expiry is applied before reads and writes that depend on availability.

The residual risks include multiple identities, distributed automation, cancellation/refund abuse, and resource exhaustion. Production systems may need identity assurance, rate limiting, risk-based controls and business-specific policies. The flaw is insecure design because the intended business requirement failed to consider cumulative use; parameterized SQL and correct seat allocation alone cannot repair it.
