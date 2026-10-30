"""Tests for optional LLM provider selection (Groq default, Ollama optional).

Every provider call is mocked: these tests never touch the network, a real
Groq API key, or a real Ollama server. Provider configuration is read
inside get_application(), so each test isolates it with
patch.dict(os.environ, ..., clear=True) - the same pattern used by
tests/backend_tests.py.

All GROQ_API_KEY values below are obvious fake placeholders, never real
credentials, and are never printed.
"""

import json
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

# Add the PROJECT ROOT to the path so we can import main
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx

from main import get_application

TEST_EMPLOYEE_TOKEN = "unit-test-only-employee-token"
EMPLOYEE_HEADERS = {"X-Employee-Token": TEST_EMPLOYEE_TOKEN}
FAKE_GROQ_KEY = "fake-key-for-tests-only"

# Employee-only phrases that must never reach a provider in customer mode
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

LOCAL_FALLBACK_MARKERS = ("9:00", "monday", "opening")


# ── Helpers ───────────────────────────────────────────────────────────

def make_client(extra_env=None):
    """Build a TestClient with an isolated environment.

    extra_env vars override the defaults (employee token configured).
    The environment is cleared during get_application() so real .env
    credentials can never leak into a test.
    """
    env = {"EMPLOYEE_ACCESS_TOKEN": TEST_EMPLOYEE_TOKEN}
    if extra_env:
        env.update(extra_env)
    with patch.dict(os.environ, env, clear=True):
        app = get_application()
    from fastapi.testclient import TestClient
    return TestClient(app), app


def ollama_response(status_code=200, *, json_body=None, text=None):
    """Build a real httpx.Response as Ollama would return it."""
    request = httpx.Request("POST", "http://127.0.0.1:11434/api/chat")
    if json_body is not None:
        return httpx.Response(status_code, json=json_body, request=request)
    return httpx.Response(
        status_code,
        text=text if text is not None else "",
        request=request,
    )


def groq_client_mock(content="Groq answer"):
    """A MagicMock shaped like the groq SDK client response."""
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content, refusal=None),
                finish_reason="stop",
            )
        ]
    )
    return mock_client


def ask_local(tc, message="What are your opening hours?"):
    return tc.post("/ask", json={"message": message, "mode": "customer"})


def is_local_knowledge_answer(answer):
    lower = answer.lower()
    return any(marker in lower for marker in LOCAL_FALLBACK_MARKERS)


# ── Provider selection: Groq stays the default ────────────────────────

def test_groq_is_default_provider_when_unset():
    """LLM_PROVIDER unset => provider is groq and Groq is used."""
    tc, app = make_client({"GROQ_API_KEY": FAKE_GROQ_KEY})
    assert app.llm_provider == "groq"
    assert app.llm_enabled is True

    with patch("main.Groq") as mock_groq, patch("main.httpx.post") as mock_post:
        mock_groq.return_value = groq_client_mock("Groq default answer")
        resp = ask_local(tc)

    assert resp.status_code == 200
    assert resp.json()["answer"] == "Groq default answer"
    mock_groq.assert_called_once()
    mock_post.assert_not_called()

    # Bounded timeout is passed to the Groq client
    ctor_kwargs = mock_groq.call_args.kwargs
    assert ctor_kwargs["timeout"] == app.llm_timeout_seconds == 15.0
    assert ctor_kwargs["max_retries"] == 1


def test_explicit_groq_selection_uses_configured_model():
    """LLM_PROVIDER=groq works and honours GROQ_MODEL."""
    tc, app = make_client(
        {
            "LLM_PROVIDER": "groq",
            "GROQ_API_KEY": FAKE_GROQ_KEY,
            "GROQ_MODEL": "llama-3.1-8b-instant",
        }
    )
    assert app.llm_provider == "groq"
    assert app.llm_enabled is True

    with patch("main.Groq") as mock_groq, patch("main.httpx.post") as mock_post:
        mock_groq.return_value = groq_client_mock("explicit groq")
        resp = ask_local(tc)

    assert resp.status_code == 200
    assert resp.json()["answer"] == "explicit groq"
    create_kwargs = (
        mock_groq.return_value.chat.completions.create.call_args.kwargs
    )
    assert create_kwargs["model"] == "llama-3.1-8b-instant"
    # Groq-only params must only ever go to Groq
    assert "reasoning_effort" in create_kwargs
    mock_post.assert_not_called()


