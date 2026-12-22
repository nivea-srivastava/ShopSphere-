# ShopSphere — High-Concurrency Event-Driven E-Commerce & Flash-Sale Platform

Full-stack multi-vendor marketplace built with **Python 3.13, FastAPI, PostgreSQL 16, Redis 7, Apache Kafka, Next.js (App Router), TypeScript, and Tailwind CSS**.

## Core Engineering Highlights
- **Flash-Sale Concurrency Control:** Atomic **Redis Lua Script** (`DECRBY` only if stock >= qty) + **Distributed Redis Lock** (`SET NX PX` + atomic Lua release) prevent overselling under high concurrency.
- **Database Integrity:** **ACID Transactions**, **Pessimistic Row Locking** (`SELECT ... FOR UPDATE`), and **Optimistic Locking** (`Product.version` with HTTP `409 Conflict` on stale writes).
- **Kafka + Transactional Outbox + Saga Pattern:** `OutboxEvent` rows are written in the same ACID transaction as orders, relayed to Kafka (`aiokafka`), and execute **Compensating Transactions** (automatically releasing reserved stock on payment failure).
- **Idempotent Checkout:** `Idempotency-Key` header prevents duplicate orders or double-charges on retries.
- **Strategy-Pattern Coupons & Vendor Analytics:** `SAVE20` / `FLAT25` discount strategies, denormalized ratings, live SSE order tracking (`/api/v1/orders/{id}/events`), and SQL-aggregated Vendor Revenue Analytics.

## Demo Credentials (Pre-Seeded)
- **Vendor Account:** `vendor@shopsphere.dev` / `VendorPass123!`
- **Coupons:** `SAVE20` (20% off $50+), `FLAT25` ($25 off $100+)
