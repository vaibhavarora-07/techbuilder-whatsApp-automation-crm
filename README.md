# TechBuilder CRM + WhatsApp Booking Agent

A CRM for TechBuilder with an AI agent on WhatsApp (+91 93660 46155). The agent talks to potential clients, learns what they need, explains how TechBuilder can help using your knowledge base, and books a **Discovery and Showcase Meeting**. Every chat, detail and meeting lands in the CRM, where the team can take over any conversation.

```
Client on WhatsApp ──► Meta Cloud API ──webhook──► FastAPI backend ──► Claude agent (tools: save lead, find slots, book,
                                                         │                               reschedule, cancel, hand off)
                                                         ▼
                                     PostgreSQL (contacts, chats, leads, meetings, notes, history)
                                                         ▲
                                     React CRM (login, inbox, contacts, pipeline, meetings, settings)
```

## What's inside

| Part | What it does |
| --- | --- |
| **WhatsApp agent** | Runs on Google Gemini's free tier (or Groq free, or Claude). Replies in 1–3 short WhatsApp-style messages with typing indicators and human-speed pauses. Waits ~4 s so a client can send several messages, then answers them together. Mirrors English / Hindi / Hinglish. Never quotes prices (per the pricing policy) and hands off to the team when needed. If asked, it says honestly that it's TechBuilder's assistant. |
| **Knowledge base** | `backend/knowledge/techbuilder_knowledge_base.md` (your doc). Editable live in the CRM under **Knowledge base**, and the next reply uses it. No retraining. |
| **Booking** | Offers 3 slots as tappable WhatsApp buttons, from your working hours minus existing meetings (with a buffer) and Google Calendar busy time. Books, reschedules, cancels. |
| **CRM** | Dashboard (conversation → meeting funnel), Inbox with **AI replies / I'll reply** switch, Contacts, Pipeline (drag and drop), Meetings, Notes, full per-client history, Team management. |
| **Auth** | Email + password (bcrypt), httpOnly cookie sessions, 15-min access tokens, rotating refresh tokens with theft detection, login rate limiting, CSRF protection, admin / member roles. |
| **Automations** | 24 h and 1 h meeting reminders (approved templates), optional Google Meet links + calendar invites, optional email alerts to the team. |
| **Test the agent** | A playground in the CRM that runs the real agent without WhatsApp, showing what it did each turn (saved details, offered slots, booked, handed off). |

## 1. Run it on your computer (Windows)

**Quick way:** double-click **`setup.bat`** once. It installs Python 3.12 and Node.js if they're missing, sets up a local SQLite database and asks you to create your admin login. After that, double-click **`start.bat`** whenever you want to run the CRM; it opens http://localhost:5173. To turn on the AI agent, get a free Gemini key at https://aistudio.google.com/apikey, paste it into `backend\.env` after `LLM_API_KEY=` and restart `start.bat`.

**Manual way (PostgreSQL / Supabase):** you need **Python 3.11+**, **Node.js 20+** and **PostgreSQL 15+** (or a free Supabase project).

```powershell
# Database (skip if using Supabase): create a database called techbuilder_crm
#   psql -U postgres -c "CREATE USER techbuilder WITH PASSWORD 'techbuilder';"
#   psql -U postgres -c "CREATE DATABASE techbuilder_crm OWNER techbuilder;"

cd "D:\Techbuilder CRM\backend"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          # then fill in at least DATABASE_URL, JWT_SECRET, LLM_API_KEY
alembic upgrade head            # creates the tables
python -m app.cli create-admin --email you@techbuilder.in --name "Vaibhav"
uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```powershell
cd "D:\Techbuilder CRM\frontend"
npm install
npm run dev
```

Open http://localhost:5173, sign in, and go to **Test the agent** to chat with it before connecting WhatsApp.

> **Supabase:** copy the connection string from Project Settings → Database → URI and change `postgresql://` to `postgresql+psycopg://`. Use the *session pooler* string if your host only supports IPv4.

## 2. Connect WhatsApp (+91 93660 46155)

