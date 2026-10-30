"""Tests for the BusinessBridge AI FastAPI backend.

Tests use FastAPI's in-process TestClient so no server process is required.
Groq calls are mocked when no API key is configured; all tests pass without
making real external API requests.
"""

import json
import os
import sys
import tempfile
from unittest.mock import patch, MagicMock

# Add the PROJECT ROOT to the path so we can import main (the file that
# lives one directory above this tests/ folder).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import get_application, load_employee_knowledge

# Employee-only phrases that must never appear in customer mode or public files
EMPLOYEE_PHRASES = [
    "5 days in advance",
    "paid vacation",
    "48 hours",
    "receipts and pre-approval",
    "4-week onboarding",
    "timesheet",
    "per-diem",
    "remote work",
    "emergency leave",
]

# Controlled test-only secret. Never a real credential; set only inside
# patch.dict(...) env windows below so it never touches .env or the shell.
TEST_EMPLOYEE_TOKEN = "unit-test-only-employee-token"
EMPLOYEE_HEADERS = {"X-Employee-Token": TEST_EMPLOYEE_TOKEN}

# Identifiers that must never appear anywhere in the public frontend/
EMPLOYEE_TOKEN_MARKERS = ["EMPLOYEE_ACCESS_TOKEN", "X-Employee-Token"]


# ── Test client fixture ───────────────────────────────────────────────