def test_groq_default_without_key_serves_local_knowledge_only():
    """Default provider with no key: no provider call, local answer."""
    tc, app = make_client()  # no GROQ_API_KEY
    assert app.llm_provider == "groq"
    assert app.llm_enabled is False

    with patch("main.Groq") as mock_groq, patch("main.httpx.post") as mock_post:
        resp = ask_local(tc)

    assert resp.status_code == 200
    assert is_local_knowledge_answer(resp.json()["answer"])
    mock_groq.assert_not_called()
    mock_post.assert_not_called()


# ── Ollama success paths ──────────────────────────────────────────────

def test_ollama_success_uses_native_api_chat():
    """LLM_PROVIDER=ollama calls POST /api/chat with stream:false."""
    tc, app = make_client({"LLM_PROVIDER": "ollama"})
    assert app.llm_provider == "ollama"
    assert app.llm_enabled is True
    assert app.provider_config_error is None

    with patch("main.Groq") as mock_groq, patch("main.httpx.post") as mock_post:
        mock_post.return_value = ollama_response(
            200, json_body={"message": {"content": "  Ollama local answer  "}}
        )
        resp = ask_local(tc)

    assert resp.status_code == 200
    # Content is validated (non-empty string) and stripped
    assert resp.json()["answer"] == "Ollama local answer"
    mock_groq.assert_not_called()

    mock_post.assert_called_once()
    url = mock_post.call_args.args[0]
    kwargs = mock_post.call_args.kwargs
    assert url == "http://127.0.0.1:11434/api/chat"
    assert kwargs["timeout"] == 15.0  # explicit, bounded

    payload = kwargs["json"]
    assert payload["model"] == "qwen2.5:0.5b"
    assert payload["stream"] is False
    assert "reasoning_effort" not in json.dumps(payload)  # Groq-only param
    assert isinstance(payload["options"], dict)
    assert isinstance(payload["messages"], list)
    assert len(payload["messages"]) == 2
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1]["role"] == "user"


def test_ollama_configuration_from_environment_is_honoured():
    """OLLAMA_BASE_URL, OLLAMA_MODEL and LLM_TIMEOUT_SECONDS are used."""
    tc, app = make_client(
        {
            "LLM_PROVIDER": "ollama",
            "OLLAMA_BASE_URL": "http://127.0.0.1:9999",
            "OLLAMA_MODEL": "smollm2:135m",
            "LLM_TIMEOUT_SECONDS": "7",
        }
    )
    assert app.llm_timeout_seconds == 7.0

    with patch("main.httpx.post") as mock_post:
        mock_post.return_value = ollama_response(
            200, json_body={"message": {"content": "custom config ok"}}
        )
        resp = ask_local(tc)

    assert resp.json()["answer"] == "custom config ok"
    url = mock_post.call_args.args[0]
    kwargs = mock_post.call_args.kwargs
    assert url == "http://127.0.0.1:9999/api/chat"
    assert kwargs["timeout"] == 7.0
    assert kwargs["json"]["model"] == "smollm2:135m"


# ── Ollama failure paths must fall back safely ────────────────────────

