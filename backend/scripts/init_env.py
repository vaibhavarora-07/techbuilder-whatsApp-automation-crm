"""Create backend/.env for local use (SQLite + a random JWT secret) if it doesn't exist yet."""

import secrets
from pathlib import Path

env = Path(__file__).resolve().parent.parent / ".env"
if env.exists():
    print("backend/.env already exists - keeping it.")
else:
    env.write_text(
        "# TechBuilder CRM - local settings. Keep this file private.\n"
        "ENVIRONMENT=development\n"
        "DATABASE_URL=sqlite:///./techbuilder.db\n"
        "FRONTEND_ORIGIN=http://localhost:5173\n"
        f"JWT_SECRET={secrets.token_urlsafe(48)}\n"
        "COOKIE_SECURE=false\n\n"
        "# Paste your Anthropic API key after the = sign to turn on the AI agent, then restart start.bat\n"
        "ANTHROPIC_API_KEY=\n"
        "AGENT_MODEL=claude-sonnet-5-5\n\n"
        "# WhatsApp Cloud API - fill in when your Meta setup is ready (see README)\n"
        "WHATSAPP_PHONE_NUMBER_ID=\n"
        "WHATSAPP_ACCESS_TOKEN=\n"
        "WHATSAPP_APP_SECRET=\n"
        "WHATSAPP_VERIFY_TOKEN=techbuilder-verify\n"
        "TEMPLATE_REMINDER_24H=\n"
        "TEMPLATE_REMINDER_1H=\n",
        encoding="utf-8",
    )
    print("Created backend/.env (local SQLite database).")
