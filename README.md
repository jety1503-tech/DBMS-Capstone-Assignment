# FinTrack – Hierarchical Finance Management System

MongoDB-powered, multi-user, role-based finance platform.
Stack: **React + Vite + Tailwind CSS + Recharts** (dark glassmorphism UI) · **FastAPI + PyMongo** · **MongoDB 7 replica set** · JWT + bcrypt.

Five-level hierarchy: Super Admin → Admin → Manager → Supervisor → Member.
Every permission is enforced in the backend (role, `parentUserId`, `hierarchyPath`).

## 1. Start MongoDB as a replica set (needed for transactions)

Option A – Docker (easiest):
```
docker compose up -d
```
Option B – local mongod (no Docker):
```
mongod --replSet rs0 --dbpath <empty-folder>
mongosh --eval "rs.initiate({_id:'rs0',members:[{_id:0,host:'localhost:27017'}]})"
```
Option C – MongoDB Atlas free cluster: copy its connection string into `MONGO_URI` (Atlas is already a replica set).

## 2. Backend

```
cd backend
python -m venv venv
venv\Scripts\activate          # Windows      (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env         # macOS/Linux: cp .env.example .env
python seed.py                 # loads ~785 documents
uvicorn app.main:app --reload --port 8000
```
API docs (Swagger): http://localhost:8000/docs

## 3. Frontend

```
cd frontend
npm install
npm run dev
```
Open http://localhost:5173

## 4. Demo logins (password for all: `Password@123`)

| Role | Email |
|---|---|
| Super Admin | superadmin@fintrack.com |
| Admin | admin1@fintrack.com (admin2 …) |
| Manager | manager1@fintrack.com (manager2 … 4) |
| Supervisor | supervisor1@fintrack.com (… 8) |
| Member | member1@fintrack.com (… 35) |

## 5. Extra scripts

* `python tests/security_demo.py` – runs ~45 PASS/FAIL checks (invalid input, unauthorized access, rollback, approval limits). API must be running.
* `python optimization_demo.py` – explain("executionStats") comparison, saved to `optimization_results.json`.
* `python seed.py --bulk 50000` – adds 50,000 extra transactions so index timings are visible; `python seed.py --remove-bulk` removes them.
* `mongo_queries.js` – copy/paste queries for MongoDB Compass or mongosh.

## 6. Where each concept lives

| Concept | File |
|---|---|
| Collections, JSON-schema validation, indexes (unique, compound, multikey, TTL) | `backend/app/db.py` |
| Hierarchy, JWT, bcrypt, permission checks | `backend/app/security.py`, `constants.py`, `routers/users.py` |
| Multi-document transaction `transfer_funds()` | `backend/app/services.py` |
| `approve_expense()`, approval limits and escalation | `backend/app/services.py` |
| Aggregation pipelines ($match $group $project $sort $limit $lookup $unwind) | `backend/app/routers/analytics.py`, `approvals.py` |
| Change-stream trigger | `backend/app/triggers.py` |
| Audit logs and notifications | `backend/app/utils.py`, `routers/activity.py` |
| explain("executionStats") | `backend/app/routers/optimization.py` |
| Data generation with Faker | `backend/seed.py` |

Money is stored as floating point numbers rounded to 2 decimals, which is fine for a coursework project. A production system would use Decimal128.