def test_ollama_timeout_falls_back_to_local_knowledge():
    """A timeout never surfaces to the client: local knowledge is served."""
    tc, app = make_client({"LLM_PROVIDER": "ollama"})

    with patch(
        "main.httpx.post", side_effect=httpx.TimeoutException("simulated-timeout-detail")
    ):
        resp = ask_local(tc)

    assert resp.status_code == 200
    answer = resp.json()["answer"]
    assert is_local_knowledge_answer(answer)
    # Exception details must never reach the client
    assert "simulated-timeout-detail" not in resp.text
    assert "timeout" not in answer.lower()

    # Status mapping is explicit and bounded
    with patch(
        "main.httpx.post", side_effect=httpx.TimeoutException("x")
    ):
        text, status = app.call_llm("hi", "customer", {})
    assert text is None and status == "read_timeout"

    with patch(
        "main.httpx.post", side_effect=httpx.ConnectTimeout("x")
    ):
        text, status = app.call_llm("hi", "customer", {})
    assert text is None and status == "connect_timeout"


def test_ollama_connection_failure_falls_back_to_local_knowledge():
    """Connection refused (server down / no model host) => local answer."""
    tc, app = make_client({"LLM_PROVIDER": "ollama"})

    with patch(
        "main.httpx.post",
        side_effect=httpx.ConnectError("connection refused detail"),
    ):
        resp = ask_local(tc)

    assert resp.status_code == 200
    assert is_local_knowledge_answer(resp.json()["answer"])
    assert "connection refused detail" not in resp.text

    with patch(
        "main.httpx.post", side_effect=httpx.ConnectError("refused")
    ):
        text, status = app.call_llm("hi", "customer", {})
    assert text is None and status == "connection_error"


def test_ollama_non_success_http_statuses_map_to_safe_statuses():
    """4xx/5xx from Ollama map to existing statuses and fall back."""
    tc, app = make_client({"LLM_PROVIDER": "ollama"})

    cases = [
        (500, "service_unavailable"),
        (503, "service_unavailable"),
        (429, "rate_limit"),
        (404, "invalid_credentials_or_model"),  # model not pulled
        (418, "provider_error"),
    ]
    for status_code, expected in cases:
        with patch(
            "main.httpx.post", return_value=ollama_response(status_code, text="err")
        ):
            text, status = app.call_llm("hi", "customer", {})
        assert (text, status) == (None, expected), status_code

    # And the HTTP contract is unchanged: still 200 + local fallback
    with patch("main.httpx.post", return_value=ollama_response(500, text="boom")):
        resp = ask_local(tc)
    assert resp.status_code == 200
    assert is_local_knowledge_answer(resp.json()["answer"])
    assert "boom" not in resp.text


def test_ollama_malformed_json_maps_to_empty_response():
    """A non-JSON body never raises past /ask."""
    tc, app = make_client({"LLM_PROVIDER": "ollama"})

    with patch(
        "main.httpx.post", return_value=ollama_response(200, text="not json {{")
    ):
        text, status = app.call_llm("hi", "customer", {})
    assert (text, status) == (None, "empty_response")

    with patch(
        "main.httpx.post", return_value=ollama_response(200, text="not json {{")
    ):
        resp = ask_local(tc)
    assert resp.status_code == 200
    assert is_local_knowledge_answer(resp.json()["answer"])


def test_ollama_missing_empty_or_non_string_content_maps_to_empty():
    """Missing/empty/non-string message content is rejected."""
    app = make_client({"LLM_PROVIDER": "ollama"})[1]

    bad_bodies = [
        {},                                    # no "message" key
        {"message": "not-a-dict"},             # message not an object
        {"message": {}},                       # no "content" key
        {"message": {"content": None}},        # non-string content
        {"message": {"content": 123}},         # non-string content
        {"message": {"content": ""}},          # empty content
        {"message": {"content": "   "}},       # whitespace-only content
        [],                                    # top-level not an object
    ]
    for body in bad_bodies:
        with patch(
            "main.httpx.post", return_value=ollama_response(200, json_body=body)
        ):
            text, status = app.call_llm("hi", "customer", {})
        assert text is None, body
        assert status in ("empty", "empty_response"), body

    # Ollama's {"error": "..."} body (HTTP 200) is also handled
    with patch(
        "main.httpx.post",
        return_value=ollama_response(200, json_body={"error": "model not found"}),
    ):
        text, status = app.call_llm("hi", "customer", {})
    assert (text, status) == (None, "provider_error")


