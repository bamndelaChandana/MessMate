# MessMate — Smart Hostel Dining Experience

**MessMate** is a full-stack hostel mess feedback and real-time analytics platform built with **Python, Flask, SQLite (WAL mode), Chart.js, Lucide Icons, and Python Multiprocessing**. It replaces manual suggestion boxes with a sleek food-tech SaaS experience featuring separate Student and Admin portals, live charts, CSV reporting, smart low-rating alerts, and an isolated background analytics worker process.

---

## Table of Contents

1. [Problem Statement](#problem-statement)
2. [Objectives](#objectives)
3. [Key Features](#key-features)
4. [Technology Stack](#technology-stack)
5. [System Architecture](#system-architecture)
6. [Database Design](#database-design)
7. [Multiprocessing & Synchronization](#multiprocessing--synchronization)
8. [Project Structure](#project-structure)
9. [Installation & Running Locally](#installation--running-locally)
10. [Demo Login Credentials](#demo-login-credentials)
11. [Screenshots](#screenshots)
12. [Interview Demonstration Guide](#interview-demonstration-guide)
13. [Future Enhancements](#future-enhancements)

---

## Problem Statement

Hostel mess committees often rely on paper registers, WhatsApp polls, or sporadic complaints to evaluate food quality. These approaches suffer from:
- Delayed or zero visibility into which specific meals (breakfast, lunch, dinner) are underperforming.
- No protection against duplicate or out-of-date submissions.
- Zero historical trend tracking to verify whether menu changes actually improved satisfaction.
- No automated alerting when sudden food quality drops happen.

## Objectives

- Deliver a frictionless, mobile-friendly meal rating experience students actually enjoy using.
- Provide administrators with live, database-backed analytics across daily and historical cycles.
- Enforce role-based authentication, password hashing, CSRF protection, and strict duplicate prevention.
- Demonstrate real **OS concurrency concepts** (`Process`, `Queue`, `Lock`, `Value`, `Event`) safely inside a production-style Flask application.

---

## Key Features

### Public Landing Page (`/`)
- Modern midnight-navy glassmorphic SaaS design with electric violet and cyan accents.
- Live dining stats and active meal window badge pulled directly from SQLite.
- Feature bento grid, today's meal showcase, 3-step workflow, and concurrency architecture diagram.
- Persistent **Dark / Light Mode** toggle.

### Student Portal (`/student/dashboard`)
- Personalized welcome banner, daily progress tracker (`x / 3` meals rated), overall mess satisfaction score, and feedback streak counter.
- Interactive **Breakfast, Lunch, and Dinner** cards with bespoke food photography, today's menu items, serve window status, and live meal average.
- 1–5 star rating picker with hover captions, quick mood tag chips (`Tasty`, `Fresh & Hot`, `Too Oily`, `Cold`, etc.), character-counted comment box, and confetti/checkmark success animation.
- **Duplicate Prevention**: strictly prevents multiple submissions for the same `(student, meal, date)` both in the UI and via a SQLite `UNIQUE` constraint (returns HTTP `409`).
- **Date Validation**: server enforces today's feedback cycle only (past/future dates rejected with HTTP `400`).
- Full searchable **Feedback History**, **7-Day Weekly Menu**, **Notifications Drawer**, and **Profile & Password Security** settings.
- Self-registration page (`/student/register`).

### Admin Analytics Console (`/admin/dashboard`)
- Real-time KPI cards: Registered Students, Total Submissions, Overall Satisfaction, Sentiment Index, and Today's Rating with delta vs. yesterday.
- Meal-wise insight bars plus **Highest-Rated** and **Lowest-Rated** meal detection.
- **4 Interactive Chart.js Visualizations** (all backed by live SQLite queries):
  1. **Trend Line + Volume Chart** (toggleable `7D` / `14D` / `30D`)
  2. **Rating Distribution Doughnut Chart** (`1★` to `5★`)
  3. **Breakfast vs Lunch vs Dinner Comparison Line Chart**
  4. **Meal-Wise Average Bar Chart**
- **Auto-Refresh Polling** every 8 seconds with Live/Pause toggle and manual sync button.
- **Non-Destructive Daily Reset**: switch smoothly between **Today's Cycle** and **All Historical Data** without ever deleting past feedback.
- **Feedback Explorer** with search, date, meal, and rating filters.
- **One-Click CSV Export** respecting active filters (`/api/admin/export-csv`).
- **Live Worker Monitor** displaying OS PID, queue depth, processed count, latency (ms), recent task log, and a **"Run Full Analytics Sync"** trigger button.
- **Admin Alerts Drawer** automatically populated when the worker detects 1-star reviews or dipping meal averages.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.10+, Flask 3.x (modular Blueprints) |
| Database | SQLite 3 with WAL mode & Foreign Keys |
| Concurrency | Python `multiprocessing` (`Process`, `Queue`, `Lock`, `Value`, `Event`) |
| Frontend | HTML5, CSS3 (custom glassmorphism design system), Vanilla ES6 JavaScript |
| Charts | Chart.js 4.4 |
| Icons | Lucide Icons |
| Security | Werkzeug password hashing, session RBAC, CSRF tokens, parameterized SQL |

---

## System Architecture

```mermaid
flowchart LR
    S["Student Browser"] -->|POST /api/student/feedback| F["Flask Web Server (Blueprints)"]
    A["Admin Browser"] -->|GET /api/admin/overview| F
    F -->|Parameterized Txns| DB[("SQLite (WAL Mode)")]
    F -->|task_queue.put(task)| Q["multiprocessing.Queue (IPC)"]
    Q --> W["Analytics Worker Process (PID)"]
    W -->|db_lock + BEGIN IMMEDIATE| DB
    W -->|stats_lock| M["Shared multiprocessing.Value Metrics"]
    M --> F
```

---

## Database Design

Located at `instance/messmate.db` (auto-created and seeded on first startup):

| Table | Purpose | Key Constraints |
|---|---|---|
| `students` | Registered hostel students | `UNIQUE(roll_no)`, `UNIQUE(email)`, hashed password |
| `admins` | Mess administrators & wardens | `UNIQUE(username)`, `UNIQUE(email)`, hashed password |
| `feedback` | Raw meal ratings & comments | `FOREIGN KEY(student_id)`, `CHECK(rating BETWEEN 1 AND 5)`, `CHECK(meal_type IN ...)`, `UNIQUE(student_id, meal_type, feedback_date)` |
| `analytics_snapshots` | Pre-aggregated daily meal metrics & sentiment | `UNIQUE(snapshot_date, meal_type)` |
| `processed_tasks` | Audit log of background worker jobs | `UNIQUE(task_id)`, `FOREIGN KEY(feedback_id)` |
| `meal_menus` | Weekly Mon–Sun mess menu & calorie info | `UNIQUE(day_of_week, meal_type)` |
| `notifications` | Admin low-rating alerts & student updates | `CHECK(audience IN ('admin', 'student'))` |

All historical feedback is permanently retained. Daily resets simply filter views and submission eligibility by the current server date (`YYYY-MM-DD`).

---

## Multiprocessing & Synchronization

Implemented cleanly in [`workers/analytics_worker.py`](workers/analytics_worker.py):

1. **Separate OS Process (`multiprocessing.Process`)**:
   - Uses `mp.get_context("spawn")` for cross-platform safety (Windows, macOS, Linux).
   - Decouples sentiment scoring, distribution recomputation, and alert generation from HTTP request latency.
2. **Inter-Process Communication (`multiprocessing.Queue`)**:
   - Flask enqueues structured task payloads (`PROCESS_FEEDBACK`, `RECOMPUTE_DAILY`) whenever a student submits feedback or an admin requests a full sync.
3. **Mutual Exclusion (`multiprocessing.Lock`)**:
   - `stats_lock` guards shared memory counters (`multiprocessing.Value`: `worker_pid`, `processed_count`, `failed_count`, `enqueued_count`, `last_latency_ms`, `last_heartbeat`).
   - `db_lock` serializes analytics snapshot writes from worker process(es), paired with SQLite **WAL mode** and explicit **`BEGIN IMMEDIATE`** transactions.
4. **Graceful Lifecycle & Reload Protection**:
   - `multiprocessing.Event` + poison-pill sentinel (`None`) ensure clean worker termination on shutdown (`atexit`).
   - Guards against duplicate workers during Flask debug reloads by checking `WERKZEUG_RUN_MAIN` and maintaining an exclusive PID lock file (`instance/worker.lock`).

---

## Project Structure

```text
messmate/
├── app.py                     # Application factory & safe worker startup
├── config.py                  # Config, meal windows, security & worker settings
├── database.py                # SQLite WAL helpers, schema & realistic 14-day seed
├── requirements.txt           # Minimal dependencies (Flask, Werkzeug)
├── README.md                  # Full documentation & interview guide
├── models/
│   ├── user_model.py          # Student & admin queries
│   └── feedback_model.py      # Feedback, menu, history, notifications & task queries
├── routes/
│   ├── public.py              # Landing page & /api/health
│   ├── auth.py                # Student/admin login, registration & logout
│   ├── student.py             # Student dashboard, submission, profile & history APIs
│   └── admin.py               # Admin dashboard, analytics, CSV export & worker APIs
├── services/
│   ├── security.py            # CSRF verification, RBAC decorators, validators
│   ├── meal_service.py        # Active meal detection & daily-cycle checks
│   └── analytics_service.py   # Chart.js aggregations & CSV report generation
├── workers/
│   └── analytics_worker.py    # Spawn-safe multiprocessing worker & manager
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── student_login.html
│   ├── student_register.html
│   ├── admin_login.html
│   ├── student_dashboard.html
│   ├── admin_dashboard.html
│   └── errors/ (404.html, 500.html)
├── static/
│   ├── css/style.css          # Dark/Light glassmorphic design system
│   ├── js/app.js              # Theme toggle, toasts, drawer, confetti
│   ├── js/student.js          # Star picker, quick tags, AJAX submit, profile
│   ├── js/admin.js            # 4 Chart.js charts, live polling, filters, worker UI
│   └── images/                # Food photography assets
└── instance/                  # SQLite database, secret key, worker PID lock
```

---

## Installation & Running Locally

### Prerequisites
- Python **3.10+** (verified on Python 3.14.3 on Windows)

### Setup & Launch

```bash
cd messmate
pip install -r requirements.txt
python app.py
```

Open your browser to: **http://127.0.0.1:5000**

### Optional Environment Variables

| Variable | Default | Description |
|---|---|---|
| `MESSMATE_PORT` | `5000` | Port for the Flask server |
| `MESSMATE_DEBUG` | `0` | Set to `1` for debug mode with reloader guard |
| `MESSMATE_STRICT_MEAL_LOCK` | `0` | Set to `1` to lock upcoming meal cards until their serve window begins |
| `MESSMATE_ENABLE_WORKER` | `1` | Set to `0` to disable background worker spawning |
| `MESSMATE_SECRET_KEY` | auto-generated | Custom secret key (otherwise persisted securely in `instance/.secret_key`) |

---

## Demo Login Credentials

> All login pages include **one-click demo fill buttons** for effortless presentations.

| Role | Login Identifier | Password | Notes |
|---|---|---|---|
| **Student** | `aarav@messmate.edu` (or `CS2024001`) | `Student@123` | Breakfast pre-rated today; **Lunch & Dinner open** to test live submission & duplicate blocking! |
| **Student** | `diya@messmate.edu` (or `CS2024002`) | `Student@123` | **All 3 meals open** today |
| **Admin** | `admin` | `Admin@123` | Chief Mess Administrator |
| **Warden** | `warden` | `Warden@123` | Hostel Warden |

---

## Screenshots

Add screenshots of your running deployment here for GitHub/portfolio showcases:

- `docs/landing-page.png` — Hero section, live meal pulse, and glassmorphic feature grid
- `docs/student-dashboard.png` — Today's Breakfast/Lunch/Dinner cards with interactive star picker
- `docs/admin-analytics.png` — Real-time Chart.js executive dashboard & filters
- `docs/worker-console.png` — Live multiprocessing PID, queue depth, and task audit log

---

## Interview Demonstration Guide

### 3-Minute Live Demo Flow
1. **Landing Page (20s)**: Highlight the live cycle indicator, food photography, dark/light toggle, and architecture diagram.
2. **Student Flow (60s)**: Sign in as `aarav@messmate.edu` (one-click fill). Point out Breakfast is **already locked** (duplicate prevention!). Submit a **Lunch** rating with quick tags + comment and show the confetti animation and queued worker task ID badge.
3. **Admin Analytics (60s)**: Sign in as `admin`. Show that Lunch rating updated live in the KPIs, **4 Chart.js visualizations**, and **Feedback Explorer**. Toggle **Today's Cycle** vs **All History** to prove historical data is preserved, then click **Export CSV**.
4. **Multiprocessing Console (40s)**: Open **Live Worker Monitor**. Point out the **Worker OS PID is different from Parent PID**, click **Run Full Analytics Sync**, and watch a new `RECOMPUTE_DAILY` task appear in `processed_tasks` with millisecond latency.

### Common Interview Questions & Concise Answers
- **Why `multiprocessing` instead of `threading`?**
  True parallelism across CPU cores without Python's GIL blocking CPU work like sentiment scoring/aggregation, plus process-level fault isolation from web requests.
- **How do you prevent SQLite "database is locked" errors?**
  Three layers: `PRAGMA journal_mode=WAL` (readers don't block writers), `multiprocessing.Lock` (`db_lock`) serializing worker writes, and explicit `BEGIN IMMEDIATE` transactions with a 15-second `busy_timeout`.
- **How do you avoid duplicate workers during Flask reload?**
  We guard spawning with `os.environ.get("WERKZEUG_RUN_MAIN") == "true"` in debug mode AND acquire an exclusive PID lock file (`instance/worker.lock`).
- **How is duplicate feedback prevented?**
  Both in the UI (locking rated cards) and authoritatively at the database layer via `UNIQUE(student_id, meal_type, feedback_date)`, returning HTTP `409 Conflict` if raced.

---

## Future Enhancements

- Automated PDF/email weekly digest reports sent to hostel wardens.
- QR code posters at dining hall counters linking straight to the active meal rating card.
- Optional ML/transformer sentiment classification & food-waste prediction.
- Multi-hostel tenant support for larger university campuses.
- Deployment with Gunicorn/Waitress and PostgreSQL for large-scale concurrency.
