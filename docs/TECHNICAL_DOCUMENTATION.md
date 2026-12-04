# Ruiru Titans — Technical Documentation

Comprehensive engineering reference for the **Ruiru Titans Leagues, Cups & Tournament Platform** — covering system architecture, Django ORM data models, REST APIs, AI Assistant & MCP server, React 18 SPA frontend, and local dev/deployment workflows.

---

## 1. System Overview & Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12/3.13, Django 6.0, Django REST Framework, SQLite (default) / PostgreSQL-ready |
| **Frontend** | React 18.3, Vite 5.4, Lucide React icons, Apple HIG-inspired CSS design system (built to `static/js/titans.js` & `static/css/titans.css`) |
| **AI & MCP** | `ai_assistant/` orchestrator (Google Gemini multi-model fallback), `mcp_server/` (Streamable HTTP `/api/mcp/` + stdio CLI bridge for Claude Desktop/Code) |
| **Exports & Reports** | Server-side PDF generation (team sheets, fixtures/results, AI matchweek reports), CSV/JSON exports |
| **Deployment** | Docker (`Dockerfile.backend`, `docker-compose.yml`), Kubernetes / K3s (`k8s/`), GitHub Actions (`.github/`) |

---

## 2. Repository Layout

```text
ruirutitans/
├── config/                 # Django settings.py, urls.py, wsgi.py, asgi.py
├── tournaments/            # Core sports domain: models, views, practices, ultimate_team, PDF/CSV exports
├── ai_assistant/           # In-app AI chat orchestrator, Gemini provider, prompts, throttling, sanitization
├── mcp_server/             # MCP gateway, API keys, audit logs, Pydantic schemas, 20+ tournament tools
├── frontend/               # React 18 + Vite SPA (builds into static/js/titans.js & static/css/titans.css)
│   └── src/
│       ├── api/client.js   # Centralized fetch client
│       └── components/     # Views (ClubHome, Table, Fixtures, Stats, Practices, UltimateTeam, Tactics, AI Chat)
├── templates/              # Django HTML templates (SPA host, printable match sheets)
├── static/                 # Built frontend assets & media
├── scripts/                # Backup, sync, and maintenance scripts
├── k8s/                    # Kubernetes (K3s) deployment, PVC, and Traefik ingress manifests
└── docs/                   # User guide, technical docs, architecture, API, frontend, deployment
```

---

## 3. Core Data Models

### `tournaments` App (`tournaments/models.py`)
- **Competition Structure:** `GlobalSettings`, `Category` (League or Cup), `Team`, `Player`, `Referee`.
- **Matchday & Events:** `Fixture`, `MatchEvent` (goals, assists, own goals, yellow/red cards, penalties, walkovers).
- **Engagement & Awards:** `VotingRound`, `PositionVote`, `WeeklyMVP`, `SeasonPrediction`, `HighlightVideo`, `VisitorComment`.
- **Squad Operations:** `TransferRequest`, `PlayerBan`, `PracticeMeasurement` (attendance, drills, tackling, panel assessments), Ultimate Team rating engine (`tournaments/ultimate_team.py`).
- **Auth & Governance:** `CMSUserProfile`, `GroupRole`, `AuditLog`.

### `ai_assistant` & `mcp_server` Apps
- **`ai_assistant`:** `AIConversation`, `AIMessage`, `AIToolExecution` (persists chat history, token counts, grounding status, and tool traces).
- **`mcp_server`:** `McpApiKey`, `McpExternalAuditLog` (scoped external access and auditable tool execution).

---

## 4. REST API Surface

| Prefix / Group | Key Endpoints |
| :--- | :--- |
| **State & Home** | `GET /api/health/`, `GET /api/state/`, `GET/POST /api/homepage/`, `POST /api/homepage/upload-image/` |
| **Authentication** | `GET /api/auth/session/`, `POST /api/auth/cms-login/`, `POST /api/auth/player-login/`, `/api/auth/cms-users/`, `/api/auth/group-roles/` |
| **Competitions & Exports** | `/api/categories/<key>/h2h/`, `/api/categories/<key>/predictions/`, `/api/categories/<key>/export/{standings-csv,fixtures-csv,fixtures-json,players-csv,fixtures-results-pdf}/`, `/api/categories/<key>/reports/ai-matchweek-pdf/` |
| **Voting, MVP & Roster** | `/api/categories/<key>/weekly-mvp/`, `/api/categories/<key>/voting/{,submit,tott}/`, `/api/duty-roster/`, `/api/highlights/`, `/api/team-balancer/` |
| **Practices & Ultimate Team** | Practice assessment & Ultimate Team endpoints in `tournaments/urls.py` (`tournaments/practices.py`, `tournaments/ultimate_team.py`) |
| **AI Assistant & MCP** | `/api/ai/conversations/`, `/api/ai/conversations/<uuid>/messages/`, `/api/mcp/` |

For full request/response schemas, see [`docs/API.md`](./API.md).

---

## 5. AI Assistant & MCP Server

- **MCP Tools (`mcp_server/tools/tournaments_tools.py`):** Exposes 20+ read-only, schema-validated tools covering `list_categories`, `get_standings`, `get_fixtures`, `get_top_scorers`, `get_player_details`, `get_team_roster`, `get_active_transfers`, `get_active_bans`, `get_weekly_mvp`, `get_duty_roster`, `get_h2h_comparison`, `get_voting_and_totw`, `get_cup_brackets`, `list_highlights`, `list_referees`, `get_platform_audit_logs`, `get_clean_sheets_and_cards`, `get_season_predictions`, `get_team_projections`, and `get_practice_performance`.
- **External MCP Clients:** Supports Claude Desktop and Claude Code via `mcp_server/cli.py` and `docs/claude_desktop_config.json`.
- **In-App AI Chat (`frontend/src/components/ai/`):** Full multi-conversation chat view (`AIChatView.jsx`) with tool execution traces (`AIToolExecutionList.jsx`) and grounded responses.

---

## 6. Local Development & Testing

### Backend
```bash
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev       # http://127.0.0.1:5173 (proxies /api to :8000)
npm run build     # emits static/js/titans.js & static/css/titans.css
```

### Tests
```bash
python manage.py test
# or with pytest:
pytest
```

---

## 7. Related Documentation

- [**User Guide (`docs/USER_GUIDE.md`)**](./USER_GUIDE.md)
- [**System Architecture (`docs/ARCHITECTURE.md`)**](./ARCHITECTURE.md)
- [**REST API Reference (`docs/API.md`)**](./API.md)
- [**Frontend Design System (`docs/FRONTEND.md`)**](./FRONTEND.md)
- [**Deployment & Operations (`docs/DEPLOYMENT.md`)**](./DEPLOYMENT.md)
