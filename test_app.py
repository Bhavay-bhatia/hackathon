import fastapi.testclient # type: ignore
from main import app, guard_agent, swytch_client
from agent import LogParser, DevOpsGuardAgent
from swytchcode_client import SwytchcodeClient

client = fastapi.testclient.TestClient(app)

def test_swytchcode_client():
    sw = SwytchcodeClient(demo_mode=True)
    res = sw.send_slack_alert("#test", "Test alert", "info")
    assert res["status"] == "success"
    assert res["tool"] == "slack.chat.postMessage"

def test_log_parser():
    parsed = LogParser.parse_log("Container service=payment-service terminated OOMKilled")
    assert parsed["incident_type"] == "OOM_KILLED"
    assert parsed["service"] == "payment-service"
    assert parsed["severity"] == "CRITICAL"

def test_fastapi_endpoints():
    # Test Root
    res = client.get("/")
    assert res.status_code == 200
    assert res.json()["status"] == "online"

    # Test Analyze Endpoint
    res = client.post("/analyze", json={"log": "ERROR 500 Internal Server Error CrashLoopBackOff service=checkout-api"})
    assert res.status_code == 200
    data = res.json()
    assert data["incident_type"] == "DEPLOYMENT_CRASH"
    assert data["service"] == "checkout-api"
    assert len(data["actions_executed"]) > 0

    # Test Webhook Endpoint
    res = client.post("/webhook/alert", json={"service": "auth-db", "incident_type": "DB_CONNECTION_EXHAUSTED", "summary": "Connection pool exhausted"})
    assert res.status_code == 200
    assert res.json()["incident_type"] == "DB_CONNECTION_EXHAUSTED"

    # Test Demo Trigger Endpoint
    res = client.post("/demo/trigger/crash")
    assert res.status_code == 200
    assert res.json()["incident_type"] == "DEPLOYMENT_CRASH"

    # Test Incidents List
    res = client.get("/incidents")
    assert res.status_code == 200
    assert res.json()["total_incidents"] >= 3

if __name__ == "__main__":
    print("Running DevOps Guard verification tests...")
    test_swytchcode_client()
    print("[OK] SwytchcodeClient test passed.")
    test_log_parser()
    print("[OK] LogParser test passed.")
    test_fastapi_endpoints()
    print("[OK] FastAPI endpoints test passed.")
    print("ALL TESTS PASSED SUCCESSFULLY!")
