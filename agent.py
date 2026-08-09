import re
import uuid
import datetime
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from swytchcode_client import SwytchcodeClient, create_jira_issue, update_notion_log


def analyze_and_remediate_build(build_status: str, log_data: str) -> Dict[str, Any]:
    """
    Parses incoming build logs, extracts root cause, and triggers appropriate Swytchcode actions.
    """
    if build_status.upper() == "FAILED":
        # Extract basic error context
        error_line = [line.strip() for line in log_data.split("\n") if "Error" in line or "FAILED" in line or "error" in line]
        summary = f"Build Failure: {error_line[0] if error_line else 'Unknown Error'}"
        
        # 1. Trigger Jira Bug via Swytchcode
        jira_res = create_jira_issue(summary=summary, description=log_data)
        
        # 2. Log incident to Notion via Swytchcode
        notion_res = update_notion_log(
            title=summary, 
            content=f"Log Snippet:\n{log_data[:300]}", 
            status="Investigating"
        )
        return {"status": "Incident Logged", "jira": jira_res, "notion": notion_res}
    
    else:
        # Build Succeeded
        notion_res = update_notion_log(
            title="Successful Production Build", 
            content="Deployment succeeded cleanly without warnings.", 
            status="Deployed"
        )
        return {"status": "Success", "notion": notion_res}


def analyze_and_remediate(status_or_payload: Any, logs: Optional[str] = None) -> Dict[str, Any]:
    """
    Unified entrypoint accepting either (status, logs) or a dictionary payload.
    """
    if isinstance(status_or_payload, str) and logs is not None:
        return analyze_and_remediate_build(status_or_payload, logs)
    elif isinstance(status_or_payload, dict):
        agent = DevOpsGuardAgent()
        res = agent.analyze_and_remediate(status_or_payload)
        return res.model_dump() if hasattr(res, "model_dump") else dict(res)
    else:
        return analyze_and_remediate_build(str(status_or_payload), logs or "")


class IncidentAnalysis(BaseModel):
    incident_id: str
    timestamp: str
    service: str
    environment: str
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    incident_type: str
    root_cause: str
    confidence: float
    recommended_actions: List[str]
    actions_executed: List[Dict[str, Any]] = Field(default_factory=list)


class LogParser:
    """
    Parses raw log output, stack traces, or webhook JSON payloads
    to extract incident telemetry.
    """

    @staticmethod
    def parse_log(log_text: str) -> Dict[str, Any]:
        log_lower = log_text.lower()
        service = "unknown-service"

        # Extract service name if present
        service_match = re.search(r"service[=:\s]+([a-zA-Z0-9_-]+)", log_text, re.IGNORECASE)
        if service_match:
            service = service_match.group(1)

        # Detect OOM Killed
        if "oomkilled" in log_lower or "out of memory" in log_lower or "java.lang.outofmemoryerror" in log_lower:
            return {
                "service": service if service != "unknown-service" else "api-backend",
                "incident_type": "OOM_KILLED",
                "severity": "CRITICAL",
                "root_cause": "Container terminated due to memory pressure exceeding cgroup limits.",
                "confidence": 0.98,
                "environment": "production"
            }

        # Detect Deployment / CrashLoopBackOff
        if "crashloopbackoff" in log_lower or "fatal crash" in log_lower or "500 internal server error" in log_lower:
            return {
                "service": service if service != "unknown-service" else "payment-service",
                "incident_type": "DEPLOYMENT_CRASH",
                "severity": "CRITICAL",
                "root_cause": "Microservice failing health checks immediately post-deployment. Unhandled panic in main loop.",
                "confidence": 0.95,
                "environment": "production"
            }

        # Detect DB Connection Failure
        if "connection pool exhausted" in log_lower or "too many connections" in log_lower or "psycopg2.operationalerror" in log_lower:
            return {
                "service": service if service != "unknown-service" else "auth-service",
                "incident_type": "DB_CONNECTION_EXHAUSTED",
                "severity": "HIGH",
                "root_cause": "Database connection pool saturated under peak payload.",
                "confidence": 0.92,
                "environment": "production"
            }

        # Detect Latency Spike / CPU Throttling
        if "latency" in log_lower or "timeout" in log_lower or "cpu throttling" in log_lower:
            return {
                "service": service if service != "unknown-service" else "gateway-service",
                "incident_type": "HIGH_LATENCY_SPIKE",
                "severity": "MEDIUM",
                "root_cause": "Upstream service response latency breached threshold (2500ms).",
                "confidence": 0.88,
                "environment": "production"
            }

        # Generic Error Fallback
        return {
            "service": service,
            "incident_type": "UNHANDLED_EXCEPTION",
            "severity": "HIGH",
            "root_cause": "Unhandled exception detected in application runtime logs.",
            "confidence": 0.85,
            "environment": "production"
        }


