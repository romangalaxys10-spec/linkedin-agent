# LinkedIn Agent — Full Automation Suite

End-to-end LinkedIn automation agent powered by Selenium + Firefox. Clones your existing Firefox profile so you're already logged in — no credentials, no 2FA prompts, no API keys needed.

## Features

| Module | Capabilities |
|--------|-------------|
| **Profile** | View any profile, view own profile, edit headline, edit about section, mutual connections |
| **Network** | Send/withdraw/remove connections, accept/reject invitations, list pending & sent |
| **Messaging** | Send messages, read conversations, reply, list all conversations, unread count |
| **Content** | Create posts (text + image), like, comment, share, delete, list my posts |
| **Search** | People, companies, jobs, posts — with filters and pagination |
| **Jobs** | Search, view details, save, Easy Apply, list saved & applied |
| **Feed** | Get posts, scroll, auto-engage (like + comment with templates) |
| **Notifications** | List, unread count, mark all read |
| **Campaigns** | 6 automation types for multi-step workflows |

## Campaign Types

| Type | Description |
|------|-------------|
| `auto_connect_message` | Search people → send connection requests → send welcome message |
| `auto_feed_engage` | Scroll feed → auto-like and auto-comment on posts |
| `auto_accept_connections` | Accept all pending connection invitations |
| `auto_profile_views` | Search people → view their profiles (increase visibility) |
| `search_and_connect` | Search people → send connection requests (no messaging) |
| `feed_scroll_and_like` | Scroll feed → like posts with configurable probability |

## Requirements

- **Python 3.10+**
- **Firefox** installed and logged into LinkedIn
- **geckodriver** — auto-downloaded by Selenium Manager (Selenium 4.6+)

## Installation

```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/linkedin-agent.git
cd linkedin-agent

# Install dependencies
pip install -r requirements.txt
```

## Quick Start

### Web Dashboard (Recommended)

```bash
python run_dashboard.py
```

Opens `http://localhost:8000` — dark glassmorphism UI with:
- Real-time WebSocket logs
- All modules accessible via sidebar navigation
- Campaign builder with dynamic config fields
- Live stats and action history

### CLI

```bash
# Check status
python cli.py status

# View a profile
python cli.py profile view "https://linkedin.com/in/someone"

# Send connection request
python cli.py network connect "https://linkedin.com/in/someone" --note "Hi, let's connect!"

# Accept all pending invitations
python cli.py network accept

# Send a message
python cli.py message send "https://linkedin.com/in/someone" "Hello!"

# Create a post
python cli.py content post "Excited to share my latest project!"

# Search people
python cli.py search people "python developer" --location "Berlin"

# Search and save jobs
python cli.py jobs search "senior engineer" --location "Remote"
python cli.py jobs save "https://linkedin.com/jobs/view/12345"

# List campaign types
python cli.py campaign types

# Create and run a campaign
python cli.py campaign create "Growth" auto_connect_message -c '{"search_query":"recruiter berlin","max_people":10,"connection_note":"Hi!","welcome_message":"Thanks for connecting!"}'
python cli.py campaign run "Growth"

# Launch dashboard from CLI
python cli.py dashboard
```

## Configuration

Edit `config.json` in the project root:

```json
{
  "firefox_profile": "auto",
  "headless": false,
  "page_load_timeout": 30,
  "implicit_wait": 10,
  "rate_limits": {
    "connection_send": 25,
    "connection_accept": 50,
    "message_send": 50,
    "message_reply": 50,
    "profile_view": 80,
    "post_create": 10,
    "post_like": 50,
    "post_comment": 30,
    "post_share": 20,
    "search_people": 30,
    "search_companies": 30,
    "search_jobs": 30,
    "job_view": 50,
    "job_save": 30,
    "job_apply": 10,
    "feed_scroll": 50
  },
  "delay_range": [3.0, 8.0],
  "screenshot_on_error": true,
  "log_level": "INFO"
}
```

### Key Settings

| Setting | Description |
|---------|-------------|
| `firefox_profile` | Path to Firefox profile dir, or `"auto"` to auto-detect |
| `headless` | Run Firefox without a visible window |
| `rate_limits` | Daily caps per action type (prevents LinkedIn restrictions) |
| `delay_range` | Random delay range (seconds) between actions for human-like behavior |
| `screenshot_on_error` | Save screenshot when an action fails |

## How It Works

1. **Profile Cloning** — On startup, the agent clones your Firefox profile to a temp directory. This preserves your LinkedIn session (cookies, localStorage) without touching your real profile.

2. **Anti-Detection** — Disables `dom.webdriver.enabled`, telemetry, and other automation fingerprints.

3. **Rate Limiting** — Every action is tracked against daily limits with gaussian-distributed random delays between actions.

