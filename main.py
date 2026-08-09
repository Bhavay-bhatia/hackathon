import argparse
import json
import os
import sys
from typing import Dict, Any, Optional
from fastapi import FastAPI, HTTPException, Body, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import uvicorn

from agent import DevOpsGuardAgent, IncidentAnalysis
from swytchcode_client import SwytchcodeClient

app = FastAPI(
    title="DevOps Guard AI",
    description="Autonomous Incident Guardrail & Remediation Engine powered by Swytchcode",
    version="1.0.0"
)

# Shared Agent Instance
swytch_client = SwytchcodeClient()
guard_agent = DevOpsGuardAgent(swytchcode_client=swytch_client)


class LogAnalysisRequest(BaseModel):
    log: Optional[str] = Field(None, description="Raw log text or stack trace string")
    service: Optional[str] = Field(None, description="Target service name")
    incident_type: Optional[str] = Field(None, description="Incident classification type")
    summary: Optional[str] = Field(None, description="Incident summary or alert title")
    severity: Optional[str] = Field(None, description="Severity rating: CRITICAL, HIGH, MEDIUM, LOW")
    environment: Optional[str] = Field("production", description="Deployment environment")


class BuildStatusRequest(BaseModel):
    build_status: str = Field(..., description="Build status: FAILED or SUCCESS")
    log_data: str = Field(..., description="Raw build log contents")


class WebhookPayload(BaseModel):
    status: str = Field(..., description="Build status: FAILED or SUCCESS")
    build_id: str = Field("BUILD-101", description="Unique build identifier")
    logs: str = Field(..., description="Raw build logs content")


class GitHubWebhookPayload(BaseModel):
    event: str = Field("workflow_run", description="GitHub event type: workflow_run, push, deployment_status")
    repository: str = Field("org/repo", description="Repository full name (owner/repo)")
    action: Optional[str] = Field("completed", description="Action state")
    conclusion: Optional[str] = Field("failure", description="Conclusion: success, failure, cancelled")
    branch: Optional[str] = Field("main", description="Branch reference")
    commit_sha: Optional[str] = Field("a1b2c3d4", description="Commit SHA hash")
    log_output: Optional[str] = Field(None, description="Optional build/workflow log snippet")


class NetlifyWebhookPayload(BaseModel):
    event: str = Field("deploy-failed", description="Netlify event type: deploy-failed, deploy-succeeded, deploy-building")
    site_id: str = Field("site-12345", description="Netlify site ID")
    site_name: Optional[str] = Field("devops-guard-app", description="Netlify site name")
    deploy_id: Optional[str] = Field("deploy-999", description="Deploy ID")
    error_message: Optional[str] = Field("Build script exited with non-zero status 1", description="Error message if failed")
    context: Optional[str] = Field("production", description="Deploy context: production, deploy-preview")


@app.get("/")
def read_root():
    """
    Root endpoint returning service status & Swytchcode configuration state.
    """
    return {
        "status": "online",
        "system": "DevOps Guard AI",
        "swytchcode_cli_detected": swytch_client.cli_path is not None,
        "mode": "demo" if swytch_client.demo_mode else "production",
        "version": "1.0.0",
        "endpoints": {
            "health": "/",
            "webhook_alert": "/webhook/alert",
            "webhook_build": "/webhook/build",
            "webhook_github": "/webhook/github",
            "webhook_netlify": "/webhook/netlify",
            "analyze": "/analyze",
            "incidents": "/incidents",
            "demo_trigger": "/demo/trigger"
        }
    }


@app.post("/webhook/build")
def webhook_build(request: BuildStatusRequest):
    """
    Receives CI/CD build status webhooks, extracts root cause, and dispatches Jira + Notion actions via Swytchcode.
    """
    from agent import analyze_and_remediate_build
    return analyze_and_remediate_build(request.build_status, request.log_data)


@app.post("/webhook/build-event")
def handle_build_event(payload: WebhookPayload):
    """
    Receives build event webhooks, performs log analysis, and triggers Jira & Notion remediation workflows via Swytchcode.
    """
    from agent import analyze_and_remediate
    result = analyze_and_remediate(payload.status, payload.logs)
    return {
        "build_id": payload.build_id,
        "result": result
    }


