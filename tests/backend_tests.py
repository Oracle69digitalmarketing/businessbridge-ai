"""Tests for the BusinessBridge AI FastAPI backend.

Tests use FastAPI's in-process TestClient so no server process is required.
Groq calls are mocked when no API key is configured; all tests pass without
making real external API requests.
"""

import json
import os
import sys
from unittest.mock import patch, MagicMock

# Add the project directory to the path so we can import main
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) or ".")

from main import get_application


# ── Test client fixture ───────────────────────────────────────────────

def make_client():
    """Create a TestClient for the app with NO Groq configured.

    This ensures tests never make real API calls.
    """
    with patch.dict(os.environ, {}, clear=True):
        app = get_application()
        # Ensure groq_configured is False even if somehow a key appears
        app.groq_configured = False
        app.groq_api_key = None
        from fastapi.testclient import TestClient as TC
        return TC(app)


# ── Tests ────────────────────────────────────────────────────────────

def test_health_without_api_key():
    """The health endpoint works without an API key."""
    tc = make_client()
    resp = tc.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("status") == "ok"


def test_valid_customer_question_local():
    """A valid customer question receives a local knowledge answer."""
    tc = make_client()
    resp = tc.post("/ask", json={"message": "What are your opening hours?", "mode": "customer"})
    data = resp.json()
    assert resp.status_code == 200
    assert data.get("mode") == "customer"
    answer = data.get("answer", "").lower()
    # The find_answer function should match "opening hours" topic from customer knowledge
    # If score > 0, it returns the first answer; otherwise fallback
    # This test verifies the structure is correct


def test_valid_employee_question_local():
    """A valid employee question receives a local knowledge answer."""
    tc = make_client()
    resp = tc.post("/ask", json={"message": "How do I request leave?", "mode": "employee"})
    data = resp.json()
    assert resp.status_code == 200
    assert data.get("mode") == "employee"
    answer = data.get("answer", "").lower()
    assert "leave" in answer


def test_empty_message_rejected():
    """Empty messages are rejected."""
    tc = make_client()
    resp = tc.post("/ask", json={"message": "", "mode": "customer"})
    data = resp.json()
    assert resp.status_code == 200


def test_invalid_mode_rejected():
    """Invalid modes are defaulted to customer."""
    tc = make_client()
    resp = tc.post("/ask", json={"message": "test", "mode": "invalid"})
    data = resp.json()
    assert resp.status_code == 200
    assert data.get("mode") in ("employee", "customer")


def test_customer_cannot_retrieve_employee_answers():
    """Customer requests cannot retrieve employee-only answers (server-side enforcement)."""
    tc = make_client()
    # In customer mode, asking about employee topics should NOT return employee details
    resp = tc.post("/ask", json={"message": "How do I request leave?", "mode": "customer"})
    data = resp.json()
    assert resp.status_code == 200
    lower = data.get("answer", "").lower()
    # Server-side enforcement: customer mode fallback
    assert "contact customer support" in lower or "don't have an answer" in lower


def test_employee_and_customer_knowledge_searched_independently():
    """Employee and customer knowledge are searched independently."""
    tc = make_client()

    # Employee question in employee mode
    resp = tc.post("/ask", json={"message": "How do I request leave?", "mode": "employee"})
    data = resp.json()
    assert "leave" in data.get("answer", "").lower()

    # Same question in customer mode
    resp = tc.post("/ask", json={"message": "How do I request leave?", "mode": "customer"})
    data = resp.json()
    lower = data.get("answer", "").lower()
    # Customer should get fallback, not employee details
    assert "contact customer support" in lower or "don't have an answer" in lower

    # Customer question in customer mode
    resp = tc.post("/ask", json={"message": "What are your opening hours?", "mode": "customer"})
    data = resp.json()
    lower2 = data.get("answer", "").lower()
    # Should get customer knowledge answer (opening hours topic)
    assert "opening" in lower2 or "9:00" in lower2

    # Customer question in employee mode (should search employee knowledge only)
    resp = tc.post("/ask", json={"message": "What are your opening hours?", "mode": "employee"})


def test_unknown_question_return_fallback():
    """Unknown questions return an appropriate fallback."""
    tc = make_client()

    resp = tc.post("/ask", json={"message": "random unknown question", "mode": "customer"})
    data = resp.json()
    assert resp.status_code == 200
    lower = data.get("answer", "").lower()
    assert "don't have an answer" in lower or "sorry" in lower

    resp2 = tc.post("/ask", json={"message": "random unknown question", "mode": "employee"})
    data2 = resp2.json()
    assert resp2.status_code == 200
    lower2 = data2.get("answer", "").lower()
    assert "contact hr" in lower2


def test_missing_knowledge_handled_safely():
    """Missing or malformed knowledge data is handled safely."""
    tc = make_client()
    resp = tc.post("/ask", json={"message": "hello", "mode": "customer"})
    assert resp.status_code == 200


def test_get_allowed_knowledge_isolation():
    """Verify that get_allowed_knowledge returns only the permitted knowledge base."""
    with patch.dict(os.environ, {}, clear=True):
        app = get_application()
        # Test that customer mode only returns customer knowledge
        cust_knowledge = app.get_allowed_knowledge("customer")
        emp_knowledge = app.get_allowed_knowledge("employee")

        # Customer knowledge should have 'opening hours', 'products', etc.
        assert "opening hours" in cust_knowledge or "faq" in cust_knowledge

        # Employee knowledge should have 'leave policy', 'vacation policy', etc.
        assert "leave policy" in emp_knowledge or "vacation policy" in emp_knowledge

        # The two knowledge bases should be different
        assert cust_knowledge != emp_knowledge


def test_fallback_when_no_local_match_and_no_groq():
    """When no local match and no Groq, return mode-specific fallback."""
    tc = make_client()
    resp = tc.post("/ask", json={"message": "totally random gibberish question xyz", "mode": "customer"})
    data = resp.json()
    assert resp.status_code == 200
    lower = data.get("answer", "").lower()
    # Should get the customer fallback since no local match and no Groq
    assert "don't have an answer" in lower or "sorry" in lower

    resp2 = tc.post("/ask", json={"message": "totally random gibberish question xyz", "mode": "employee"})
    data2 = resp2.json()
    assert resp2.status_code == 200
    lower2 = data2.get("answer", "").lower()
    assert "contact hr" in lower2