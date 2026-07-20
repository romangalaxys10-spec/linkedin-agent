"""Main LinkedIn Agent orchestrator — facade over all modules."""

import logging
import os
import sys
from typing import Dict, Any, Optional

from linkedin_agent.config import Config
from linkedin_agent.browser import BrowserManager
from linkedin_agent.database import Database
from linkedin_agent.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


class LinkedInAgent:
    """High-level facade that ties together the browser, rate limiter,
    database, and all LinkedIn automation modules."""

    def __init__(self, config_path: str = "config.json") -> None:
        self.config_path = config_path
        self.config = Config.load(config_path)

        # Configure logging
        logging.basicConfig(
            level=getattr(logging, self.config.log_level, logging.INFO),
            format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
            datefmt="%H:%M:%S",
        )

        self.db = Database(self.config.db_path)
        self.browser = BrowserManager(self.config)
        self.rate_limiter = RateLimiter(self.config, self.db)

        # Modules (lazy-initialised in start())
        self._profile = None
        self._network = None
        self._messaging = None
        self._content = None
        self._search = None
        self._jobs = None
        self._feed = None
        self._notifications = None
        self._campaigns = None
        self._started = False

    # ── Lifecycle ────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the browser and initialise all modules."""
        if self._started:
            logger.warning("Agent already started")
            return

        logger.info("Starting LinkedIn Agent...")
        self.browser.start()

        if not self.browser.check_login():
            logger.error(
                "LinkedIn session is NOT active. Please log in to LinkedIn "
                "in Firefox first, then restart the agent."
            )
            raise RuntimeError("Not logged in to LinkedIn")

        # Import and initialise modules
        from linkedin_agent.modules.profile import ProfileManager
        from linkedin_agent.modules.network import NetworkManager
        from linkedin_agent.modules.messaging import MessagingEngine
        from linkedin_agent.modules.content import ContentManager
        from linkedin_agent.modules.search import SearchEngine
        from linkedin_agent.modules.jobs import JobsManager
        from linkedin_agent.modules.feed import FeedManager
        from linkedin_agent.modules.notifications import NotificationManager
        from linkedin_agent.modules.campaign import CampaignEngine

        driver = self.browser.driver
        rl = self.rate_limiter
        db = self.db

        self._profile = ProfileManager(driver, rl, db)
        self._network = NetworkManager(driver, rl, db)
        self._messaging = MessagingEngine(driver, rl, db)
        self._content = ContentManager(driver, rl, db)
        self._search = SearchEngine(driver, rl, db)
        self._jobs = JobsManager(driver, rl, db)
        self._feed = FeedManager(driver, rl, db)
        self._notifications = NotificationManager(driver, rl, db)
        self._campaigns = CampaignEngine(driver, rl, db)

        self._started = True
        self.db.log_action("agent_start", "", "Agent started successfully")
        logger.info("LinkedIn Agent started — all modules ready")

    def stop(self) -> None:
        """Stop the browser and close the database."""
        logger.info("Stopping LinkedIn Agent...")
        self.db.log_action("agent_stop")
        self.browser.quit()
        self.db.close()
        self._started = False
        logger.info("LinkedIn Agent stopped")

    def is_running(self) -> bool:
        """Check if the agent is currently running."""
        return self._started and self.browser.is_alive()

    # ── Status ───────────────────────────────────────────────────────

    def get_status(self) -> Dict[str, Any]:
        """Return a comprehensive status dictionary."""
        return {
            "is_running": self.is_running(),
            "is_logged_in": self.browser.is_alive() and self._started,
            "rate_limits": self.rate_limiter.get_all_remaining(),
            "stats": self.db.get_stats(),
        }

    # ── Config ───────────────────────────────────────────────────────

    def get_config(self) -> dict:
        """Return current configuration as a dict."""
        return self.config.to_dict()

    def update_config(self, updates: dict) -> None:
        """Update config values and save to disk."""
        if "rate_limits" in updates:
            self.config.rate_limits.update(updates["rate_limits"])
        if "delay_range" in updates:
            self.config.delay_range = tuple(updates["delay_range"])
        if "headless" in updates:
            self.config.headless = updates["headless"]
        if "page_load_timeout" in updates:
            self.config.page_load_timeout = updates["page_load_timeout"]
        if "log_level" in updates:
            self.config.log_level = updates["log_level"]
        self.config.save(self.config_path)
        logger.info("Configuration updated and saved")

    # ── Module Properties ────────────────────────────────────────────

    def _require_started(self) -> None:
        if not self._started:
            raise RuntimeError("Agent not started. Call agent.start() first.")

    @property
    def profile(self):
        """Profile manager."""
        self._require_started()
        return self._profile

    @property
    def network(self):
        """Network / connection manager."""
        self._require_started()
        return self._network

    @property
    def messaging(self):
        """Messaging engine."""
        self._require_started()
        return self._messaging

    @property
    def content(self):
        """Content / post manager."""
        self._require_started()
        return self._content

    @property
    def search(self):
        """Search engine."""
        self._require_started()
        return self._search

    @property
    def jobs(self):
        """Jobs manager."""
        self._require_started()
        return self._jobs

    @property
    def feed(self):
        """Feed manager."""
        self._require_started()
        return self._feed

    @property
    def notifications(self):
        """Notification manager."""
        self._require_started()
        return self._notifications

    @property
    def campaigns(self):
        """Campaign engine."""
        self._require_started()
        return self._campaigns

    # ── Context Manager ──────────────────────────────────────────────

    def __enter__(self) -> "LinkedInAgent":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.stop()