1. **Meta Business Manager** → complete **Business Verification**.
2. **developers.facebook.com** → create an app (type *Business*) → add **WhatsApp**.
3. **Add the phone number.**
   - If the number is on the **WhatsApp Business app** and you want to keep using the app, onboard through a provider that supports **Coexistence** (e.g. 360dialog, Interakt, AiSensy, Wati). The app and the API then share the number.
   - Otherwise, register it directly with the Cloud API. Registering removes it from the app, and the existing chat history is lost.
4. **Permanent token:** Business Settings → System users → add an admin system user → assign the app and WhatsApp account → *Generate token* with `whatsapp_business_messaging` and `whatsapp_business_management`. Put it in `WHATSAPP_ACCESS_TOKEN`.
5. Copy the **Phone number ID** → `WHATSAPP_PHONE_NUMBER_ID`, and **App secret** (App settings → Basic) → `WHATSAPP_APP_SECRET`.
6. **Webhook:** WhatsApp → Configuration →
   - Callback URL: `https://YOUR-DOMAIN/api/webhook/whatsapp`
   - Verify token: the value of `WHATSAPP_VERIFY_TOKEN`
   - Subscribe to the **messages** field.

   For local testing, expose port 8000 with `ngrok http 8000` or Cloudflare Tunnel.
7. Restart the backend. **Settings → Connections** shows green ticks when everything is configured.

### Templates to create (WhatsApp Manager → Message templates, category **Utility**)

The agent's own replies need no templates, because clients message first. Templates are only needed for reminders and for messaging someone after 24 hours of silence.

| Name (example) | Body | Put the name in |
| --- | --- | --- |
| `meeting_reminder_24h` | Hi {{1}}, a reminder that your TechBuilder meeting is on {{2}} (IST). Join here: {{3}} | `TEMPLATE_REMINDER_24H` |
| `meeting_reminder_1h` | Hi {{1}}, we're meeting in about an hour ({{2}} IST). Link: {{3}} | `TEMPLATE_REMINDER_1H` |
| `follow_up` | Hi {{1}}, following up on your enquiry with TechBuilder. Reply here whenever you're ready to continue. | send from the Inbox when the window is closed |

## 3. Optional connections

- **Google Calendar + Meet links + invites:** follow the steps at the top of `backend/scripts/google_auth.py`, then put the three values in `.env`. Without it, set a default meeting link in **Settings** and invites aren't emailed.
- **Email alerts:** fill `SMTP_*` and `TEAM_ALERT_EMAILS` to get an email for each booking and handoff. The CRM inbox always shows them with an amber "Waiting for team" marker.

## 4. Deploy

### Vercel (free Hobby plan) + Neon Postgres

The app sets itself up on first start: it creates the database tables, then creates the first admin from `INITIAL_ADMIN_*` (only while no users exist). Nothing needs to run from your computer.

1. Create a free Postgres database at neon.tech and copy its connection string (connection pooling on). The plain `postgresql://…` string works as-is.
2. Import the GitHub repo in Vercel with the **Services** preset: backend (FastAPI) at `/api`, frontend (Vite) at `/`.
3. Add these environment variables:
   - `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `ENABLE_SCHEDULER=false`
   - `DATABASE_URL`, `JWT_SECRET` (long random string), `FRONTEND_ORIGIN=https://<project>.vercel.app`
   - `INITIAL_ADMIN_EMAIL`, `INITIAL_ADMIN_PASSWORD`, `INITIAL_ADMIN_NAME`
   - `LLM_PROVIDER=gemini` and `LLM_API_KEY` (free key from aistudio.google.com/apikey), plus the `WHATSAPP_*` values when ready
4. Deploy, open `/api/health`, and sign in. Then change your password under **Your account** and delete `INITIAL_ADMIN_PASSWORD` from Vercel.

Limits on Hobby: cron jobs run at most once a day, so meeting reminders are off (`ENABLE_SCHEDULER=false`). Hobby is intended for non-commercial use.

### Docker on any server

Any server that runs Docker (a ₹500–1,000/month VPS, Railway, Render, AWS Lightsail):

