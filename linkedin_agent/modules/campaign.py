"""Campaign engine — scheduled multi-step automation workflows."""

import logging
import time
import random
import threading
from typing import Dict, Any, List, Optional
from datetime import datetime

from selenium.webdriver.remote.webdriver import WebDriver

from linkedin_agent.rate_limiter import RateLimiter
from linkedin_agent.database import Database

logger = logging.getLogger(__name__)


class Campaign:
    """A single automation campaign with ordered steps."""

    def __init__(self, name: str, campaign_type: str,
                 config: Dict[str, Any]) -> None:
        self.name = name
        self.campaign_type = campaign_type
        self.config = config
        self.status = "idle"
        self.created_at = datetime.now().isoformat()
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.results: Dict[str, Any] = {
            "steps_completed": 0,
            "errors": 0,
            "details": [],
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "type": self.campaign_type,
            "status": self.status,
            "config": self.config,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "results": self.results,
        }


class CampaignEngine:
    """Orchestrates multi-step automation campaigns."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db
        self._campaigns: Dict[str, Campaign] = {}
        self._running_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    # ── Campaign CRUD ────────────────────────────────────────────────

    def create_campaign(self, name: str, campaign_type: str,
                        config: Dict[str, Any]) -> Campaign:
        """Create a new campaign."""
        campaign = Campaign(name, campaign_type, config)
        self._campaigns[name] = campaign
        self.db.log_action("campaign_create", name, f"Type: {campaign_type}")
        logger.info("Campaign created: %s (%s)", name, campaign_type)
        return campaign

    def get_campaign(self, name: str) -> Optional[Campaign]:
        return self._campaigns.get(name)

    def list_campaigns(self) -> List[Dict[str, Any]]:
        return [c.to_dict() for c in self._campaigns.values()]

    def delete_campaign(self, name: str) -> bool:
        if name in self._campaigns:
            c = self._campaigns[name]
            if c.status == "running":
                self._stop_event.set()
            del self._campaigns[name]
            self.db.log_action("campaign_delete", name)
            return True
        return False

    # ── Execution ────────────────────────────────────────────────────

    def run_campaign(self, name: str) -> Dict[str, Any]:
        """Run a campaign synchronously."""
        campaign = self._campaigns.get(name)
        if not campaign:
            return {"error": f"Campaign '{name}' not found"}
        if campaign.status == "running":
            return {"error": "Campaign is already running"}

        campaign.status = "running"
        campaign.started_at = datetime.now().isoformat()
        campaign.results = {"steps_completed": 0, "errors": 0, "details": []}
        self._stop_event.clear()

        self.db.log_action("campaign_start", name, campaign.campaign_type)

        try:
            handler = self._get_handler(campaign.campaign_type)
            if handler:
                handler(campaign)
            else:
                campaign.results["details"].append(
                    f"Unknown campaign type: {campaign.campaign_type}"
                )
                campaign.results["errors"] += 1
        except Exception as exc:
            logger.error("Campaign error: %s", exc)
            campaign.results["details"].append(f"Error: {exc}")
            campaign.results["errors"] += 1
        finally:
            campaign.status = "completed"
            campaign.finished_at = datetime.now().isoformat()
            self.db.log_action("campaign_finish", name,
                               f"Steps: {campaign.results['steps_completed']}, "
                               f"Errors: {campaign.results['errors']}")

        return campaign.to_dict()

    def run_campaign_async(self, name: str) -> bool:
        """Run a campaign in a background thread."""
        campaign = self._campaigns.get(name)
        if not campaign:
            return False
        if campaign.status == "running":
            return False

        self._stop_event.clear()

        def _run():
            self.run_campaign(name)

        self._running_thread = threading.Thread(target=_run, daemon=True)
        self._running_thread.start()
        return True

    def stop_running(self) -> bool:
        """Signal the running campaign to stop."""
        self._stop_event.set()
        return True

    # ── Handlers ─────────────────────────────────────────────────────

    def _get_handler(self, campaign_type: str):
        handlers = {
            "auto_connect_message": self._run_auto_connect_message,
            "auto_feed_engage": self._run_auto_feed_engage,
            "auto_accept_connections": self._run_auto_accept,
            "auto_profile_views": self._run_auto_profile_views,
            "search_and_connect": self._run_search_and_connect,
            "feed_scroll_and_like": self._run_feed_scroll_and_like,
        }
        return handlers.get(campaign_type)

    def _run_auto_connect_message(self, campaign: Campaign) -> None:
        """Connect with search results and send a welcome message."""
        from linkedin_agent.modules.search import SearchEngine
        from linkedin_agent.modules.network import NetworkManager
        from linkedin_agent.modules.messaging import MessagingEngine

        search_q = campaign.config.get("search_query", "")
        note = campaign.config.get("connection_note", "")
        message = campaign.config.get("welcome_message", "")
        max_people = campaign.config.get("max_people", 10)

        if not search_q:
            campaign.results["details"].append("No search_query configured")
            return

        search_eng = SearchEngine(self.driver, self.rl, self.db)
        network_mgr = NetworkManager(self.driver, self.rl, self.db)
        messaging_eng = MessagingEngine(self.driver, self.rl, self.db)

        people = search_eng.search_people(search_q, max_pages=2)
        campaign.results["details"].append(f"Found {len(people)} people for '{search_q}'")

        connected = 0
        for person in people[:max_people]:
            if self._stop_event.is_set():
                campaign.results["details"].append("Campaign stopped by user")
                break

            url = person.get("profile_url", "")
            name = person.get("name", "Unknown")
            if not url:
                continue

            try:
                ok = network_mgr.send_connection(url, note)
                if ok and message:
                    time.sleep(random.uniform(2, 4))
                    messaging_eng.send_message(url, message)
                connected += 1
                campaign.results["steps_completed"] += 1
                campaign.results["details"].append(f"Connected + messaged: {name}")
            except Exception as exc:
                campaign.results["errors"] += 1
                campaign.results["details"].append(f"Error for {name}: {exc}")

        campaign.results["details"].append(f"Total connected: {connected}")

    def _run_auto_feed_engage(self, campaign: Campaign) -> None:
        """Scroll feed and like/comment on posts."""
        from linkedin_agent.modules.feed import FeedManager

        max_likes = campaign.config.get("max_likes", 10)
        max_comments = campaign.config.get("max_comments", 3)
        templates = campaign.config.get("comment_templates", None)

        feed_mgr = FeedManager(self.driver, self.rl, self.db)
        result = feed_mgr.interact_with_feed(
            max_likes=max_likes,
            max_comments=max_comments,
            comment_templates=templates,
        )

        campaign.results["steps_completed"] = result.get("likes", 0) + result.get("comments", 0)
        campaign.results["details"].append(
            f"Liked: {result.get('likes', 0)}, Commented: {result.get('comments', 0)}"
        )

    def _run_auto_accept(self, campaign: Campaign) -> None:
        """Accept all pending connection invitations."""
        from linkedin_agent.modules.network import NetworkManager

        limit = campaign.config.get("limit", 0)
        network_mgr = NetworkManager(self.driver, self.rl, self.db)
        accepted = network_mgr.accept_connections(limit)

        campaign.results["steps_completed"] = len(accepted)
        campaign.results["details"].append(f"Accepted {len(accepted)} connections")
        for name in accepted:
            campaign.results["details"].append(f"  - {name}")

    def _run_auto_profile_views(self, campaign: Campaign) -> None:
        """View profiles from search results to increase visibility."""
        from linkedin_agent.modules.search import SearchEngine
        from linkedin_agent.modules.profile import ProfileManager

        search_q = campaign.config.get("search_query", "")
        max_views = campaign.config.get("max_views", 20)

        search_eng = SearchEngine(self.driver, self.rl, self.db)
        profile_mgr = ProfileManager(self.driver, self.rl, self.db)

        people = search_eng.search_people(search_q, max_pages=3)
        viewed = 0

        for person in people[:max_views]:
            if self._stop_event.is_set():
                campaign.results["details"].append("Campaign stopped by user")
                break

            url = person.get("profile_url", "")
            if not url:
                continue

            try:
                profile_mgr.view_profile(url)
                viewed += 1
                campaign.results["steps_completed"] += 1
            except Exception as exc:
                campaign.results["errors"] += 1
                campaign.results["details"].append(f"Error viewing: {exc}")

        campaign.results["details"].append(f"Viewed {viewed} profiles")

    def _run_search_and_connect(self, campaign: Campaign) -> None:
        """Search for people and send connection requests."""
        from linkedin_agent.modules.search import SearchEngine
        from linkedin_agent.modules.network import NetworkManager

        search_q = campaign.config.get("search_query", "")
        note = campaign.config.get("connection_note", "")
        max_people = campaign.config.get("max_people", 15)
        filters = campaign.config.get("filters", None)

        search_eng = SearchEngine(self.driver, self.rl, self.db)
        network_mgr = NetworkManager(self.driver, self.rl, self.db)

        people = search_eng.search_people(search_q, filters=filters, max_pages=3)
        campaign.results["details"].append(f"Found {len(people)} people")

        connected = 0
        for person in people[:max_people]:
            if self._stop_event.is_set():
                campaign.results["details"].append("Campaign stopped by user")
                break

            url = person.get("profile_url", "")
            name = person.get("name", "Unknown")
            if not url:
                continue

            try:
                if network_mgr.send_connection(url, note):
                    connected += 1
                    campaign.results["steps_completed"] += 1
                    campaign.results["details"].append(f"Connected: {name}")
            except Exception as exc:
                campaign.results["errors"] += 1
                campaign.results["details"].append(f"Error for {name}: {exc}")

        campaign.results["details"].append(f"Total connected: {connected}")

    def _run_feed_scroll_and_like(self, campaign: Campaign) -> None:
        """Scroll the feed and like posts found."""
        from linkedin_agent.modules.feed import FeedManager
        from linkedin_agent.modules.content import ContentManager

        scroll_count = campaign.config.get("scroll_count", 5)
        like_probability = campaign.config.get("like_probability", 0.6)

        feed_mgr = FeedManager(self.driver, self.rl, self.db)
        content_mgr = ContentManager(self.driver, self.rl, self.db)

        feed_mgr.scroll_feed(scroll_count)
        posts = feed_mgr.get_feed_posts(count=scroll_count * 3)

        liked = 0
        for post in posts:
            if self._stop_event.is_set():
                break
            url = post.get("post_url", "")
            if url and random.random() < like_probability:
                if self.rl.can_perform("post_like"):
                    try:
                        if content_mgr.like_post(url):
                            liked += 1
                            campaign.results["steps_completed"] += 1
                    except Exception:
                        campaign.results["errors"] += 1

        campaign.results["details"].append(f"Scrolled {scroll_count}x, Liked {liked} posts")

    # ── Available Types ──────────────────────────────────────────────

    @staticmethod
    def get_campaign_types() -> List[Dict[str, str]]:
        """Return all available campaign types with descriptions."""
        return [
            {
                "id": "auto_connect_message",
                "name": "Auto Connect + Message",
                "description": "Search for people, send connection requests, and send a welcome message.",
                "config_fields": [
                    {"key": "search_query", "label": "Search Query", "type": "text", "required": True},
                    {"key": "connection_note", "label": "Connection Note", "type": "textarea"},
                    {"key": "welcome_message", "label": "Welcome Message", "type": "textarea"},
                    {"key": "max_people", "label": "Max People", "type": "number", "default": 10},
                ],
            },
            {
                "id": "auto_feed_engage",
                "name": "Auto Feed Engagement",
                "description": "Scroll feed and automatically like/comment on posts.",
                "config_fields": [
                    {"key": "max_likes", "label": "Max Likes", "type": "number", "default": 10},
                    {"key": "max_comments", "label": "Max Comments", "type": "number", "default": 3},
                ],
            },
            {
                "id": "auto_accept_connections",
                "name": "Auto Accept Connections",
                "description": "Accept all pending connection invitations.",
                "config_fields": [
                    {"key": "limit", "label": "Max Accept (0=all)", "type": "number", "default": 0},
                ],
            },
            {
                "id": "auto_profile_views",
                "name": "Auto Profile Views",
                "description": "Search for people and view their profiles to increase visibility.",
                "config_fields": [
                    {"key": "search_query", "label": "Search Query", "type": "text", "required": True},
                    {"key": "max_views", "label": "Max Views", "type": "number", "default": 20},
                ],
            },
            {
                "id": "search_and_connect",
                "name": "Search & Connect",
                "description": "Search for people and send connection requests (without messaging).",
                "config_fields": [
                    {"key": "search_query", "label": "Search Query", "type": "text", "required": True},
                    {"key": "connection_note", "label": "Connection Note", "type": "textarea"},
                    {"key": "max_people", "label": "Max People", "type": "number", "default": 15},
                ],
            },
            {
                "id": "feed_scroll_and_like",
                "name": "Feed Scroll & Like",
                "description": "Scroll feed and like posts with a configurable probability.",
                "config_fields": [
                    {"key": "scroll_count", "label": "Scroll Count", "type": "number", "default": 5},
                    {"key": "like_probability", "label": "Like Probability (0-1)", "type": "number", "default": 0.6},
                ],
            },
        ]
