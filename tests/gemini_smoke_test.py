"""Smoke test for Google Gemini API integration.

This test makes exactly one real API request when GEMINI_API_KEY is configured
in the .env file. It does not run automatically and must be invoked manually.

Usage:
    python3 tests/gemini_smoke_test.py

If no API key is configured: prints configuration guide, no API request
"""

import json
import os
import socket
import sys
from urllib.request import urlopen, Request
from google.genai import types as genai_types

# Load environment variables from .env file (same as the backend)
from dotenv import load_dotenv
load_dotenv()

# Read configuration without exposing credentials
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flask")


def _check_dns_connectivity(host: str, path: str = "/") -> bool:
    """Check DNS and basic HTTPS connectivity to a host.

    This does NOT send an API key or generate content. It only verifies
    that the hostname resolves and an HTTPS connection can be established.
    A non-200 status (e.g., 404) still counts as reachable; only
    resolution failures or connection refusals count as unreachable.
    """
    try:
        # Resolve hostname via DNS
        addr = socket.gethostbyname(host)
    except Exception:
        return False
    try:
        # Attempt a minimal HTTPS GET request (no API key sent)
        url = f"https://{host}{path}"
        req = Request(url, method="GET", data=None, headers={"User-Agent": "smoke-test"})
        with urlopen(req, timeout=5) as resp:
            # We only care that a response was received; status code is
            # not a proof of API key validity. Any response means the host
            # is reachable over HTTPS.
            return True
    except Exception as e:
        # urlopen raises HTTPError for 4xx/5xx, but a response still
        # means the host is reachable over HTTPS.
        if hasattr(e, "code") and 400 <= e.code < 600:
            return True
        return False


def run_diagnostic_mode() -> None:
    """Run local-only diagnostics without making a Gemini API request.

    Checks:
    - Whether the API key is configured (without printing it)
    - Which model is configured
    - The installed google-genai version
    - Basic DNS and HTTPS connectivity to Google's Gemini API host
    """
    print("=" * 60)
    print("GEMINI API LOCAL DIAGNOSTIC")
    print("=" * 60)

    # API key presence check (without exposing the key)
    api_key_configured = bool(GEMINI_API_KEY and GEMINI_API_KEY != "your_gemini_api_key_here")
    print(f"\n1. API key configured: {api_key_configured}")
    if not api_key_configured:
        print("   (set GEMINI_API_KEY in .env to enable real API requests)")

    # Configured model
    print(f"\n2. Configured model: {GEMINI_MODEL}")

    # Installed google-genai version
    try:
        import google.genai
        version = getattr(google.genai, "__version__", "unknown")
        print(f"\n3. google-genai version: {version}")
    except Exception:
        print("\n3. google-genai version: unavailable")

    # DNS/HTTPS connectivity to Gemini API host
    print("\n4. DNS/HTTPS connectivity:")
    gemini_host = "generativelanguage.googleapis.com"
    connected = _check_dns_connectivity(gemini_host)
    print(f"   {gemini_host}: {'connectable' if connected else 'not reachable'}")
    if not connected:
        print("   Note: This does NOT indicate API key or model validity.")
        print("   It only checks basic network connectivity to the host.")

    print("\n" + "=" * 60)
    print("Diagnostic complete. No API request was made.")
    print("=" * 60)