# ── Invalid configuration must fail clearly and safely ────────────────

def test_invalid_provider_fails_safely_without_selecting_anything():
    """Unknown LLM_PROVIDER: app starts, LLM disabled, local answers only."""
    tc, app = make_client(
        {"LLM_PROVIDER": "azure", "GROQ_API_KEY": FAKE_GROQ_KEY}
    )
    assert app.llm_provider == "azure"          # the rejected value, kept visible
    assert app.llm_enabled is False             # never silently "groq" or "ollama"
    assert app.provider_config_error
    assert "azure" in app.provider_config_error

    with patch("main.Groq") as mock_groq, patch("main.httpx.post") as mock_post:
        resp = ask_local(tc)
        health = tc.get("/health")

    assert resp.status_code == 200
    assert is_local_knowledge_answer(resp.json()["answer"])
    assert health.status_code == 200
    mock_groq.assert_not_called()
    mock_post.assert_not_called()

    # Dispatcher refuses to call any provider
    with patch("main.Groq") as mock_groq, patch("main.httpx.post") as mock_post:
        text, status = app.call_llm("hi", "customer", {})
    assert (text, status) == (None, "cred_missing")
    mock_groq.assert_not_called()
    mock_post.assert_not_called()


def test_ollama_with_empty_model_fails_closed():
    """LLM_PROVIDER=ollama with no OLLAMA_MODEL disables the LLM."""
    tc, app = make_client({"LLM_PROVIDER": "ollama", "OLLAMA_MODEL": ""})
    assert app.llm_enabled is False
    assert app.provider_config_error
    assert "OLLAMA_MODEL" in app.provider_config_error

    with patch("main.httpx.post") as mock_post:
        resp = ask_local(tc)
    assert resp.status_code == 200
    assert is_local_knowledge_answer(resp.json()["answer"])
    mock_post.assert_not_called()


def test_non_http_ollama_base_url_fails_closed():
    """Only http(s) base URLs are accepted (no odd schemes)."""
    tc, app = make_client(
        {"LLM_PROVIDER": "ollama", "OLLAMA_BASE_URL": "file:///etc/passwd"}
    )
    assert app.llm_enabled is False
    assert app.provider_config_error

    with patch("main.httpx.post") as mock_post:
        resp = ask_local(tc)
    assert resp.status_code == 200
    mock_post.assert_not_called()


def test_invalid_timeout_falls_back_to_default():
    """Bad LLM_TIMEOUT_SECONDS never disables or unbounds the timeout."""
    for raw in ("abc", "0", "-5", "999", ""):
        _, app = make_client({"LLM_TIMEOUT_SECONDS": raw})
        assert app.llm_timeout_seconds == 15.0, raw

    _, app = make_client({"LLM_TIMEOUT_SECONDS": "45"})
    assert app.llm_timeout_seconds == 45.0


# ── Request bodies can never override server-side provider config ─────

def test_request_body_cannot_override_provider_or_base_url():
    """provider/ollama_base_url fields in the body are ignored."""
    tc, app = make_client(
        {"LLM_PROVIDER": "groq", "GROQ_API_KEY": FAKE_GROQ_KEY}
    )
    with patch("main.Groq") as mock_groq, patch("main.httpx.post") as mock_post:
        mock_groq.return_value = groq_client_mock("groq wins")
        resp = tc.post(
            "/ask",
            json={
                "message": "What are your opening hours?",
                "mode": "customer",
                "provider": "ollama",
                "ollama_base_url": "http://evil.example:11434",
                "ollama_model": "attacker-model",
                "LLM_PROVIDER": "ollama",
            },
        )

    assert resp.status_code == 200
    assert resp.json()["answer"] == "groq wins"
    assert app.llm_provider == "groq"
    mock_post.assert_not_called()  # never contacted a body-supplied URL
    mock_groq.assert_called_once()


# ── Employee-token and knowledge-isolation regressions ────────────────

