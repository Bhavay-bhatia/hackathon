# DevOps Guard 🛡️⚡
> **Autonomous AI DevOps Guardrail & Remediation Engine powered by Swytchcode**

DevOps Guard is an intelligent, self-healing incident response agent. It intercepts system crash logs, monitoring alerts, and CI/CD webhooks, performs instantaneous Root Cause Analysis (RCA), and automatically executes guardrail remediation workflows via the **Swytchcode Execution Engine**.

---

## 🚀 Key Features

- **Automated Root Cause Analysis (RCA)**: Parses stack traces, OOM signals, 500 server crashes, and database connection pool exhaustion.
- **Swytchcode Integration Engine**: Wraps Swytchcode CLI & API integrations (`swytchcode exec`) for deterministic, policy-guarded API execution.
- **Autonomous Remediation**:
  - **Auto-Scale Deployments**: Dynamically scales Kubernetes replicas during traffic spikes or OOM crashes.
  - **Git Rollbacks**: Dispatches automated GitHub Actions rollback workflows when a post-release crash is detected.
  - **Service Restarts**: Restarts unhealthy pod deployments to flush stale connection pools.
  - **Multi-channel Alerting**: Sends structured incident notifications to Slack (`#devops-alerts`) and opens PagerDuty incidents.
- **Dual Mode Interface**:
  - **REST Webhook Listener**: FastAPI server for webhooks from GitHub, Datadog, Prometheus, or PagerDuty.
  - **CLI Tool**: Instant terminal command-line tool to analyze log files locally.

---

## 📐 System Architecture

```mermaid
flowchart TD
    subgraph Ingestion ["1. Incident Ingestion"]
        A[GitHub / Datadog / Prometheus Webhook] -->|POST /webhook/alert| B[FastAPI Webhook Server]
        CL[Local Log File / CLI Input] -->|python main.py analyze| B
    end

    subgraph Intelligence ["2. AI Guard Agent"]
        B --> C[LogParser]
        C --> D[DevOpsGuardAgent]
        D -->|RCA & Severity Assessment| E{Decision Engine}
    end

    subgraph Execution ["3. Swytchcode Kernel Execution Engine"]
        E -->|Scale Deployment| F[Swytchcode Client]
        E -->|Trigger Rollback| F
        E -->|Post Slack Alert| F
        E -->|PagerDuty Incident| F
        F -->|swytchcode exec| G[Swytchcode Kernel]
    end

    subgraph Targets ["4. Remediation Targets"]
        G --> H[Slack API]
        G --> I[PagerDuty API]
        G --> J[GitHub Actions API]
        G --> K[Kubernetes Cluster]
    end
```

---

## 🛠️ Project Structure

```text
devops-guard/
├── main.py              # FastAPI webhook listener & CLI entrypoint
├── agent.py             # Log parsing & AI decision logic
├── swytchcode_client.py # Swytchcode SDK & CLI integration wrappers
├── requirements.txt     # Python dependencies
└── README.md            # Hackathon documentation
```

---

## 📦 Installation & Setup

### 1. Prerequisites
- Python 3.9+ installed
- Swytchcode CLI installed (`swytchcode`) and authenticated (`swytchcode login`)

### 2. Setup Virtual Environment
```bash
# Navigate to directory
cd devops-guard

# Create & activate virtual environment
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\Activate.ps1

# Linux / macOS
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Environment Variables (Optional)
If running against production APIs, configure your Swytchcode API Key:
```powershell
$env:SWYTCHCODE_API_KEY="your_swytchcode_api_key"
```
*(If unset, DevOps Guard automatically executes in `--demo` mode using Swytchcode's offline-capable kernel mode).*

---

## 🚦 Usage

### Running the Webhook Server (FastAPI)
```bash
python main.py serve --port 8000
```
- Open Interactive API Docs: `http://127.0.0.1:8000/docs`

### Triggering Demo Incidents
You can test the agent and Swytchcode execution instantly:

```bash
# Trigger Out-Of-Memory (OOM) Incident Demo
curl -X POST http://127.0.0.1:8000/demo/trigger/oom

# Trigger Deployment Crash Incident Demo
curl -X POST http://127.0.0.1:8000/demo/trigger/crash

# Trigger Database Connection Exhaustion Demo
curl -X POST http://127.0.0.1:8000/demo/trigger/db
```

### CLI Log Analysis Mode
To analyze a log file directly from your terminal:
```bash
python main.py analyze --text "FATAL ERROR: Container backend-api terminated (OOMKilled). Memory usage reached 2048MiB threshold."
```

---

## 🔌 Swytchcode Integrations Used

| Swytchcode Canonical ID | Purpose | Action Executed |
| :--- | :--- | :--- |
| `slack.chat.postMessage` | Notification | Posts structured incident alerts to Slack `#devops-alerts`. |
| `pagerduty.incidents.create` | Incident Management | Triggers PagerDuty alerts for critical service disruptions. |
| `github.actions.dispatchWorkflow` | CI/CD Rollback | Dispatches automated deployment rollback workflows on GitHub. |
| `kubernetes.deployments.scale` | Infrastructure Scaling | Scales Kubernetes pod replicas to handle peak loads or OOMs. |
| `kubernetes.deployments.restart` | Service Recovery | Restarts failing microservices to flush stale connection pools. |

---

## 📜 License
MIT License. Built for the Swytchcode Hackathon 🚀