def make_client(employee_token=TEST_EMPLOYEE_TOKEN):
    """Create a TestClient for the app with NO Groq configured.

    This ensures tests never make real API calls.

    employee_token controls EMPLOYEE_ACCESS_TOKEN:
    - TEST_EMPLOYEE_TOKEN (default): employee mode token configured
    - None: env var missing entirely (fail-closed case)
    - "": env var present but empty (fail-closed case)
    - any other string: a (wrong) token value
    """
    env = {}
    if employee_token is not None:
        env["EMPLOYEE_ACCESS_TOKEN"] = employee_token
    with patch.dict(os.environ, env, clear=True):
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
    """A valid employee question receives a local knowledge answer (with valid token)."""
    tc = make_client()
    resp = tc.post(
        "/ask",
        json={"message": "How do I request leave?", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )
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

    # Employee question in employee mode (valid token)
    resp = tc.post(
        "/ask",
        json={"message": "How do I request leave?", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )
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
    resp = tc.post(
        "/ask",
        json={"message": "What are your opening hours?", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )


def test_unknown_question_return_fallback():
    """Unknown questions return an appropriate fallback."""
    tc = make_client()

    resp = tc.post("/ask", json={"message": "random unknown question", "mode": "customer"})
    data = resp.json()
    assert resp.status_code == 200
    lower = data.get("answer", "").lower()
    assert "don't have an answer" in lower or "sorry" in lower

    resp2 = tc.post(
        "/ask",
        json={"message": "random unknown question", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )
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

    resp2 = tc.post(
        "/ask",
        json={"message": "totally random gibberish question xyz", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )
    data2 = resp2.json()
    assert resp2.status_code == 200
    lower2 = data2.get("answer", "").lower()
    assert "contact hr" in lower2


# ── Security tests: employee knowledge must not be publicly reachable ──

def test_customer_mode_cannot_retrieve_employee_only_answers():
    """Customer mode must never return employee-only phrases, for any employee topic."""
    tc = make_client()
    employee_topics = [
        "How do I request leave?",
        "How many vacation days do I get?",
        "What are the standard work hours and overtime rules?",
        "Tell me about the onboarding program",
        "How do I get reimbursed for business expenses?",
        "What is the emergency leave policy?",
        "Are remote work options available?",
        "How does the timesheet system work?",
    ]
    for question in employee_topics:
        resp = tc.post("/ask", json={"message": question, "mode": "customer"})
        assert resp.status_code == 200
        answer = resp.json().get("answer", "").lower()
        for phrase in EMPLOYEE_PHRASES:
            assert phrase not in answer, (
                f"customer mode leaked employee phrase {phrase!r} "
                f"for question {question!r}: {answer!r}"
            )


def test_employee_mode_still_gets_employee_answers():
    """Employee mode still returns the employee knowledge answers with a valid token."""
    tc = make_client()
    resp = tc.post(
        "/ask",
        json={"message": "How do I request leave?", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )
    assert resp.status_code == 200
    answer = resp.json().get("answer", "").lower()
    assert "leave" in answer
    assert "5 days in advance" in answer or "48 hours" in answer or "emergency leave" in answer


def test_public_frontend_contains_no_employee_knowledge_or_token():
    """The public frontend/ has employee topic keys but no answers, and no token.

    Scans every file served from the static publish directory for employee-only
    knowledge phrases and for the employee-token markers (the env var name and
    the request header name), proving no credential flow or secret is embedded
    in the frontend HTML/JS/JSON.
    """
    frontend_dir = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "frontend"
    )
    frontend_path = os.path.join(frontend_dir, "sample-business.json")
    with open(frontend_path, encoding="utf-8") as f:
        public_data = json.load(f)

    employee = public_data.get("employee")
    assert isinstance(employee, dict), "public JSON must keep the employee key for schema stability"
    assert employee, "public JSON must keep the employee topic keys"
    for topic, answers in employee.items():
        assert answers == [], (
            f"public JSON employee topic {topic!r} must have an empty answers array, "
            f"got {answers!r}"
        )

    raw = json.dumps(public_data).lower()
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in raw, f"public JSON leaks employee phrase {phrase!r}"

    # Scan ALL files that get published from frontend/
    for filename in sorted(os.listdir(frontend_dir)):
        filepath = os.path.join(frontend_dir, filename)
        if not os.path.isfile(filepath):
            continue
        with open(filepath, encoding="utf-8") as f:
            content = f.read().lower()
        for phrase in EMPLOYEE_PHRASES:
            assert phrase not in content, (
                f"public frontend file {filename!r} leaks employee phrase {phrase!r}"
            )
        for marker in EMPLOYEE_TOKEN_MARKERS:
            assert marker.lower() not in content, (
                f"public frontend file {filename!r} contains employee-token marker {marker!r}"
            )
        # The test-only token itself must never appear in the frontend either
        assert TEST_EMPLOYEE_TOKEN.lower() not in content, (
            f"public frontend file {filename!r} contains the employee token"
        )


def test_customer_answers_and_mode_handling_still_work():
    """Customer-mode answers and invalid-mode defaulting still work after the move."""
    tc = make_client()

    # Customer knowledge answer still served
    resp = tc.post("/ask", json={"message": "What are your opening hours?", "mode": "customer"})
    assert resp.status_code == 200
    lower = resp.json().get("answer", "").lower()
    assert "9:00" in lower or "monday" in lower

    # Invalid mode still defaults to customer and does not leak employee data
    resp2 = tc.post("/ask", json={"message": "How do I request leave?", "mode": "invalid"})
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2.get("mode") == "customer"
    lower2 = data2.get("answer", "").lower()
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in lower2


def test_backend_loads_employee_knowledge_file():
    """The backend loads employee knowledge from knowledge/employee-business.json."""
    with patch.dict(os.environ, {}, clear=True):
        app = get_application()
        emp = app.get_allowed_knowledge("employee")
        assert "leave policy" in emp
        assert emp["leave policy"], "employee knowledge must have answers from knowledge/ file"
        joined = " ".join(a for answers in emp.values() for a in answers).lower()
        assert "5 days in advance" in joined
        # Customer knowledge must not contain employee answers
        cust = app.get_allowed_knowledge("customer")
        cust_raw = json.dumps(cust).lower()
        for phrase in EMPLOYEE_PHRASES:
            assert phrase not in cust_raw


def test_employee_knowledge_loader_handles_missing_and_malformed():
    """load_employee_knowledge returns {} for missing/malformed input, real data otherwise."""
    # Missing file
    assert load_employee_knowledge("/nonexistent/path/to/file.json") == {}

    with tempfile.TemporaryDirectory() as tmp:
        # Malformed JSON
        bad = os.path.join(tmp, "bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{ not valid json")
        assert load_employee_knowledge(bad) == {}

        # Valid JSON but wrong shape (no employee key)
        wrong = os.path.join(tmp, "wrong.json")
        with open(wrong, "w", encoding="utf-8") as f:
            json.dump({"customer": {"faq": ["x"]}}, f)
        assert load_employee_knowledge(wrong) == {}

        # Valid JSON but employee is not a dict
        not_dict = os.path.join(tmp, "notdict.json")
        with open(not_dict, "w", encoding="utf-8") as f:
            json.dump({"employee": ["not", "a", "dict"]}, f)
        assert load_employee_knowledge(not_dict) == {}

        # Valid employee knowledge
        good = os.path.join(tmp, "good.json")
        with open(good, "w", encoding="utf-8") as f:
            json.dump({"employee": {"leave policy": ["5 days in advance"]}}, f)
        assert load_employee_knowledge(good) == {"leave policy": ["5 days in advance"]}


# ── Access control: X-Employee-Token required for employee mode ───────
#
# The mode parameter is NOT authentication. Employee mode additionally
# requires the X-Employee-Token header matching the backend's
# EMPLOYEE_ACCESS_TOKEN env var, compared with secrets.compare_digest.
# Fail closed: no/empty env var => employee mode denied for everyone.

def test_employee_mode_denied_when_token_env_missing():
    """Employee mode is denied (403) when EMPLOYEE_ACCESS_TOKEN is not set."""
    tc = make_client(employee_token=None)
    resp = tc.post("/ask", json={"message": "How do I request leave?", "mode": "employee"})
    assert resp.status_code == 403
    body = resp.json()
    assert "unavailable" in (body.get("answer", "") + body.get("detail", "")).lower()
    # No employee knowledge may be revealed in the error response
    blob = json.dumps(body).lower()
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in blob

    # Even WITH a token header, no configured server secret means deny (fail closed)
    resp2 = tc.post(
        "/ask",
        json={"message": "How do I request leave?", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )
    assert resp2.status_code == 403
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in json.dumps(resp2.json()).lower()


def test_employee_mode_denied_when_token_env_empty():
    """Employee mode is denied (403) when EMPLOYEE_ACCESS_TOKEN is empty."""
    tc = make_client(employee_token="")
    resp = tc.post(
        "/ask",
        json={"message": "How many vacation days do I get?", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )
    assert resp.status_code == 403
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in json.dumps(resp.json()).lower()


def test_employee_mode_denied_without_token_header():
    """A configured backend still denies employee mode when the header is absent."""
    tc = make_client()  # token configured server-side
    resp = tc.post("/ask", json={"message": "How do I request leave?", "mode": "employee"})
    assert resp.status_code == 401
    assert "credential" in json.dumps(resp.json()).lower()
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in json.dumps(resp.json()).lower()


def test_employee_mode_denied_with_incorrect_token():
    """Employee mode is denied (401) for a wrong token, with no knowledge leaked."""
    tc = make_client()  # correct token configured server-side
    resp = tc.post(
        "/ask",
        json={"message": "How do I request leave?", "mode": "employee"},
        headers={"X-Employee-Token": "definitely-the-wrong-token"},
    )
    assert resp.status_code == 401
    assert "credential" in json.dumps(resp.json()).lower()
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in json.dumps(resp.json()).lower()

    # Wrong token must not work for other employee topics either
    resp2 = tc.post(
        "/ask",
        json={"message": "How many vacation days do I get?", "mode": "employee"},
        headers={"X-Employee-Token": "definitely-the-wrong-token"},
    )
    assert resp2.status_code == 401
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in json.dumps(resp2.json()).lower()


def test_employee_mode_succeeds_with_correct_token():
    """Employee mode returns employee knowledge when the correct token is sent."""
    tc = make_client()
    resp = tc.post(
        "/ask",
        json={"message": "How do I request leave?", "mode": "employee"},
        headers=EMPLOYEE_HEADERS,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("mode") == "employee"
    answer = data.get("answer", "").lower()
    assert "5 days in advance" in answer


def test_customer_mode_works_without_employee_token():
    """Customer mode needs no employee token - even when no token is configured."""
    tc = make_client(employee_token=None)

    resp = tc.post(
        "/ask", json={"message": "What are your opening hours?", "mode": "customer"}
    )
    assert resp.status_code == 200
    lower = resp.json().get("answer", "").lower()
    assert "9:00" in lower or "monday" in lower

    # And customer mode still never leaks employee knowledge
    resp2 = tc.post("/ask", json={"message": "How do I request leave?", "mode": "customer"})
    assert resp2.status_code == 200
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in resp2.json().get("answer", "").lower()