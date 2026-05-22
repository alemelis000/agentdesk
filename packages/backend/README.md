# AgentDesk Backend

FastAPI backend for local AgentDesk sessions.

```powershell
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

By default command execution runs in demo mode and does not execute host commands. For trusted local development only:

```powershell
$env:AGENTDESK_ENABLE_HOST_SUBPROCESS="true"
```

Primary surfaces:

- `GET /health`
- `GET /v1/files/tree`
- `POST /v1/files/read`
- `POST /v1/files/write`
- `POST /v1/commands`
- `POST /v1/browser/screenshot`
- `WS /ws`
- `WS /ws/terminal/{session_id}`