4. **SQLite Logging** — All actions are logged to `linkedin_agent.db` for auditing and stats.

## Project Structure

```
linkedin-agent/
├── cli.py                      # Click-based CLI
├── run_dashboard.py            # Dashboard launcher
├── config.json                 # Configuration
├── requirements.txt            # Python dependencies
├── linkedin_agent/
│   ├── __init__.py
│   ├── agent.py                # Central orchestrator
│   ├── browser.py              # Firefox Selenium session manager
│   ├── config.py               # Configuration management
│   ├── database.py             # SQLite action logging
│   ├── rate_limiter.py         # Daily rate limiting
│   ├── utils.py                # Human-like interaction helpers
│   └── modules/
│       ├── __init__.py
│       ├── profile.py          # Profile viewing & editing
│       ├── network.py          # Connection management
│       ├── messaging.py        # Direct messaging
│       ├── content.py          # Posts & interactions
│       ├── search.py           # LinkedIn search
│       ├── jobs.py             # Job search & applications
│       ├── feed.py             # Feed browsing & engagement
│       ├── notifications.py    # Notification management
│       └── campaign.py         # Multi-step automation engine
└── dashboard/
    ├── __init__.py
    ├── app.py                  # FastAPI application (60 routes)
    ├── templates/
    │   └── index.html          # Dashboard SPA
    └── static/
        ├── css/style.css       # Dark glassmorphism theme
        └── js/app.js           # Frontend logic
```

## API Endpoints

The dashboard exposes 60 REST endpoints. Key ones:

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/start` | Start the agent (launches Firefox) |
| POST | `/api/stop` | Stop the agent |
| GET | `/api/status` | Agent status + daily stats |
| POST | `/api/profile/view` | View a profile |
| POST | `/api/profile/edit-headline` | Update headline |
| POST | `/api/network/connect` | Send connection request |
| POST | `/api/network/accept` | Accept invitations |
| POST | `/api/message/send` | Send a message |
| POST | `/api/message/reply` | Reply to conversation |
| POST | `/api/content/post` | Create a post |
| POST | `/api/content/like` | Like a post |
| POST | `/api/content/share` | Share a post |
| POST | `/api/search/people` | Search people |
| POST | `/api/jobs/search` | Search jobs |
| POST | `/api/jobs/apply` | Easy Apply |
| GET | `/api/feed` | Get feed posts |
| POST | `/api/feed/interact` | Auto-engage with feed |
| GET | `/api/notifications` | List notifications |
| POST | `/api/campaigns/create` | Create a campaign |
| POST | `/api/campaigns/run` | Run a campaign |
| GET | `/api/campaigns/types` | List campaign types |
| WS | `/ws` | Real-time log stream |

## Safety & Rate Limiting

The agent includes built-in protections:

- **Daily limits** per action type (configurable)
- **Random delays** between actions (3-8 seconds default, gaussian distribution)
- **Human-like typing** with per-character delays
- **Session cloning** — never modifies your real Firefox profile
- **Graceful error handling** with optional screenshots on failure

> **Warning:** Excessive automation may violate LinkedIn's Terms of Service. Use responsibly and keep rate limits conservative.

## Changelog

All notable changes to this project will be documented in this section.

### [0.2.0] - 2026-07-21

#### Added
- Reliable post composer route via `/preload/sharebox/`
- JavaScript `execCommand('insertText')` for robust text injection into Quill editors
- Fallback mechanism: direct route → feed-based approach
- Multi-selector support for comments and shares

#### Fixed
- `content.py`: Fixed bug in `_upload_post_image()` (file_path undefined, now uses `path` parameter)
- Quote handling for post text in logging

#### Changed
- `create_post()` now uses JavaScript injection by default
- `comment_on_post()` prioritizes JS injection over human typing

### [0.1.1] - 2026-07-21

#### Fixed
- Variable name bug in `_upload_post_image()` (file_path → path)

### [0.1.0] - 2026-07-20

#### Added
- Initial release with complete agent suite
- 6 automation modules: profile, network, messaging, content, search, feed
- Job search and Easy Apply functionality
- Campaign engine with 6 campaign types
- Web dashboard with WebSocket real-time logging
- CLI interface with 20+ commands
- Rate limiting and session cloning

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Firefox profile not found" | Log into LinkedIn in Firefox first, or set `firefox_profile` path manually in `config.json` |
| "geckodriver not found" | Update Selenium: `pip install --upgrade selenium` (4.6+ auto-downloads it) |
| Login redirect on start | Your Firefox session expired — log into LinkedIn in Firefox, then restart the agent |
| Actions failing | Check screenshots in `screenshots/` folder for what the page looked like |

## License

MIT — Use at your own risk. This tool is for educational and personal productivity purposes.