@app.post("/webhook/github")
async def webhook_github(request: Request):
    """
    Receives live or simulated GitHub Webhooks (workflow_run, push, ping).
    On CI/CD test failure or push crash, extracts logs and automatically triggers Jira Bug + Notion + GitHub Rollback via Swytchcode.
    """
    from agent import analyze_and_remediate_build

    try:
        body = await request.json()
    except Exception:
        body = {}

    # Handle GitHub Ping / Handshake Event
    if "zen" in body or "hook_id" in body and "workflow_run" not in body:
        return {"status": "GitHub Webhook Ping Received Successfully"}

    # Extract repository name
    repo_name = body.get("repository", {}).get("full_name", "my-org/core-service") if isinstance(body.get("repository"), dict) else str(body.get("repository", "my-org/core-service"))

    # Check workflow_run event
    workflow_run = body.get("workflow_run", {})
    conclusion = workflow_run.get("conclusion") or body.get("conclusion") or body.get("action")
    branch = workflow_run.get("head_branch") or body.get("branch", "main")
    commit_sha = (workflow_run.get("head_sha") or body.get("commit_sha", "d3f4a5b6c7"))[:7]

    # Detect failure or test error
    is_failed = conclusion in ["failure", "timed_out", "action_required"] or body.get("status") == "FAILED"
    status_str = "FAILED" if is_failed else "SUCCESS"

    log_data = body.get("log_output") or f"GitHub Workflow failure on repository {repo_name} (branch: {branch}, commit: {commit_sha}).\nError: Unit/Integration tests failed during automated CI pipeline."

    remediation = analyze_and_remediate_build(status_str, log_data)

    if is_failed:
        rollback_res = swytch_client.trigger_github_rollback(
            repo=repo_name,
            target_ref=branch,
            reason=f"Automated rollback triggered by GitHub webhook failure on commit {commit_sha}"
        )
        remediation["github_rollback"] = rollback_res

    return {
        "event_source": "github",
        "repository": repo_name,
        "conclusion": conclusion or status_str,
        "remediation": remediation
    }


@app.post("/webhook/netlify")
def webhook_netlify(payload: NetlifyWebhookPayload):
    """
    Receives simulated or live Netlify deployment webhooks.
    Triggers Netlify deployment restoration, Notion logging, and Jira tickets via Swytchcode on failure.
    """
    from integrations import rollback_netlify_deploy, create_jira_issue, update_notion_log

    is_failed = "fail" in payload.event.lower() or payload.error_message is not None
    
    if is_failed:
        err_msg = payload.error_message or "Deploy failed in Netlify build environment"
        jira_res = create_jira_issue(
            summary=f"Netlify Deploy Failed: {payload.site_name} ({payload.site_id})",
            description=f"Deploy ID: {payload.deploy_id}\nError: {err_msg}\nContext: {payload.context}"
        )
        notion_res = update_notion_log(
            title=f"Netlify Deploy Failure - {payload.site_name}",
            content=f"Deploy ID: {payload.deploy_id}\nContext: {payload.context}\nError: {err_msg}",
            status="Investigating"
        )
        rollback_res = rollback_netlify_deploy(
            site_id=payload.site_id,
            deploy_id=payload.deploy_id or "previous",
            reason=f"Automated restore triggered by Netlify webhook failure: {err_msg}"
        )
        slack_res = swytch_client.send_slack_alert(
            channel="#devops-alerts",
            text=f"🚨 [Netlify Deploy Failed] Site: {payload.site_name}. Restored deploy & opened Jira bug.",
            severity="critical"
        )
        return {
            "status": "Deploy Failed - Remediation Executed",
            "site_id": payload.site_id,
            "jira": jira_res,
            "notion": notion_res,
            "netlify_rollback": rollback_res,
            "slack": slack_res
        }
    else:
        notion_res = update_notion_log(
            title=f"Netlify Deploy Succeeded - {payload.site_name}",
            content=f"Site {payload.site_name} successfully deployed to {payload.context}.",
            status="Deployed"
        )
        return {
            "status": "Deploy Succeeded",
            "site_id": payload.site_id,
            "notion": notion_res
        }


@app.post("/webhook/alert", response_model=IncidentAnalysis)
def webhook_alert(payload: Dict[str, Any] = Body(...)):
    """
    Receives incoming webhook payloads from monitoring systems (Datadog, Prometheus, GitHub, PagerDuty),
    performs AI root cause analysis, and triggers automated Swytchcode remediation workflows.
    """
    try:
        result = guard_agent.analyze_and_remediate(payload)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process alert webhook: {str(e)}")


@app.post("/analyze", response_model=IncidentAnalysis)
def analyze_log(request: LogAnalysisRequest):
    """
    Analyzes application logs or explicit incident details and executes remediation.
    """
    payload = request.model_dump(exclude_none=True)
    try:
        result = guard_agent.analyze_and_remediate(payload)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to analyze log: {str(e)}")


