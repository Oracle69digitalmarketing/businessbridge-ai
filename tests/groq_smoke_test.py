"""Smoke test for Groq API integration.

This test makes exactly one Groq API request when GROQ_API_KEY is configured
in the .env file. It does not run automatically and must be invoked manually.

Usage:
    python3 tests/groq_smoke_test.py diagnostic   # local diagnostic only
    python3 tests/groq_smoke_test.py               # makes one real API request

If no API key is configured: prints configuration guide, no API request
"""

import json
import os
import socket
import sys
from urllib.request import urlopen, Request

from dotenv import load_dotenv

# Load environment variables from .env file (same as the backend)
load_dotenv()

# Read configuration without exposing credentials
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")


def _check_dns_connectivity(host: str, path: str = "/") -> bool:
    """Check DNS and basic HTTPS connectivity to a host.

    This does NOT send an API key or make any API request. It only verifies
    that the hostname resolves and an HTTPS connection can be established.
    A non-200 status still counts as reachable; only resolution failures or
    connection refusals count as unreachable.
    """
    try:
        # Resolve hostname via DNS
        addr = socket.gethostbyname(host)
    except Exception:
        return False
    try:
        # Attempt a minimal HTTPS GET request (no API key or auth sent)
        url = f"https://{host}{path}"
        req = Request(url, method="GET", data=None, headers={"User-Agent": "smoke-test"})
        with urlopen(req, timeout=5) as resp:
            # We only care that a response was received; status code is
            # not proof of API validity. Any response means the host is reachable.
            return True
    except Exception:
        # urlopen may raise for 4xx/5xx, but a response still means reachable
        if hasattr(e, "code") and 400 <= e.code < 600:
            return True
        return False


def run_diagnostic_mode() -> None:
    """Run local-only diagnostics without making a Groq API request.

    Checks:
    - Whether the API key is configured (without printing it)
    - Which model is configured
    - The installed groq SDK version
    - Basic DNS and HTTPS connectivity to Groq's API host (api.groq.com)
      without sending any authentication or generating content.

    This is purely a connectivity/configuration check. It does NOT prove
    that the API key or model are valid.
    """
    print("=" * 60)
    print("GROQ API LOCAL DIAGNOSTIC")
    print("=" * 60)

    # API key presence check (without exposing the key)
    api_key_configured = bool(GROQ_API_KEY and GROQ_API_KEY != "your_groq_api_key_here")
    print(f"\n1. API key configured: {api_key_configured}")
    if not api_key_configured:
        print("   (set GROQ_API_KEY in .env to enable real API requests)")

    # Configured model
    print(f"\n2. Configured model: {GROQ_MODEL}")

    # Installed groq SDK version
    try:
        import groq
        version = getattr(groq, "__version__", "unknown")
        print(f"\n3. groq SDK version: {version}")
    except Exception:
        print("\n3. groq SDK version: unavailable")

    # DNS/HTTPS connectivity to Groq API host
    print("\n4. DNS/HTTPS connectivity:")
    groq_host = "api.groq.com"
    connected = _check_dns_connectivity(groq_host)
    print(f"   {groq_host}: {'connectable' if connected else 'not reachable'}")
    if not connected:
        print("   Note: This does NOT indicate API key or model validity.")
        print("   It only checks basic network connectivity to the host.")

    print("\n" + "=" * 60)
    print("Diagnostic complete. No API request was made.")
    print("=" * 60)