def test_employee_token_still_enforced_before_any_provider_call():
    """401/403 happen before the provider is contacted."""
    tc, app = make_client({"LLM_PROVIDER": "ollama"})

    with patch("main.httpx.post") as mock_post:
        # Missing header
        resp = tc.post(
            "/ask", json={"message": "How do I request leave?", "mode": "employee"}
        )
        # Wrong header
        resp2 = tc.post(
            "/ask",
            json={"message": "How do I request leave?", "mode": "employee"},
            headers={"X-Employee-Token": "wrong-token"},
        )
    assert resp.status_code == 401
    assert resp2.status_code == 401
    mock_post.assert_not_called()
    for r in (resp, resp2):
        blob = json.dumps(r.json()).lower()
        for phrase in EMPLOYEE_PHRASES:
            assert phrase not in blob

    # Correct token still works with the provider enabled
    with patch("main.httpx.post") as mock_post:
        mock_post.return_value = ollama_response(
            200, json_body={"message": {"content": "employee answer"}}
        )
        resp3 = tc.post(
            "/ask",
            json={"message": "How do I request leave?", "mode": "employee"},
            headers=EMPLOYEE_HEADERS,
        )
    assert resp3.status_code == 200
    assert resp3.json()["answer"] == "employee answer"


def test_knowledge_isolation_holds_in_provider_payload():
    """Customer mode never sends employee knowledge to any provider."""
    tc, app = make_client({"LLM_PROVIDER": "ollama"})

    with patch("main.httpx.post") as mock_post:
        mock_post.return_value = ollama_response(
            200, json_body={"message": {"content": "ok"}}
        )
        resp = tc.post(
            "/ask", json={"message": "How do I request leave?", "mode": "customer"}
        )
    assert resp.status_code == 200
    customer_blob = json.dumps(mock_post.call_args.kwargs["json"]).lower()
    for phrase in EMPLOYEE_PHRASES:
        assert phrase not in customer_blob, phrase
    assert "leave policy" not in customer_blob

    # Employee mode (valid token) DOES send employee knowledge
    with patch("main.httpx.post") as mock_post:
        mock_post.return_value = ollama_response(
            200, json_body={"message": {"content": "ok"}}
        )
        resp = tc.post(
            "/ask",
            json={"message": "How do I request leave?", "mode": "employee"},
            headers=EMPLOYEE_HEADERS,
        )
    assert resp.status_code == 200
    employee_blob = json.dumps(mock_post.call_args.kwargs["json"]).lower()
    assert "leave policy" in employee_blob
    assert "5 days in advance" in employee_blob


def test_local_knowledge_fallback_still_works_when_ollama_is_unreachable():
    """Unknown question + dead Ollama => mode-specific fallback text."""
    tc, _ = make_client({"LLM_PROVIDER": "ollama"})

    with patch("main.httpx.post", side_effect=httpx.ConnectError("down")):
        resp = tc.post(
            "/ask",
            json={"message": "totally random gibberish question xyz", "mode": "customer"},
        )
    assert resp.status_code == 200
    lower = resp.json()["answer"].lower()
    assert "don't have an answer" in lower or "sorry" in lower

    with patch("main.httpx.post", side_effect=httpx.ConnectError("down")):
        resp2 = tc.post(
            "/ask",
            json={"message": "totally random gibberish question xyz", "mode": "employee"},
            headers=EMPLOYEE_HEADERS,
        )
    assert resp2.status_code == 200
    assert "contact hr" in resp2.json()["answer"].lower()


def test_invalid_mode_still_defaults_to_customer_with_provider_enabled():
    """Pre-existing mode-validation contract is unchanged."""
    tc, _ = make_client({"LLM_PROVIDER": "ollama"})
    with patch(
        "main.httpx.post",
        return_value=ollama_response(200, json_body={"message": {"content": "x"}}),
    ):
        resp = tc.post("/ask", json={"message": "test", "mode": "invalid"})
    assert resp.status_code == 200
    assert resp.json()["mode"] == "customer"
