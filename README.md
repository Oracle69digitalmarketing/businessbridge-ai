# BusinessBridge AI

A functional, mobile-friendly web prototype of an AI-powered business assistant for businesses across different industries.

## Project Purpose

This prototype demonstrates two use cases for an AI-powered business assistant:

1. **Employee Assistant**: Helps employees find workplace information and understand routine business processes (leave policies, vacation policy, work hours, onboarding, expense reimbursement).

2. **Customer Assistant**: Helps customers find answers to frequently asked questions about products, services, delivery, opening hours, and support.

This is a general-purpose business concept built as a capstone project for the 3MTT × Meta AI Skills Development programme.

## Features

- **Two selectable modes**: Employee Assistant and Customer Assistant with persistent mode selection
- **Server-side API**: Python FastAPI backend with mode enforcement
- **Local knowledge lookup**: Answers grounded in fictional sample data (customer knowledge from `frontend/sample-business.json`, employee knowledge from `knowledge/employee-business.json`), not external AI models (known as "sample knowledge")
- **Suggested questions**: Tap to quickly ask common questions (mode-specific)
- **Clear conversation**: Remove all chat history with one button
- **Responsive design**: Works on mobile phones, tablets, and desktops
- **Input validation**: Empty questions are handled gracefully
- **Mode isolation**: Customer Assistant never exposes employee-only information (enforced server-side); this separates knowledge *by mode* but does not authenticate the caller
- **Employee-mode gate**: `/ask` requires an `X-Employee-Token` header matching the backend's `EMPLOYEE_ACCESS_TOKEN` environment variable for `mode: "employee"`; fail closed (denied when the variable is unset or empty), constant-time comparison via `secrets.compare_digest`
- **CORS configuration**: Backend configured for `http://localhost:8080` only; unrestricted origins disabled
- **Transparency notice**: Clearly explains prototype uses sample information
- **Accessible design**: Semantic HTML, appropriate contrast, mobile-friendly touch targets

## Architecture

```
Web frontend (HTML/CSS/vanilla JS) → Python FastAPI backend → Local knowledge base
               ↘︎                                        ↘︎
            Gemini API (configurable)                Approved business tools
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
├── requirements.txt          # Python dependencies
├── .env.example              # Placeholder environment variables (commit this file)
├── .gitignore                # Git ignore rules
├── knowledge/                # Backend-only knowledge (not published by the static site)
│   └── employee-business.json  # Employee knowledge (leave, vacation, hours, onboarding, expenses)
└── tests/                    # Directory for test files
```

The `frontend/` directory is a self-contained static site. The backend (`main.py`) reads
`frontend/sample-business.json` for customer knowledge, and loads employee knowledge from
`knowledge/employee-business.json`. The `knowledge/` directory sits **outside** the static
publish directory, so employee answers are never downloadable as static files. The public
`frontend/sample-business.json` keeps the employee topic *keys* (for UI schema stability)
but their answer arrays are empty.

## How to Run the Prototype and API Locally

### 1. Install Python dependencies

```bash
python3 -m pip install -r requirements.txt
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

**Note**: If no `GROQ_API_KEY` is configured, the backend will start successfully and serve
local knowledge only. Groq calls will be skipped with a configuration error message rather
than failing.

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

```bash
python3 tests/backend_tests.py
```

All tests are designed to work **without** a real Gemini API key. They test the backend
functionality including knowledge separation, validation, and error handling. The test suite
does not make any paid/external API calls.

If you want to test with a real Gemini API key:

1. Configure your `.env` file with a valid `GEMINI_API_KEY`
2. Run the backend: `python3 -m uvicorn main:app --host 127.0.0.1 --port 8000`
3. Run the tests: `python3 tests/backend_tests.py`

Some tests will then exercise the Gemini integration path (no real API calls made during test suite; set GEMINI_API_KEY in .env for manual testing).

### Running tests with pytest (if available)

If `pytest` is installed, tests can also be discovered and run:

```bash
python3 -m pytest tests/
```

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

## How to Run Tests

```bash
python3 tests/backend_tests.py
```

All tests are designed to work **without** a real Groq API key. They test the backend
functionality including knowledge separation, validation, and error handling. The test suite
does not make any paid/external API calls.

If you want to test with a real Groq API key:

1. Configure your `.env` file with a valid `GROQ_API_KEY`
2. Run the backend: `python3 -m uvicorn main:app --host 127.0.0.1 --port 8000`
3. Run the tests: `python3 tests/backend_tests.py`

Some tests will then exercise the Groq integration path (no real API calls made during test suite; set GROQ_API_KEY in .env for manual testing).

### Running tests with pytest (if available)

If `pytest` is installed, tests can also be discovered and run:

```bash
python3 -m pytest tests/
```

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
  Groq integration is optional.
- **No live company data**: All information is from fictional sample data
- **Knowledge files are read once at startup**: Changes to knowledge files require a backend
  restart to take effect
- **Basic keyword matching**: Answers are found by matching message words against knowledge topics
  — not semantic understanding
- **Single answer per question**: Only the best-matching answer is returned (first match with
  highest word overlap score), or the Groq model's best response
- **No conversation memory**: Chat history is not retained across page reloads
- **Limited question coverage**: Knowledge base is finite and predefined
- **No user accounts or persistence**: No data is stored or collected
- **API key required for Groq**: Without `GROQ_API_KEY`, the backend serves local knowledge only
- **Monitor usage**: Groq metering applies when Groq is configured

## Future Improvements

- **Proper employee authentication**: Replace the shared-secret header with real per-user
  sign-in (accounts, sessions/JWT, HTTPS-only cookies) so employee mode can be enabled
  safely in the public deployment
- **Groq API integration**: Configure via `GROQ_API_KEY` and `GROQ_MODEL` environment variables
  for optional LLM-powered answers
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
5. Both services will auto-redeploy when you push to your repository