# Ruiru Titans — User Guide

Welcome to the **Ruiru Titans Leagues, Cups & Tournament Platform** — the all-in-one club management, live competition, tactical, practice performance, and AI-powered analytics portal for **Ruiru Titans Football Club**.

---

## 1. User Roles & Access Levels

| Role | How to Sign In | What You Can Do |
| :--- | :--- | :--- |
| **Public Visitor / Fan** | No login required | Browse the Club Home page, League Tables, Cup Brackets, Fixtures & Results, Player Leaderboards, Matchday Duty Roster, Highlights, Predictions, and submit community reactions/comments. |
| **Player** | Player Portal (4-digit code login) | View your personal Player Dashboard, update your profile & `@username`, submit weekly Team of the Week / Award ballots, make season predictions, and inspect your practice metrics. |
| **CMS Admin / Official** | CMS Admin Login (username & password) | Manage competitions (Leagues & Cups), record live match events (Goals, Assists, Cards, Penalties, Walkovers), run Practice Assessments, build Ultimate Team ratings, moderate community comments, manage Duty Roster & Transfers, generate PDFs/AI matchweek reports, and query the AI Assistant. |

---

## 2. Public & Matchday Features

### Club Home & Community
- **Club Home**: Overview of active competitions, upcoming fixtures, weekly MVP spotlights, and community highlights.
- **Community Reactions**: React to matchweeks with emoji chips and submit comments (moderated by admins before publishing).

### Standings, Cup Brackets & Fixtures
- **League Table**: Real-time standings (`P`, `W`, `D`, `L`, `GF`, `GA`, `GD`, `Pts`) with 5-match form indicators and CSV export.
- **Cup Progression**: Multi-group stages and automated knockout brackets (Quarter-Finals, Semi-Finals, Final).
- **Fixtures & Results**: Filter by matchweek or team, open **Head-to-Head (H2H)** comparisons, view official match reports, and print match sheets (`/fixtures/<id>/sheet/`).

### Stats, Ultimate Team & Practices
- **Leaderboards**: Top Scorers (Golden Boot), Top Assists, Clean Sheets, and Disciplinary cards (Yellow/Red).
- **Practices**: Track player practice attendance, drills, tackling, and panel assessments across training sessions.
- **Ultimate Team**: Dynamic player cards and composite ratings computed from match performance and practice evaluations.
- **Tactics & Team Balancer**: Interactive pitch formation builder (`4-3-3`, `4-4-2`, `3-5-2`, etc.) and balanced squad generator.

### Matchday Duty Roster
- Automated logistics rotation assigning **Bibs Washing** (first fixture) and **Goalpost Transport** (second fixture) to opposing players, with exemptions for injured players, officials, and photographers.

---

## 3. Using the AI Assistant

The built-in **AI Assistant** answers natural-language questions grounded directly in live club data via the Ruiru Titans MCP server.

### Example Prompts
- *"Show the current league standings and top 5 goal scorers."*
- *"Who is assigned to wash bibs and transport goalposts on the upcoming duty roster?"*
- *"Compare head-to-head stats between the top two teams this season."*
- *"Summarize practice performance and top-rated players from the latest training sessions."*
- *"Which players currently have active bans or pending transfer requests?"*

---

## 4. Admin & CMS Workflows

1. **Matchday Recording**: Open **Manage** → select a fixture → record goals, assists, own goals, cards, penalty shootouts, or walkovers (`3–0`).
2. **PDF & AI Reports**: Export official competition fixtures/results PDFs or generate automated **AI Matchweek Narrative Reports**.
3. **Squad & Transfers**: Edit player `@username` handles, assign positions, approve/reject transfer requests, and manage bans.
4. **Governance & Audit**: Manage CMS users and group roles (`UserPermissionsPanel`) and review all administrative actions in **Audit Logs**.