def run_smoke_test():
    """Run the Gemini smoke test.

    - If no API key is configured: prints configuration guide, no API request
    - If API key configured: makes exactly one API request, prints result
    - Handles errors gracefully without exposing credentials
    """
    print("=" * 60)
    print("GEMINI API SMOKE TEST")
    print("=" * 60)

    # Check if API key is configured
    api_key_configured = bool(GEMINI_API_KEY and GEMINI_API_KEY != "your_gemini_api_key_here")

    if not api_key_configured or GEMINI_API_KEY == "your_gemini_api_key_here":
        print("\n⚠️  Google Gemini API key not configured.")
        print("\nTo enable the smoke test:")
        print("  1. Copy .env.example to .env: cp .env.example .env")
        print("  2. Edit .env and add your Gemini API key from AI Studio:")
        print("     GEMINI_API_KEY=your_actual_key_here")
        print("     (Get your free key at: https://ai.google.dev/)")
        print("\nThe smoke test will then make one real API request using the")
        print(f"configured model: {GEMINI_MODEL}")
        print("\nNo API request was made during this run.")
        return

    # API key is configured - make exactly one request
    print(f"\nMaking one Gemini API request using model: {GEMINI_MODEL}")
    print(f"Test prompt: \"In two sentences, explain one way a small Nigerian business can attract more customers.\"")
    print("-" * 60)

    import httpx

    try:
        from google import genai as google_genai

        client = google_genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=genai_types.HttpOptions(
                timeout=60000,
            ),
        )

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents="In two sentences, explain one way a small Nigerian business can attract more customers.",
            config={
                "temperature": 0.7,
                "max_output_tokens": 256,
            },
        )

        # Extract response
        if response and response.text:
            answer = response.text.strip()
            print("\n✅ SUCCESS: Gemini API request completed")
            print(f"   Model used: {GEMINI_MODEL}")
            print(f"   Answer: {answer}")
        else:
            print("\n⚠️  API returned empty response")
            print("   The model may have refused the prompt or hit a limit.")

    except httpx.ConnectError:
        print("\n⚠️  Connection error: Could not connect to the Gemini API.")
        print("   Check your network connectivity and that the API endpoint is reachable.")

    except httpx.ConnectTimeout:
        print("\n⚠️  Connection timeout: The request timed out waiting to connect.")
        print("   Try again later or check network connectivity.")

    except httpx.RemoteProtocolError:
        print("\n⚠️  Remote protocol error: The server disconnected without sending a response.")
        print("   This may be a temporary service issue.")

    except httpx.ReadTimeout:
        print("\n⚠️  Read timeout: The server sent no data within the allowed time.")
        print("   The model may be overloaded or the request may be too large.")

    except httpx.WriteTimeout:
        print("\n⚠️  Write timeout: The request could not be sent within the allowed time.")

    except httpx.HTTPStatusError as e:
        # Check for 504 DEADLINE_EXCEEDED specifically
        if e.response is not None and e.response.status_code == 504:
            print("\n⚠️  HTTP 504 DEADLINE_EXCEEDED: The request took too long to complete.")
            print("   This may be because the model is still warming up or the")
            print("   API is temporarily overloaded. It does NOT necessarily mean")
            print("   your API key is invalid or your quota is exhausted.")
            print("   Wait a moment and try again, or consider increasing the")
            print("   request timeout.")
        else:
            print(f"\n⚠️  HTTP status error: {e}")
            print("   This may indicate a quota limit, rate limit, or temporary")
            print("   service issue.")

    except httpx.TimeoutException:
        print("\n⚠️  Request timeout: The overall request timed out.")
        print("   Consider increasing the timeout or trying again later.")

    except httpx.NetworkError as e:
        print(f"\n⚠️  Network error: {e}")
        print("   Check your network connectivity.")

    except google_genai.errors.APIError as e:
        # APIError is the base class; inspect status code for subclass-like behavior
        code = getattr(e, "code", None)
        status = getattr(e, "status", None)
        message = getattr(e, "message", None)
        details = getattr(e, "details", None)
        print(f"\n⚠️  Gemini API error")
        if code:
            print(f"   Code: {code}")
        if status:
            print(f"   Status: {status}")
        if message:
            print(f"   Message: {message}")
        if details:
            # Do not print details that could expose credentials; show generic hint
            print(f"   Details: {str(details)[:200]}")
        print("   This may indicate a quota limit, rate limit, permission issue,")
        print("   or a temporarily unavailable model.")

    except google_genai.errors.ClientError:
        print("\n⚠️  Client error: The request was malformed or the model/method")
        print("   is not supported. Verify the model name and prompt are valid.")
        print("   See: https://ai.google.dev/gemini-api/docs/reference/rest")

    except google_genai.errors.ServerError:
        print("\n⚠️  Server error: The Gemini API encountered a problem.")
        print("   This may be a temporary service issue. Wait a moment and")
        print("   try again, or check the service status at:")
        print("   https://aistudio.google.com/")

    except google_genai.errors.UnknownApiResponseError:
        print("\n⚠️  Unknown API response: The server returned a response that")
        print("   could not be parsed. This may indicate a server-side issue.")

    except Exception as e:
        # Catch-all: display concise diagnostic, no traceback
        print(f"\n⚠️  Unexpected error: {type(e).__name__}: {e}")
        print("   Contact support if this persists without an obvious cause.")

    print("-" * 60)
    print("\nSmoke test complete. No further API requests will be made.")


if __name__ == "__main__":
    # If the first argument is "diagnostic", run local-only diagnostics
    if len(sys.argv) > 1 and sys.argv[1] == "diagnostic":
        run_diagnostic_mode()
    else:
        run_smoke_test()