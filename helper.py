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
            else:
                logger.warning(f"HTTP API returned {response.status_code}. Falling back to Swytchcode CLI Client.")
        except Exception as e:
            logger.warning(f"HTTP API call failed ({str(e)}). Falling back to Swytchcode CLI Client.")

    # Fallback to Swytchcode CLI / Kernel Execution
    return _cli_client.execute_tool(canonical_id, parameters)


def create_jira_issue(summary: str, description: str, project: str = "KAN", issue_type: str = "Bug") -> Dict[str, Any]:
    """
    Dispatches Jira ticket creation via Swytchcode to the KAN project.
    """
    parameters = {
        "project": project,
        "summary": summary,
        "description": description,
        "issuetype": issue_type
    }
    return _dispatch_swytchcode(
        canonical_id="jira.issues.create",
        action="jira_create_issue",
        parameters=parameters
    )


def update_notion_log(title: str, content: str, status: str = "OPEN", database_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Logs incident or release update in Notion via Swytchcode.
    """
    parameters = {
        "title": title,
        "content": content,
        "status": status
    }
    if database_id:
        parameters["database_id"] = database_id

    return _dispatch_swytchcode(
        canonical_id="notion.pages.create",
        action="notion_append_page",
        parameters=parameters
    )


def trigger_netlify_deploy(site_id: str, clear_cache: bool = True, title: str = "DevOps Guard Deployment") -> Dict[str, Any]:
    """
    Triggers a Netlify build/deployment or rollback via Swytchcode.
    """
    parameters = {
        "site_id": site_id,
        "clear_cache": clear_cache,
        "title": title
    }
    return _dispatch_swytchcode(
        canonical_id="netlify.deploys.create",
        action="netlify_trigger_deploy",
        parameters=parameters
    )


def rollback_netlify_deploy(site_id: str, deploy_id: str, reason: str = "Automated rollback") -> Dict[str, Any]:
    """
    Restores a previous Netlify deployment via Swytchcode.
    """
    parameters = {
        "site_id": site_id,
        "deploy_id": deploy_id,
        "reason": reason
    }
    return _dispatch_swytchcode(
        canonical_id="netlify.deploys.restore",
        action="netlify_restore_deploy",
        parameters=parameters
    )