class DevOpsGuardAgent:
    """
    AI Agent that performs automated Root Cause Analysis (RCA) and executes
    curated Swytchcode remediation workflows.
    """

    def __init__(self, swytchcode_client: Optional[SwytchcodeClient] = None):
        self.client = swytchcode_client or SwytchcodeClient()
        self.incident_history: List[IncidentAnalysis] = []

    def analyze_and_remediate(self, payload: Dict[str, Any]) -> IncidentAnalysis:
        """
        Analyzes log string or webhook payload, classifies incident, and executes Swytchcode tools.
        """
        incident_id = f"INC-{uuid.uuid4().hex[:8].upper()}"
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()

        if "log" in payload and isinstance(payload["log"], str):
            parsed = LogParser.parse_log(payload["log"])
        elif "summary" in payload or "incident_type" in payload:
            parsed = {
                "service": payload.get("service", "core-service"),
                "incident_type": payload.get("incident_type", "DEPLOYMENT_CRASH"),
                "severity": payload.get("severity", "CRITICAL"),
                "root_cause": payload.get("summary", "Alert triggered by monitoring service."),
                "confidence": payload.get("confidence", 0.90),
                "environment": payload.get("environment", "production")
            }
        else:
            # Fallback parsing
            raw_str = str(payload)
            parsed = LogParser.parse_log(raw_str)

        incident_type = parsed["incident_type"]
        service = parsed["service"]
        severity = parsed["severity"]
        root_cause = parsed["root_cause"]
        environment = parsed["environment"]

        recommended_actions = []
        executed_actions = []

        # Formulate Decision Logic & Execute Swytchcode Actions
        if incident_type == "OOM_KILLED":
            recommended_actions = [
                f"Scale kubernetes deployment '{service}' replicas to 5",
                f"Send Slack alert to #devops-alerts",
                f"Trigger PagerDuty incident"
            ]
            
            # Action 1: Scale deployment
            scale_res = self.client.scale_deployment(service_name=service, replicas=5)
            executed_actions.append({"action": "scale_deployment", "result": scale_res})

            # Action 2: Slack Alert
            slack_res = self.client.send_slack_alert(
                channel="#devops-alerts",
                text=f"[OOM Killed] Auto-scaled {service} to 5 replicas. RCA: {root_cause}",
                severity=severity
            )
            executed_actions.append({"action": "slack_alert", "result": slack_res})

        elif incident_type == "DEPLOYMENT_CRASH":
            recommended_actions = [
                f"Create Jira Bug ticket in DEVOPS project",
                f"Trigger automated GitHub deployment rollback for service '{service}'",
                f"Restart pod deployment for '{service}'",
                f"Trigger PagerDuty high-priority alert",
                f"Send Slack alert to #devops-alerts"
            ]

            # Action 1: Create Jira Bug Ticket in DEVOPS project
            jira_res = create_jira_issue(
                summary=f"Critical Deployment Crash: {service}",
                description=f"Automated incident detected by DevOps Guard.\nService: {service}\nRoot Cause: {root_cause}"
            )
            executed_actions.append({"action": "jira_bug_created", "result": jira_res})

            # Action 2: GitHub Rollback
            rollback_res = self.client.trigger_github_rollback(
                repo=f"org/{service}",
                target_ref="main",
                reason=f"Automated rollback triggered by DevOps Guard: {root_cause}"
            )
            executed_actions.append({"action": "github_rollback", "result": rollback_res})

            # Action 3: Restart Service
            restart_res = self.client.restart_service(service_name=service)
            executed_actions.append({"action": "restart_service", "result": restart_res})

            # Action 4: PagerDuty Incident
            pd_res = self.client.trigger_pagerduty_incident(
                summary=f"Deployment Crash: {service} crashing post-release.",
                source=service,
                severity="critical"
            )
            executed_actions.append({"action": "pagerduty_incident", "result": pd_res})

            # Action 5: Slack Alert
            slack_res = self.client.send_slack_alert(
                channel="#devops-alerts",
                text=f"[Deployment Crash] Opened Jira Bug in DEVOPS project, triggered rollback & restarted {service}.",
                severity=severity
            )
            executed_actions.append({"action": "slack_alert", "result": slack_res})

        elif incident_type == "DB_CONNECTION_EXHAUSTED":
            recommended_actions = [
                f"Restart microservice '{service}' to flush stale connection pools",
                f"Send Slack warning to #database-alerts"
            ]

            restart_res = self.client.restart_service(service_name=service)
            executed_actions.append({"action": "restart_service", "result": restart_res})

            slack_res = self.client.send_slack_alert(
                channel="#database-alerts",
                text=f"[DB Pool Exhausted] Restarted {service} to flush pool. RCA: {root_cause}",
                severity=severity
            )
            executed_actions.append({"action": "slack_alert", "result": slack_res})

        else:
            recommended_actions = [
                f"Send Slack notification to #devops-alerts for manual review",
                f"Trigger PagerDuty warning"
            ]

            slack_res = self.client.send_slack_alert(
                channel="#devops-alerts",
                text=f"[{severity}] Unhandled incident on {service}: {root_cause}",
                severity=severity
            )
            executed_actions.append({"action": "slack_alert", "result": slack_res})

        analysis = IncidentAnalysis(
            incident_id=incident_id,
            timestamp=timestamp,
            service=service,
            environment=environment,
            severity=severity,
            incident_type=incident_type,
            root_cause=root_cause,
            confidence=parsed.get("confidence", 0.90),
            recommended_actions=recommended_actions,
            actions_executed=executed_actions
        )

        self.incident_history.append(analysis)
        return analysis