def run_live_test() -> None:
    """Make exactly one Groq API request.

    This makes one small API request using the configured model and
    prints the result or a concise diagnostic. Only use this when
    you intentionally want to test the real API.

    This will NOT retry on failure.
    """
    import groq as groq_sdk

    print("=" * 60)
    print("GROQ API LIVE TEST")
    print("=" * 60)

    # Check if API key is configured
    if not GROQ_API_KEY or GROQ_API_KEY == "your_groq_api_key_here":
        print("\n⚠️  Groq API key not configured.")
        print("\nTo enable the live test:")
        print("  1. Copy .env.example to .env: cp .env.example .env")
        print("  2. Edit .env and add your Groq API key from console.groq.com:")
        print("     GROQ_API_KEY=your_actual_key_here")
        print("     (Get your key at: https://console.groq.com/)")
        print("\nThe live test will make one small API request using the")
        print(f"configured model: {GROQ_MODEL}")
        print("\nNo API request was made during this run.")
        return

    # API key is configured - make exactly one request
    print(f"\nMaking one Groq API request using model: {GROQ_MODEL}")
    print("-" * 60)

    try:
        client = groq_sdk.Client(api_key=GROQ_API_KEY)

        # Make a minimal completion request - short prompt asking for plain-text answer
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "user", "content": "Reply with exactly: Groq connection works."},
            ],
            max_tokens=50,
            temperature=0.0,
        )

        # Extract response, checking finish_reason and refusal
        if response and response.choices and response.choices[0].message:
            answer = response.choices[0].message.content
            finish_reason = getattr(response.choices[0], 'finish_reason', None)
            refusal = getattr(response.choices[0].message, 'refusal', None)

            # Handle None content gracefully
            if answer:
                answer = answer.strip()
            else:
                answer = ""

            # If content is empty but there was a refusal, show it
            if not answer and refusal:
                answer = f"(refusal: {refusal})"

            # If still empty, note the finish reason
            if not answer:
                print(f"\n✅ SUCCESS: Groq API request completed")
                print(f"   Model used: {GROQ_MODEL}")
                print(f"   Finish reason: {finish_reason}")
                print(f"   Answer: {answer if answer else '(empty response)'}")
            else:
                print("\n✅ SUCCESS: Groq API request completed")
                print(f"   Model used: {GROQ_MODEL}")
                print(f"   Answer: {answer}")
        else:
            print("\n⚠️  API returned empty response")

    except groq_sdk.AuthenticationError:
        print("\n⚠️  Authentication error: Invalid API key.")
        print("   Verify your GROQ_API_KEY in .env is correct.")
        print("   Get a key at: https://console.groq.com/")

    except groq_sdk.RateLimitError:
        print("\n⚠️  Rate limit exceeded: Too many requests in a short time.")
        print("   Wait a moment and try again, or check your quota at")
        print("   https://console.groq.com/")

    except groq_sdk.BadRequestError as e:
        print(f"\n⚠️  Bad request: {e}")
        print("   The model or prompt may be invalid.")
        print("   Verify the model name is supported and try again.")

    except groq_sdk.NotFoundError:
        print("\n⚠️  Model not found: The configured model may no longer be available")
        print("   Check GROQ_MODEL in your .env file.")
        print("   Supported models: https://console.groq.com/docs/models")

    except groq_sdk.TimeoutError:
        print("\n⚠️  Request timeout: The request timed out.")
        print("   The model may be overloaded or the network may be slow.")
        print("   Try again, or consider increasing the timeout.")

    except groq_sdk.InternalServerError:
        print("\n⚠️  Server error: The Groq service encountered a problem.")
        print("   This may be a temporary issue. Wait a moment and try again.")

    except groq_sdk.APIError as e:
        print(f"\n⚠️  Groq API error: {type(e).__name__}")
        print("   This may indicate a quota limit, rate limit, or service issue.")

    except Exception as e:
        # Catch-all: display concise diagnostic, no traceback
        print(f"\n⚠️  Unexpected error: {type(e).__name__}: {e}")
        print("   Contact support if this persists without an obvious cause.")

    print("-" * 60)
    print("\nLive test complete.")


if __name__ == "__main__":
    # If the first argument is "diagnostic", run local-only diagnostics
    if len(sys.argv) > 1 and sys.argv[1] == "diagnostic":
        run_diagnostic_mode()
    elif len(sys.argv) > 1 and sys.argv[1] == "live":
        # Live mode - makes exactly one Groq API request
        # Only run when explicitly invoked with "live" argument
        run_live_test()
    else:
        # No arguments: show usage guidance (no API request made)
        print("Groq Smoke Test")
        print("=" * 40)
        print("Usage:")
        print("  python3 tests/groq_smoke_test.py diagnostic  # local diagnostic only")
        print("  python3 tests/groq_smoke_test.py live        # makes one real API request")
        print()
        print("If no API key is configured, the diagnostic will guide you")
        print("on setting up GROQ_API_KEY in .env.")