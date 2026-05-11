# Hybrid Soccer Data Pipeline (Batch + Stream Processing)
### 📊 Data Engineering Systems - Academic Final Project

---

### 👥 Group Members & Registration Numbers

| Group Member Name | Registration Number | Core Area of Responsibility |
| :--- | :--- | :--- |
| **Mian Arqam** | `2022294` | Batch Pipeline (PySpark ETL) & Data Modeling (PostgreSQL Star Schema) |
| **Assad Ali** | `2022119` | Real-time Streaming Consumer, Message Broker Setup (Redpanda) & DataOps |
| **Ayyan Ali Qadir** | `2022129` | Unified Web Dashboard Layer (FastAPI API + React SPA, WebGL Particles) |

---

## ⚽ Project Overview (What It Is Doing)
The **Hybrid Soccer Data Engineering Platform** is an enterprise-grade big data analytics system designed to process, consolidate, and visualize soccer matches in real-time. It handles both massive historical scale and high-frequency live event feeds using a state-of-the-art **Lambda-style data architecture**.

### 1. Batch Processing Path (Historical Analytics)
*   **Data Size**: $15,000+$ matches across historical Premier League (England), La Liga (Spain), Ligue 1 (France), and UEFA Champions League (UCL).
*   **Engine**: **Apache PySpark**.
*   **Operation**: PySpark extracts raw CSV files, performs data cleansing, filters duplicates via SHA-256 unique match composite IDs, translates inconsistent team names using a centralized alias mapping file (`config/team_aliases.csv`), and merges clean records into a star schema hosted in the PostgreSQL Data Warehouse.
*   **Analytical Views**: Employs advanced SQL Window Functions (`ROW_NUMBER() OVER(...)`, and cumulative `SUM()` / `AVG()` over rolling frames of `4 PRECEDING AND CURRENT ROW`) to compute running league forms and sliding point metrics.

### 2. Stream Processing Path (Real-Time Live Events)
*   **Message Broker**: **Redpanda** (a lightweight, ultra-fast C++ containerized alternative to Apache Kafka).
*   **Telemetry Simulator**: Publishes raw match events (`match_start`, `goal`, `shot`, `card`, `foul`, `match_end`) containing millisecond timestamps, action minutes, active team roles, and player metrics.
*   **Streaming Consumer**: Processes streaming partitions continuously. On `goal` events, it updates running estimates via atomic database `UPSERT` statements, rendering live score changes on the dashboards with sub-second latencies ($<150\text{ms}$).

---

## 📐 System Architecture Diagram

```
[Historical CSVs] ----> PySpark Batch ETL Job ----> [PostgreSQL Warehouse] <----+
(leagues & ucl)        (Normalization & Cleansing)     (Star Schema core)     |
                                                                              | (Upsert / Log)
[Live Event Feed] ----> Redpanda (Kafka Broker) ---> Python Stream Consumer --+
(JSON telemetry)       (Topic: live-match-events)    (Running Aggregations)
                                                                              
                                                                              
                      +--- [FastAPI Unified Server (Port 8090)] <-------------+
                      |    (Exposes REST API & Hosts Bundled Web UI)
                      v
      +-----------------------------------------+
      |       STUNNING FRONTEND INTERFACES      |
      |                                         |
      | [React Control Room (Port 8090)]        | [Streamlit Audit Engine (Port 8501)]
      | - Live Event Logs (Event-Driven)        | - Staging vs Core Row Auditing
      | - Interactive Charts (Recharts)         | - Schema Integrity Verifications
      | - WebGL Fluid Physics trailing cursor   | - Database Relation Footprint Metrics
      +-----------------------------------------+
```

---

## 🚀 How to Run the Project (Step-by-Step)

We have created **single-click launcher command scripts** for Windows to run all aspects of this platform cleanly!

### Prerequisites:
1.  **Docker Desktop** (Make sure Docker is active and running).
2.  **Python 3.10+** (Python 3.11 is recommended).
3.  **Java 17** (required by Spark).
4.  **Node.js 18+** (`npm` is required to compile React).

---

### Step 1: Clone and Set Up Environment Config
Copy the environment template to create your local variables:
```powershell
copy .env.example .env
```

### Step 2: Launch Database Infrastructure
Start PostgreSQL 15 and Redpanda containers via Docker Compose:
```powershell
.\start-db.cmd
```
*(This will automatically download and start your operational relational tables and Redpanda message topic controllers).*

### Step 3: Download Raw Match Datasets
Download the raw soccer dataset from archives:
```powershell
.venv\Scripts\python scripts\download_raw_data.py
```

### Step 4: Execute Batch PySpark ETL Pipeline
Run the PySpark historical processing script to populate your clean PostgreSQL star schema dimensions and fact tables:
```powershell
.\run-batch.cmd
```
*(This script downloads the required PostgreSQL JDBC driver, spins up a local Spark instance, cleanses the data, and writes to PostgreSQL).*

### Step 5: Start Streaming Simulation & Consumer
Launch the continuous real-time Kafka event producer and streaming consumer:
```powershell
.\run-streaming.cmd
```
*(This starts two terminal windows: one simulating live match event streams, and another consuming events and updating Postgres metrics).*

### Step 6: Launch Web Experience & DataOps Audits
Launch the integrated serving layer containing the Single-Port React app, FastAPI API, and Streamlit Operations audit:
```powershell
.\run-web.cmd
```
This script displays an interactive menu:
*   **Select `[1]` (FastAPI + React Single Port)**: Builds the optimized React frontend and serves both API and UI together in a single command console on: **`http://127.0.0.1:8090/`**.
*   **Select `[3]` (Streamlit Dashboard)**: Launches your administrator and DataOps health dashboard on **`http://localhost:8501/`** to monitor table schemas, row growth, and pipeline delay parameters.

---

## 🏆 Key Architectural Features

### 🌟 1. WebGL Fluid Particles Cursor Trail
The main React Control Room incorporates interactive **WebGL fluid shader tracking** that paints stunning, responsive indigo waves (`#A855F7`) echoing user clicks and mouse trails across analytical cards and charts.

### 🌟 2. DataOps Schema & Lineage Monitor
The Streamlit application contains a dedicated **DataOps Auditing Console** ensuring pipeline reliability:
*   Checks schema alignment between transactional endpoints.
*   Asserts row-count consistency (proving zero data loss from raw CSV down to dimensional tables).
*   Tracks physical Postgres heap sizing, index growth, and table indices.

### 🌟 3. Single-Command Serving Model
Bridges backend routes and front-end static bundles together on a single server port (`8090`), avoiding any cross-origin proxy configuration problems (`CORS`) and simplifying production deployment!
