"""FastAPI web dashboard for the LinkedIn Agent — complete edition."""

import sys
import os
import asyncio
import logging
from typing import Optional, List
from contextlib import asynccontextmanager

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, BackgroundTasks
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from linkedin_agent.agent import LinkedInAgent

logger = logging.getLogger(__name__)

# ── Global Agent ─────────────────────────────────────────────────────
agent: Optional[LinkedInAgent] = None
ws_connections: List[WebSocket] = []
log_buffer: List[str] = []


# ── Custom Log Handler for WebSocket Broadcasting ────────────────────
class WebSocketLogHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        log_buffer.append(msg)
        if len(log_buffer) > 500:
            log_buffer.pop(0)
        for ws in ws_connections[:]:
            try:
                asyncio.get_event_loop().create_task(ws.send_text(msg))
            except Exception:
                pass


ws_handler = WebSocketLogHandler()
ws_handler.setFormatter(logging.Formatter(
    "%(asctime)s [%(name)s] %(levelname)s: %(message)s", datefmt="%H:%M:%S"
))
logging.getLogger("linkedin_agent").addHandler(ws_handler)


# ── Pydantic Models ──────────────────────────────────────────────────
class ProfileViewRequest(BaseModel):
    url: str

class ProfileEditRequest(BaseModel):
    headline: Optional[str] = None
    about: Optional[str] = None

class ConnectionRequest(BaseModel):
    url: str
    note: str = ""

class AcceptRequest(BaseModel):
    limit: int = 0

class RemoveConnectionRequest(BaseModel):
    url: str

class WithdrawRequest(BaseModel):
    url: str

class RejectRequest(BaseModel):
    name: str

class MessageRequest(BaseModel):
    profile_url: str = ""
    contact: str = ""
    text: str = ""

class ReplyRequest(BaseModel):
    contact: str
    text: str

class PostRequest(BaseModel):
    text: str
    image_path: Optional[str] = None

class InteractRequest(BaseModel):
    url: str
    comment: str = ""

class ShareRequest(BaseModel):
    url: str
    comment: str = ""

class SearchRequest(BaseModel):
    query: str
    location: str = ""
    filters: Optional[dict] = None
    max_pages: int = 3

class JobRequest(BaseModel):
    url: str = ""
    query: str = ""
    location: str = ""

class FeedInteractRequest(BaseModel):
    max_likes: int = 5
    max_comments: int = 0

class CampaignCreateRequest(BaseModel):
    name: str
    campaign_type: str
    config: dict = {}

class CampaignRunRequest(BaseModel):
    name: str
    async_run: bool = True

class ConfigUpdate(BaseModel):
    updates: dict

class ScreenshotRequest(BaseModel):
    name: str = "screenshot"


# ── App Setup ────────────────────────────────────────────────────────
dashboard_dir = os.path.dirname(os.path.abspath(__file__))

