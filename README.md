# BusinessBridge AI

A functional, mobile-friendly web prototype of an AI-powered business assistant for businesses across different industries.

## Project Purpose

This prototype demonstrates two use cases for an AI-powered business assistant:

1. **Employee Assistant**: Helps employees find workplace information and understand routine business processes (leave policies, vacation policy, work hours, onboarding, expense reimbursement).

2. **Customer Assistant**: Helps customers find answers to frequently asked questions about products, services, delivery, opening hours, and support.

This is a general-purpose business concept built as a capstone project for the 3MTT × Meta AI Skills Development programme.

## Features

- **Two selectable modes**: Employee Assistant and Customer Assistant, with the selected mode reset on page load
- **Server-side API**: Python FastAPI backend with mode enforcement
- **Local knowledge lookup**: Primary answers are grounded in fictional sample data (customer knowledge from `frontend/sample-business.json`, employee knowledge from `knowledge/employee-business.json`); optional Groq or local Ollama generation uses only the knowledge permitted for the selected mode
- **Suggested questions**: Tap to quickly ask common questions (mode-specific)
- **Clear conversation**: Remove all chat history with one button
- **Responsive design**: Works on mobile phones, tablets, and desktops
- **Input validation**: Empty questions are handled gracefully
- **Mode isolation**: Customer Assistant never exposes employee-only information (enforced server-side); this separates knowledge *by mode* but does not authenticate the caller
- **Employee-mode gate**: `/ask` requires an `X-Employee-Token` header matching the backend's `EMPLOYEE_ACCESS_TOKEN` environment variable for `mode: "employee"`; fail closed (denied when the variable is unset or empty), constant-time comparison via `secrets.compare_digest`
- **CORS configuration**: Backend defaults to local development origins; set `CORS_ORIGINS` to a comma-separated allowlist for deployed frontend URLs
- **Transparency notice**: Clearly explains prototype uses sample information
- **Accessible design**: Semantic HTML, appropriate contrast, mobile-friendly touch targets

## Architecture

```
Web frontend (HTML/CSS/vanilla JS) → Python FastAPI backend → Local knowledge base
                                                ↘︎
                                   Optional LLM provider (Groq by default,
                                   local Ollama opt-in for development)
```

Employee and customer access are separated on the server side. The mode selector in the browser
determines which knowledge base is searched, but the server enforces that customer mode
never searches employee knowledge. **The current mode selector is NOT authentication**; it is a
convenience feature for switching between employee and customer perspectives. A technically
skilled user could modify the browser HTML to select a different mode. The server-side
knowledge selection function is the actual access control point.

**Employee-mode protection (temporary)**: the `/ask` endpoint now rejects `mode: "employee"`
requests unless they carry an `X-Employee-Token` header that matches the backend's
`EMPLOYEE_ACCESS_TOKEN` environment variable. Missing/empty variable or missing/wrong header
means denial (`403` when no token is configured on the server, `401` for missing/invalid
credentials) with no employee knowledge in the response. Comparison uses
`secrets.compare_digest` (constant time). **The mode selector and `mode` parameter remain
NOT authentication** — they only choose which knowledge base is searched; the header is the
actual gate. Because the public frontend does **not** embed any token, employee mode is
effectively **unavailable in the public deployment** until a proper authenticated sign-in
flow exists; the UI will show a clear "Employee mode requires valid credentials" /
"Employee mode is currently unavailable" message. See "Current Limitations".

## Project Structure

```
businessbridge-ai/
├── frontend/                 # Static site (deployed as Render Static Site)
│   ├── index.html            # Main HTML file with structure and markup
│   ├── styles.css            # CSS styling with responsive design and accessible colours
│   ├── app.js                # JavaScript logic for mode switching, chat handling, and API calls
│   └── sample-business.json  # Customer knowledge + empty employee topic keys (no answers)
├── main.py                   # FastAPI backend
├── requirements.txt          # Production/runtime Python dependencies
├── requirements-dev.txt      # Test and manual-tooling dependencies
├── .env.example              # Placeholder environment variables (commit this file)
├── .gitignore                # Git ignore rules
├── pytest.ini                # Pytest discovery configuration
├── knowledge/                # Backend-only knowledge (not published by the static site)
│   └── employee-business.json  # Employee knowledge (leave, vacation, hours, onboarding, expenses)
└── tests/                    # Test suite (mocked/local only)
    ├── backend_tests.py      # Backend, access-control, and knowledge-isolation tests
    └── provider_tests.py     # Groq default / Ollama provider tests
```