```bash
cp backend/.env.example backend/.env   # fill it in; set ENVIRONMENT=production, COOKIE_SECURE=true, a strong JWT_SECRET,
                                       # FRONTEND_ORIGIN=https://crm.yourdomain.com
docker compose up -d --build
docker compose exec app python -m app.cli create-admin --email you@techbuilder.in --name "Vaibhav"
```

Put HTTPS in front with Caddy or Nginx. The built CRM is served from the same domain as the API. Run **one** app instance. The agent's per-chat lock, message debounce and reminder scheduler run in-process. Scaling to several instances would need Redis and a job queue.

## 5. AI provider

| `LLM_PROVIDER` | Cost | Key from | Notes |
| --- | --- | --- | --- |
| `gemini` (default) | Free tier | aistudio.google.com/apikey | Default model `gemini-3.8-flash`. On the free tier Google may use prompts to improve its products. |
| `groq` | Free tier | console.groq.com/keys | Default model `openai/gpt-oss-120b`; tight per-minute limits. |
| `anthropic` | Paid | console.anthropic.com | Set `ANTHROPIC_API_KEY`. |
| `openai` | Varies | any OpenAI-compatible API | Also set `LLM_BASE_URL` and `AGENT_MODEL`. |

Set `AGENT_MODEL` to pick a specific model ID from the provider's console. If the free quota runs out, the client gets the polite fallback message and the chat is flagged for the team.

## 6. How the agent behaves

- **Persona and rules:** `backend/app/services/agent/prompt.py`. Tone, one-question-at-a-time, pricing rules, handoff rules and honesty all live here. Add business-specific tweaks without code in **Settings → Extra instructions**.
- **Tools:** `backend/app/services/agent/tools.py`.
  - `update_lead_profile` saves what the client says and moves the lead New → Engaged → Qualified.
  - `find_meeting_slots` sends tappable slot buttons; `book_meeting` needs a name and email first.
  - `reschedule_meeting`, `cancel_meeting`, `get_my_meeting`.
  - `handoff_to_team` flags the chat "Waiting for team" and alerts you. The agent keeps helping with other questions meanwhile.
- **Taking over:** reply from the Inbox (or switch to **I'll reply**). The AI pauses for that chat until you hand it back with **AI replies**.
- **If the AI fails** (API down or no key), the client gets one polite "the team will get back to you" message, and the chat is flagged for you.
- **24-hour rule:** free-form replies only work within 24 h of the client's last message. After that the Inbox switches to sending a template.

## 7. Tests

```powershell
cd backend
pip install -r requirements-dev.txt
pytest -q                       # SQLite by default; set TEST_DATABASE_URL to run on Postgres
```

35 tests cover auth (rotation, reuse detection, rate limit, roles), booking rules, the webhook (signature, dedupe, status receipts, takeover, 24 h window) and full agent conversations with a scripted LLM.

## 8. Project layout

```
backend/
  app/
    api/            auth, users, conversations (inbox), contacts, appointments, dashboard, settings, playground, webhook
    services/
      agent/        prompt.py (persona + rules), tools.py, runner.py (tool loop, bubbles), llm.py
      inbound.py    webhook → CRM → debounced agent reply
      messaging.py  contacts, conversations, sending via WhatsApp
      booking.py    availability and booking rules
      whatsapp.py   Cloud API client
      google_calendar.py, scheduler.py (reminders), notifier.py (email)
    models.py       database tables
  alembic/          migrations
  knowledge/        techbuilder_knowledge_base.md (seed for the knowledge base)
  tests/
frontend/           React + TypeScript + Tailwind CRM
Dockerfile, docker-compose.yml
```

## 9. Before going live

- Fill the `[TB to fill]` placeholders in the knowledge base (meeting length, hours, portfolio link, company intro). The agent deliberately won't invent them.
- Replace the example project types with real case studies.
- Test 20–30 conversations in **Test the agent**, including price pushback, Hinglish, off-topic requests and rescheduling.
- Add a privacy notice link to your WhatsApp profile (India's DPDP Act). Admins can delete a contact and all their data from the contact page.