app = FastAPI(title="LinkedIn Agent Dashboard", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=os.path.join(dashboard_dir, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(dashboard_dir, "templates"))


def _require_agent():
    if agent is None or not agent.is_running():
        return JSONResponse(
            {"error": "Agent not started. Start it first via /api/start"},
            status_code=400,
        )
    return None


def _run_safe(func, *args, **kwargs):
    check = _require_agent()
    if check:
        return check
    try:
        result = func(*args, **kwargs)
        return JSONResponse({"success": True, "data": result})
    except Exception as exc:
        logger.error("API error: %s", exc)
        return JSONResponse({"success": False, "error": str(exc)}, status_code=500)


# ═══════════════════════════════════════════════════════════════════════
# ROUTES
# ═══════════════════════════════════════════════════════════════════════

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")


# ── Agent Lifecycle ──────────────────────────────────────────────────

@app.post("/api/start")
async def start_agent():
    global agent
    try:
        if agent and agent.is_running():
            return JSONResponse({"success": True, "message": "Agent already running"})
        config_path = os.path.join(os.path.dirname(dashboard_dir), "config.json")
        agent = LinkedInAgent(config_path)
        agent.start()
        return JSONResponse({"success": True, "message": "Agent started"})
    except Exception as exc:
        logger.error("Failed to start agent: %s", exc)
        return JSONResponse({"success": False, "error": str(exc)}, status_code=500)


@app.post("/api/stop")
async def stop_agent():
    global agent
    if agent:
        agent.stop()
        agent = None
    return JSONResponse({"success": True, "message": "Agent stopped"})


@app.get("/api/status")
async def get_status():
    if agent and agent.is_running():
        return JSONResponse({"success": True, "data": agent.get_status()})
    return JSONResponse({"success": True, "data": {
        "is_running": False, "is_logged_in": False,
        "rate_limits": {}, "stats": {},
    }})


@app.get("/api/stats")
async def get_stats():
    if agent:
        return JSONResponse({"success": True, "data": agent.db.get_stats()})
    return JSONResponse({"success": True, "data": {}})


@app.get("/api/actions")
async def get_actions():
    if agent:
        return JSONResponse({"success": True, "data": agent.db.get_action_history(50)})
    return JSONResponse({"success": True, "data": []})


@app.post("/api/screenshot")
async def take_screenshot(req: ScreenshotRequest):
    return _run_safe(agent.browser.take_screenshot, req.name)


# ── Profile ──────────────────────────────────────────────────────────

@app.post("/api/profile/view")
async def view_profile(req: ProfileViewRequest):
    return _run_safe(agent.profile.view_profile, req.url)


@app.post("/api/profile/me")
async def my_profile():
    return _run_safe(agent.profile.get_my_profile)


@app.post("/api/profile/edit-headline")
async def edit_headline(req: ProfileEditRequest):
    if not req.headline:
        return JSONResponse({"error": "headline is required"}, status_code=400)
    return _run_safe(agent.profile.update_headline, req.headline)


@app.post("/api/profile/edit-about")
async def edit_about(req: ProfileEditRequest):
    if not req.about:
        return JSONResponse({"error": "about is required"}, status_code=400)
    return _run_safe(agent.profile.update_about, req.about)


@app.post("/api/profile/mutual-connections")
async def mutual_connections(req: ProfileViewRequest):
    return _run_safe(agent.profile.get_profile_connections, req.url)


# ── Network ──────────────────────────────────────────────────────────

@app.post("/api/network/connect")
async def send_connection(req: ConnectionRequest):
    return _run_safe(agent.network.send_connection, req.url, req.note)


@app.post("/api/network/accept")
async def accept_connections(req: AcceptRequest):
    return _run_safe(agent.network.accept_connections, req.limit)


@app.post("/api/network/reject")
async def reject_connection(req: RejectRequest):
    return _run_safe(agent.network.reject_connection, req.name)


@app.post("/api/network/withdraw")
async def withdraw_connection(req: WithdrawRequest):
    return _run_safe(agent.network.withdraw_connection, req.url)


@app.post("/api/network/remove")
async def remove_connection(req: RemoveConnectionRequest):
    return _run_safe(agent.network.remove_connection, req.url)


@app.get("/api/network/pending")
async def pending_invitations():
    return _run_safe(agent.network.get_pending_invitations)


@app.get("/api/network/sent")
async def sent_invitations():
    return _run_safe(agent.network.get_sent_invitations)


# ── Messaging ────────────────────────────────────────────────────────

@app.get("/api/messages")
async def list_messages():
    return _run_safe(agent.messaging.get_conversations)


@app.post("/api/message/send")
async def send_message(req: MessageRequest):
    return _run_safe(agent.messaging.send_message, req.profile_url, req.text)


@app.post("/api/message/read")
async def read_message(req: MessageRequest):
    return _run_safe(agent.messaging.read_conversation, req.contact)


@app.post("/api/message/reply")
async def reply_message(req: ReplyRequest):
    return _run_safe(agent.messaging.reply_to_conversation, req.contact, req.text)


@app.get("/api/message/unread")
async def unread_count():
    return _run_safe(agent.messaging.get_unread_count)


# ── Content ──────────────────────────────────────────────────────────

@app.post("/api/content/post")
async def create_post(req: PostRequest):
    return _run_safe(agent.content.create_post, req.text, req.image_path)


@app.post("/api/content/like")
async def like_post(req: InteractRequest):
    return _run_safe(agent.content.like_post, req.url)


@app.post("/api/content/comment")
async def comment_post(req: InteractRequest):
    return _run_safe(agent.content.comment_on_post, req.url, req.comment)


@app.post("/api/content/share")
async def share_post(req: ShareRequest):
    return _run_safe(agent.content.share_post, req.url, req.comment)


@app.post("/api/content/delete")
async def delete_post(req: InteractRequest):
    return _run_safe(agent.content.delete_post, req.url)


@app.get("/api/content/posts")
async def my_posts():
    return _run_safe(agent.content.get_my_posts)


# ── Search ───────────────────────────────────────────────────────────

@app.post("/api/search/people")
async def search_people(req: SearchRequest):
    return _run_safe(
        agent.search.search_people, req.query, req.filters, req.max_pages
    )


@app.post("/api/search/companies")
async def search_companies(req: SearchRequest):
    return _run_safe(agent.search.search_companies, req.query)


@app.post("/api/search/jobs")
async def search_jobs(req: SearchRequest):
    return _run_safe(agent.search.search_jobs, req.query)


@app.post("/api/search/posts")
async def search_posts(req: SearchRequest):
    return _run_safe(agent.search.search_posts, req.query)


# ── Jobs ─────────────────────────────────────────────────────────────

@app.post("/api/jobs/search")
async def job_search(req: JobRequest):
    return _run_safe(agent.jobs.search_jobs, req.query, req.location)


@app.post("/api/jobs/details")
async def job_details(req: JobRequest):
    return _run_safe(agent.jobs.get_job_details, req.url)


@app.post("/api/jobs/save")
async def save_job(req: JobRequest):
    return _run_safe(agent.jobs.save_job, req.url)


@app.post("/api/jobs/apply")
async def apply_job(req: JobRequest):
    return _run_safe(agent.jobs.apply_easy_apply, req.url)


@app.get("/api/jobs/saved")
async def saved_jobs():
    return _run_safe(agent.jobs.get_saved_jobs)


@app.get("/api/jobs/applied")
async def applied_jobs():
    return _run_safe(agent.jobs.get_applied_jobs)


# ── Feed ─────────────────────────────────────────────────────────────

@app.get("/api/feed")
async def get_feed():
    return _run_safe(agent.feed.get_feed_posts)


@app.post("/api/feed/scroll")
async def scroll_feed():
    return _run_safe(agent.feed.scroll_feed)


@app.post("/api/feed/interact")
async def interact_feed(req: FeedInteractRequest):
    return _run_safe(
        agent.feed.interact_with_feed, req.max_likes, req.max_comments
    )


# ── Notifications ────────────────────────────────────────────────────

@app.get("/api/notifications")
async def get_notifications():
    return _run_safe(agent.notifications.get_notifications)


@app.get("/api/notifications/unread")
async def unread_notifications():
    return _run_safe(agent.notifications.get_unread_count)


@app.post("/api/notifications/mark-read")
async def mark_notifications_read():
    return _run_safe(agent.notifications.mark_all_read)


# ── Campaigns ────────────────────────────────────────────────────────

@app.get("/api/campaigns/types")
async def campaign_types():
    from linkedin_agent.modules.campaign import CampaignEngine
    return JSONResponse({
        "success": True,
        "data": CampaignEngine.get_campaign_types(),
    })


@app.post("/api/campaigns/create")
async def create_campaign(req: CampaignCreateRequest):
    return _run_safe(
        lambda: agent.campaigns.create_campaign(
            req.name, req.campaign_type, req.config
        ).to_dict()
    )


@app.get("/api/campaigns")
async def list_campaigns():
    return _run_safe(agent.campaigns.list_campaigns)


@app.post("/api/campaigns/run")
async def run_campaign(req: CampaignRunRequest):
    check = _require_agent()
    if check:
        return check
    try:
        if req.async_run:
            started = agent.campaigns.run_campaign_async(req.name)
            if started:
                return JSONResponse({
                    "success": True,
                    "message": f"Campaign '{req.name}' started in background",
                })
            else:
                return JSONResponse({
                    "success": False,
                    "error": "Campaign not found or already running",
                }, status_code=400)
        else:
            result = agent.campaigns.run_campaign(req.name)
            return JSONResponse({"success": True, "data": result})
    except Exception as exc:
        logger.error("Campaign error: %s", exc)
        return JSONResponse({"success": False, "error": str(exc)}, status_code=500)


@app.post("/api/campaigns/stop")
async def stop_campaign():
    return _run_safe(agent.campaigns.stop_running)


@app.post("/api/campaigns/delete")
async def delete_campaign(req: CampaignRunRequest):
    return _run_safe(agent.campaigns.delete_campaign, req.name)


# ── Config ───────────────────────────────────────────────────────────

@app.get("/api/config")
async def get_config():
    if agent:
        return JSONResponse({"success": True, "data": agent.get_config()})
    return JSONResponse({"success": True, "data": {}})


@app.post("/api/config")
async def update_config(req: ConfigUpdate):
    if agent:
        agent.update_config(req.updates)
        return JSONResponse({"success": True, "message": "Config updated"})
    return JSONResponse(
        {"success": False, "error": "Agent not started"}, status_code=400
    )


# ── WebSocket for Real-time Logs ─────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    ws_connections.append(websocket)
    try:
        for msg in log_buffer[-50:]:
            await websocket.send_text(msg)
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        if websocket in ws_connections:
            ws_connections.remove(websocket)