The `frontend/` directory is a self-contained static site. The backend (`main.py`) reads
`frontend/sample-business.json` for customer knowledge, and loads employee knowledge from
`knowledge/employee-business.json`. The `knowledge/` directory sits **outside** the static
publish directory, so employee answers are never downloadable as static files. The public
`frontend/sample-business.json` keeps the employee topic *keys* (for UI schema stability)
but their answer arrays are empty.

## How to Run the Prototype and API Locally

### 1. Install Python dependencies

For production/runtime only:

```bash
python3 -m pip install -r requirements.txt
```

For development and tests, install the development dependencies instead (this includes
the runtime dependencies plus `pytest` and the legacy manual Gemini smoke-test tooling):

```bash
python3 -m pip install -r requirements-dev.txt
```

### 2. Configure environment variables

Copy the `.env.example` file and replace the placeholder values with your actual credentials:

```bash
cp .env.example .env
```

Then edit `.env` with your Groq credentials:

```
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-20b
```

- **GROQ_API_KEY**: Get your free API key from [Groq Console](https://console.groq.com/)
- **GROQ_MODEL**: The model name to use for generation. `openai/gpt-oss-20b` is the default.

Then, optionally, enable employee mode by adding a strong random secret to `.env`:

```
EMPLOYEE_ACCESS_TOKEN=
```

- **EMPLOYEE_ACCESS_TOKEN** (optional, backend only): Shared secret required in the
  `X-Employee-Token` header for every `/ask` request with `mode: "employee"`.
  - **Leave it unset or empty (the default) to keep employee mode disabled — the backend
    fails closed and rejects all employee-mode requests with `403`.**
  - To enable it locally, generate a long random value on your own machine, e.g.
    `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`, and paste it into your
    **local, git-ignored** `.env` only.
  - **Never** commit this value, never put it in frontend code, and never paste it into
    issues, logs, or chat. `.env` is git-ignored for exactly this reason.

To test employee mode locally with the token set (do not use this pattern in the public
frontend — the token must stay server-side/distribution-controlled):

```bash
curl -s http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -H "X-Employee-Token: $EMPLOYEE_ACCESS_TOKEN" \
  -d '{"message": "How do I request leave?", "mode": "employee"}'
```

> **Important**: Never commit a `.env` file with real API keys or tokens. The `.env` file is
> excluded from Git (see `.gitignore`). The `.env.example` file contains placeholder values
> only and is safe to commit.

### 3. Start the FastAPI backend

```bash
python3 -m uvicorn main:app --host 127.0.0.1 --port 8000
```

The API will be available at `http://127.0.0.1:8000`.

**Note**: With the default Groq provider, if no `GROQ_API_KEY` is configured, the backend
will start successfully and serve local knowledge only. Groq calls will be skipped with a
configuration error message rather than failing.

### 4. Serve the frontend

```bash
cd frontend
python3 -m http.server 8080
```

The frontend will be available at `http://localhost:8080`.

### 5. Open the application in a browser

Open `http://localhost:8080` in your browser. You can stop the frontend server with `Ctrl+C` when done.

- Select a mode (Employee Assistant or Customer Assistant)
- Type a question or tap a suggested question
- Click Send or press Enter to receive an answer from the backend

## How to Run Tests

Install the development/test dependencies first:

```bash
python3 -m pip install -r requirements-dev.txt
```

Then run the suite:

```bash
python3 -m pytest -q
```

Tests can also be targeted explicitly:

```bash
python3 -m pytest tests/backend_tests.py tests/provider_tests.py -q
```

All tests are designed to work **without** a real API key. Groq and Ollama calls
are mocked, so the suite makes **no paid/external API requests**. It covers
knowledge separation, employee-token access control, validation, provider
selection (Groq default / Ollama optional), provider errors, and fallback
behaviour.

Test discovery is configured in `pytest.ini` (the test files are named
`*_tests.py`). Production and Render installs use `requirements.txt`; `pytest`
and the legacy Gemini smoke-test dependency are isolated in `requirements-dev.txt`.

### Testing with a real Groq API key (manual, optional)

1. Configure your `.env` file with a valid `GROQ_API_KEY`
2. Run the backend: `python3 -m uvicorn main:app --host 127.0.0.1 --port 8000`
3. Optional one-request smoke test: `python3 tests/groq_smoke_test.py live`

No test in the suite performs a real API call; real-key testing is manual only.

## Configuring Groq

### Required environment variables

| Variable | Description | Example |
|---|---|---|
| `GROQ_API_KEY` | Your Groq Console API key | `gsk_...` |
| `GROQ_MODEL` | Model name for generation | `openai/gpt-oss-20b` |

### Model selection

The default model is `openai/gpt-oss-20b`. To use a different model, set the `GROQ_MODEL` environment variable to the desired model identifier. Verify current model support against [Groq's official documentation](https://console.groq.com/docs/models).

### Free tier considerations

- Groq offers a generous free tier
- Usage is metered; check [Groq Console](https://console.groq.com/) for your current limits
- The application will not make paid API calls automatically; a configured API key is required
- Rate limits, quotas, and timeout settings are controlled by Groq's API

## Optional: Local Ollama (development only)

Groq remains the **default** provider; nothing changes for existing
deployments. Ollama support is opt-in and intended for local development.

### Environment variables

| Variable | Description | Default |
|---|---|---|
| `LLM_PROVIDER` | `groq` (default) or `ollama`. Any other value is rejected at startup: the backend logs a clear error and serves local knowledge only — it never silently selects an unexpected provider. | `groq` |
| `OLLAMA_BASE_URL` | Ollama server base URL, used only when `LLM_PROVIDER=ollama`. Must be an `http(s)` URL. | `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | Model name; must already appear in `ollama list`. If empty while `LLM_PROVIDER=ollama`, the backend fails closed to local knowledge. | `qwen2.5:0.5b` |
| `LLM_TIMEOUT_SECONDS` | Per-request timeout for **both** providers, in seconds (valid range 1–60; invalid values fall back to the default). | `15` |

Provider selection is read **server-side only** from the environment at
startup. Request-body fields such as `provider` or `ollama_base_url` are
ignored and cannot redirect provider traffic.

### Enabling Ollama locally

1. Install and start Ollama on your own machine: `ollama serve`
2. Pull a small model that fits your hardware, e.g. `ollama pull qwen2.5:0.5b`
   (no model is bundled with or downloaded by this project)
3. Set in your **local, git-ignored** `.env`:

   ```bash
   LLM_PROVIDER=ollama
   # OLLAMA_BASE_URL and OLLAMA_MODEL default to the values above
   ```

4. Restart the backend and ask a question.

The backend calls Ollama's native `POST /api/chat` endpoint with
`stream: false`, an explicit bounded timeout, and strict response validation
(non-empty string `message.content`). Groq-only parameters such as
`reasoning_effort` are never sent to Ollama. If Ollama is unreachable, times
out, returns a non-success HTTP status, malformed JSON, or empty/non-string
content, the backend automatically falls back to the local knowledge base.
The `POST /ask` contract (HTTP 200 with `answer` + `mode`) never changes.

### Why the deployed Render service cannot use your local Ollama

- `127.0.0.1` is the loopback interface of the machine running the backend.
  On Render that points at the Render container itself — never at your phone
  or your laptop.
- Your device sits behind NAT/carrier networking with no inbound port, so
  there is no internet route to `127.0.0.1:11434` on your device.
- Ollama's API has **no authentication**, so exposing it publicly (tunnels or
  port forwarding) is unsafe and is out of scope for this project.

Production therefore keeps `LLM_PROVIDER=groq` (the default).

**Testing status**: Ollama support is implemented against Ollama's documented
`/api/chat` request/response shape and is covered by **mocked unit tests**
(`tests/provider_tests.py`). It has **not** been verified end-to-end with a
real downloaded model in this project, and this repository does not claim
otherwise.

## Current Limitations

- **Employee mode uses a shared-secret header, not real authentication (temporary
  protection)**: `/ask` now requires `X-Employee-Token` to match the backend's
  `EMPLOYEE_ACCESS_TOKEN` env var for `mode: "employee"`, compared with
  `secrets.compare_digest`, and **fails closed** (`403`) when the variable is unset or
  empty; missing/wrong header returns `401` with no employee knowledge
  (see `test_employee_mode_denied_*` in `tests/backend_tests.py`). Remaining limitations:
  - The mode selector and `mode` parameter are still **not** authentication — the header is
    the only gate.
  - The public frontend deliberately contains **no** token (enforced by
    `test_public_frontend_contains_no_employee_knowledge_or_token`), so **employee mode is
    unavailable in the public deployment**; users see a clear "credentials/unavailable"
    message. Enabling it requires an authenticated sign-in flow that does not exist yet.
  - One shared static secret for all employees: no per-user identity, no expiry, no
    revocation, no audit trail. Anyone who obtains the token can use it until it is rotated.
  - The token protects data in transit only over HTTPS and only as far as the secret stays
    secret — it is not a substitute for user login.
  - Until a real authenticated access flow exists, **do not place real confidential employee
    information in the knowledge base.**
- **No real LLM integration by default**: This prototype uses static local knowledge lookup
  (`sample-business.json` and `knowledge/employee-business.json`) as the primary answer source.
  Groq (default) and local Ollama integration are optional.
- **No live company data**: All information is from fictional sample data
- **Knowledge files are read once at startup**: Changes to knowledge files require a backend
  restart to take effect
- **Basic keyword matching**: Answers are found by matching message words against knowledge topics
  — not semantic understanding
- **Single answer per question**: Only the best-matching answer is returned (first match with
  highest word overlap score), or the configured provider's best response
- **No conversation memory**: Chat history is not retained across page reloads
- **Limited question coverage**: Knowledge base is finite and predefined
- **No user accounts or persistence**: No data is stored or collected
- **API key required for Groq**: Without `GROQ_API_KEY`, the backend serves local knowledge only
- **Monitor usage**: Groq metering applies when Groq is configured

## Future Improvements

- **Proper employee authentication**: Replace the shared-secret header with real per-user
  sign-in (accounts, sessions/JWT, HTTPS-only cookies) so employee mode can be enabled
  safely in the public deployment
- **Additional LLM providers**: Extend the current Groq/Ollama provider abstraction without
  changing the `/ask` contract
- **Retrieval-augmented generation (RAG)**: Combine local knowledge base with LLM generation
  for more flexible answers
- **Expanded knowledge base**: Add more topics for both employee and customer modes
- **Conversation memory**: Persist chat history in localStorage for session continuity
- **User preferences**: Remember selected mode and preferences
- **Multi-language support**: Internationalize the interface and knowledge base
- **Analytics**: Aggregate, anonymized usage statistics (no personal data collected)
- **Dark mode**: Additional visual theme option
- **Offline support**: Service worker for offline functionality

## Deploying to Render

This project is ready for deployment to Render as two separate services:
1. **Backend**: Python Web Service
2. **Frontend**: Static Site

### Backend (Web Service)

1. Create a new **Web Service** on Render
2. Connect your Git repository
3. Configure:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Environment Variables**:
     - `GROQ_API_KEY` = your Groq API key (from Groq Console)
     - `GROQ_MODEL` = `openai/gpt-oss-20b` (or your preferred model)
     - `CORS_ORIGINS` = your deployed frontend URL(s), comma-separated
       - Example: `https://your-frontend.onrender.com`
       - For multiple: `https://your-frontend.onrender.com,https://your-custom-domain.com`
     - `EMPLOYEE_ACCESS_TOKEN` = (optional, keep **unset** for public deployments)
       - Leave unset/empty to keep employee mode disabled (fail closed, `403`).
       - Only set this if you have a secure way to distribute the secret to intended
         users; never commit or expose the value. The public web frontend cannot send it.

### Frontend (Static Site)

1. Create a new **Static Site** on Render
2. Connect your Git repository (or use the same repo)
3. Configure:
   - **Build Command**: (leave empty - no build step needed)
   - **Publish Directory**: `frontend`
4. After the backend is deployed, open `frontend/index.html` and set `window.API_BASE_URL` to your backend URL:

   ```html
   <script>
     window.API_BASE_URL = 'https://your-backend.onrender.com';
   </script>
   ```

   The default (when left as `null`) is the local development URL `http://127.0.0.1:8000`.

### After Deployment

1. Deploy the backend first and note its URL (e.g., `https://businessbridge-backend.onrender.com`)
2. Edit `frontend/index.html` and set `window.API_BASE_URL` to that URL, then commit and push
3. Deploy the frontend (publish directory `frontend`)
4. Update the backend's `CORS_ORIGINS` environment variable to include the frontend URL
5. If Render auto-deploy is enabled for a service, pushing to the connected branch triggers a redeploy
