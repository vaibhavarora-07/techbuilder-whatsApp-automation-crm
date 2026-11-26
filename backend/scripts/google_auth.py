"""One-time helper: get a Google Calendar refresh token for GOOGLE_REFRESH_TOKEN.

1. Google Cloud Console → APIs & Services → enable "Google Calendar API".
2. Credentials → Create OAuth client ID → type "Desktop app" → download the JSON.
3. pip install google-auth-oauthlib
4. python scripts/google_auth.py path/to/client_secret.json
5. Sign in with the Google account whose calendar should hold the meetings.
6. Copy the printed values into backend/.env, then delete the JSON file.
"""

import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/calendar"]

if len(sys.argv) != 2:
    sys.exit("Usage: python scripts/google_auth.py client_secret.json")

flow = InstalledAppFlow.from_client_secrets_file(sys.argv[1], SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nAdd these to backend/.env:\n")
print(f"GOOGLE_CLIENT_ID={creds.client_id}")
print(f"GOOGLE_CLIENT_SECRET={creds.client_secret}")
print(f"GOOGLE_REFRESH_TOKEN={creds.refresh_token}")
