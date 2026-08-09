import os
import logging
import requests
from typing import Dict, Any, Optional
from swytchcode_client import SwytchcodeClient

logger = logging.getLogger("SwytchcodeIntegrations")

SWYTCHCODE_KEY = os.getenv("SWYTCHCODE_API_KEY")
SWYTCHCODE_EXECUTE_URL = os.getenv("SWYTCHCODE_EXECUTE_URL", "https://api.swytchcode.com/v1/execute")

_cli_client = SwytchcodeClient()


def _dispatch_swytchcode(canonical_id: str, action: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
    """
    Executes a Swytchcode workflow or action.
    Uses Swytchcode HTTP API when SWYTCHCODE_API_KEY is available,
    otherwise falls back to Swytchcode CLI kernel / demo mode.
    """
    api_key = os.getenv("SWYTCHCODE_API_KEY") or SWYTCHCODE_KEY

    if api_key:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "action": action,
            "canonical_id": canonical_id,
            "parameters": parameters
        }
        try:
            response = requests.post(SWYTCHCODE_EXECUTE_URL, json=payload, headers=headers, timeout=5)
            if response.status_code == 200:
                return response.json()
        except Exception as e:
            logger.warning(f"HTTP API call failed ({str(e)}). Falling back to Swytchcode CLI Client.")

    return _cli_client.execute_tool(canonical_id, parameters)


JIRA_PROJECT_KEY = os.getenv("JIRA_PROJECT_KEY", "DEVOPS")


def create_jira_issue(summary: str, description: str, project: Optional[str] = None, issue_type: str = "Bug") -> Dict[str, Any]:
    """Dispatches Jira ticket creation via Swytchcode to the DEVOPS project."""
    target_project = project or os.getenv("JIRA_PROJECT_KEY") or JIRA_PROJECT_KEY or "DEVOPS"
    parameters = {
        "project": target_project,
        "summary": summary,
        "description": description,
        "issuetype": issue_type
    }
    return _dispatch_swytchcode("jira.issues.create", "jira_create_issue", parameters)


def update_notion_log(title: str, content: str, status: str = "OPEN", database_id: Optional[str] = None) -> Dict[str, Any]:
    """Logs incident or release update in Notion via Swytchcode."""
    parameters = {
        "title": title,
        "content": content,
        "status": status
    }
    if database_id:
        parameters["database_id"] = database_id

    return _dispatch_swytchcode("notion.pages.create", "notion_append_page", parameters)


def trigger_netlify_deploy(site_id: str, clear_cache: bool = True, title: str = "DevOps Guard Deployment") -> Dict[str, Any]:
    """Triggers a Netlify deployment via Swytchcode."""
    parameters = {
        "site_id": site_id,
        "clear_cache": clear_cache,
        "title": title
    }
    return _dispatch_swytchcode("netlify.deploys.create", "netlify_trigger_deploy", parameters)


def rollback_netlify_deploy(site_id: str, deploy_id: str, reason: str = "Automated rollback") -> Dict[str, Any]:
    """Restores a previous Netlify deployment via Swytchcode."""
    parameters = {
        "site_id": site_id,
        "deploy_id": deploy_id,
        "reason": reason
    }
    return _dispatch_swytchcode("netlify.deploys.restore", "netlify_restore_deploy", parameters)