@app.get("/incidents")
def list_incidents():
    """
    Returns history of analyzed incidents and executed actions.
    """
    return {
        "total_incidents": len(guard_agent.incident_history),
        "incidents": guard_agent.incident_history
    }


@app.post("/demo/trigger/{incident_kind}", response_model=IncidentAnalysis)
def trigger_demo_incident(incident_kind: str = "oom"):
    """
    Convenience endpoint for live demos.
    Triggers simulated incident scenarios ('oom', 'crash', 'db') to showcase Swytchcode execution.
    """
    kind = incident_kind.lower()
    if kind == "oom":
        sample_log = "FATAL ERROR: Container backend-api terminated (OOMKilled). Memory usage reached 2048MiB threshold."
    elif kind == "crash":
        sample_log = "ERROR [payment-service]: 500 Internal Server Error post-deploy. CrashLoopBackOff: main loop panic."
    elif kind == "db":
        sample_log = "ERROR [auth-service]: psycopg2.OperationalError: FATAL: connection pool exhausted. Too many clients."
    else:
        sample_log = f"ERROR [{incident_kind}-service]: Unhandled exception in application runtime."

    return guard_agent.analyze_and_remediate({"log": sample_log})


def start_ngrok_if_configured(port: int):
    authtoken = os.getenv("NGROK_AUTHTOKEN")
    if authtoken:
        try:
            from pyngrok import ngrok, conf
            conf.get_default().ngrok_path = r"C:\Users\bhava\AppData\Local\Microsoft\WinGet\Packages\Ngrok.Ngrok_Microsoft.Winget.Source_8wekyb3d8bbwe\ngrok.exe"
            ngrok.set_auth_token(authtoken)
            tunnel = ngrok.connect(port, "http")
            print(f"\n[+] Public ngrok tunnel established:")
            print(f"    Public URL:      {tunnel.public_url}")
            print(f"    GitHub Webhook:  {tunnel.public_url}/webhook/github")
            print(f"    Build Webhook:   {tunnel.public_url}/webhook/build-event\n")
        except Exception as e:
            print(f"[!] Could not start ngrok tunnel: {e}")


def main_cli():
    """
    CLI interface to analyze log files or text directly from terminal.
    """
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="DevOps Guard CLI Tool")
    subparsers = parser.add_subparsers(dest="command", help="Sub-commands")

    # Command: serve
    serve_parser = subparsers.add_parser("serve", help="Start the FastAPI webhook server")
    serve_parser.add_argument("--host", default="127.0.0.1", help="Host IP")
    serve_parser.add_argument("--port", type=int, default=8000, help="Port number")
    serve_parser.add_argument("--ngrok", action="store_true", help="Start ngrok tunnel")

    # Command: analyze
    analyze_parser = subparsers.add_parser("analyze", help="Analyze a log file or text input")
    analyze_parser.add_argument("--log", help="Path to log file")
    analyze_parser.add_argument("--text", help="Raw log text input")

    args = parser.parse_args()

    if args.command == "serve":
        start_ngrok_if_configured(args.port)
        print(f"[+] Starting DevOps Guard Webhook Server on http://{args.host}:{args.port}")
        uvicorn.run(app, host=args.host, port=args.port)

    elif args.command == "analyze":
        log_content = ""
        if args.log:
            if not os.path.exists(args.log):
                print(f"[!] Error: File '{args.log}' not found.")
                sys.exit(1)
            with open(args.log, "r", encoding="utf-8") as f:
                log_content = f.read()
        elif args.text:
            log_content = args.text
        else:
            print("[!] Please provide --log <path> or --text '<log string>'")
            sys.exit(1)

        print("\n[*] Analyzing log payload with DevOps Guard AI Agent...")
        analysis = guard_agent.analyze_and_remediate({"log": log_content})

        print("\n" + "=" * 60)
        print(f"INCIDENT REPORT: {analysis.incident_id}")
        print("=" * 60)
        print(f"Timestamp:   {analysis.timestamp}")
        print(f"Service:     {analysis.service}")
        print(f"Severity:    {analysis.severity}")
        print(f"Type:        {analysis.incident_type}")
        print(f"Root Cause:  {analysis.root_cause}")
        print(f"Confidence:  {analysis.confidence * 100:.1f}%")
        print("\nRecommended Actions:")
        for act in analysis.recommended_actions:
            print(f" - {act}")
        print("\nExecuted Swytchcode Workflows:")
        for ex in analysis.actions_executed:
            print(f" [OK] {ex['action']}: {ex['result'].get('message', 'Completed')}")
        print("=" * 60 + "\n")

    else:
        # Default behavior if no subcommand: start server on port 8000
        start_ngrok_if_configured(8000)
        uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main_cli()
