"""Configuration management for the LinkedIn automation agent."""

import json
import os
import glob
import logging
from dataclasses import dataclass, field, asdict
from typing import Tuple, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_RATE_LIMITS: Dict[str, int] = {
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
    "feed_scroll": 50,
}


def _detect_firefox_profile() -> str:
    """Auto-detect the default-release Firefox profile path."""
    profiles_dir = os.path.join(os.environ.get("APPDATA", ""), "Mozilla", "Firefox", "Profiles")
    if not os.path.isdir(profiles_dir):
        logger.warning("Firefox profiles directory not found at %s", profiles_dir)
        return ""
    # Prefer default-release, then default-default
    for suffix in ("default-release", "default-default", "default"):
        matches = glob.glob(os.path.join(profiles_dir, f"*.{suffix}"))
        if matches:
            logger.info("Auto-detected Firefox profile: %s", matches[0])
            return matches[0]
    # Fallback: first directory found
    entries = [os.path.join(profiles_dir, d) for d in os.listdir(profiles_dir)
               if os.path.isdir(os.path.join(profiles_dir, d))]
    if entries:
        logger.info("Using first Firefox profile found: %s", entries[0])
        return entries[0]
    return ""


@dataclass
class Config:
    """Agent configuration with sensible defaults."""

    firefox_profile_path: str = ""
    firefox_binary: str = r"C:\Program Files\Mozilla Firefox\firefox.exe"
    headless: bool = False
    page_load_timeout: int = 30
    implicit_wait: int = 10
    delay_range: Tuple[float, float] = (3.0, 8.0)
    rate_limits: Dict[str, int] = field(default_factory=lambda: dict(DEFAULT_RATE_LIMITS))
    db_path: str = "linkedin_agent.db"
    screenshot_dir: str = "screenshots"
    screenshot_on_error: bool = True
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if not self.firefox_profile_path or self.firefox_profile_path == "auto":
            self.firefox_profile_path = _detect_firefox_profile()
        # Ensure screenshot dir exists
        os.makedirs(self.screenshot_dir, exist_ok=True)

    @classmethod
    def load(cls, path: str = "config.json") -> "Config":
        """Load configuration from a JSON file, merging with defaults."""
        config = cls()
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if "firefox_profile" in data:
                    config.firefox_profile_path = data["firefox_profile"]
                if "headless" in data:
                    config.headless = data["headless"]
                if "page_load_timeout" in data:
                    config.page_load_timeout = data["page_load_timeout"]
                if "implicit_wait" in data:
                    config.implicit_wait = data["implicit_wait"]
                if "delay_range" in data:
                    config.delay_range = tuple(data["delay_range"])
                if "rate_limits" in data:
                    config.rate_limits.update(data["rate_limits"])
                if "screenshot_on_error" in data:
                    config.screenshot_on_error = data["screenshot_on_error"]
                if "log_level" in data:
                    config.log_level = data["log_level"]
                if "db_path" in data:
                    config.db_path = data["db_path"]
                logger.info("Configuration loaded from %s", path)
            except (json.JSONDecodeError, KeyError) as exc:
                logger.warning("Error reading config file %s: %s — using defaults", path, exc)
        else:
            logger.info("No config file at %s — using defaults", path)
        config.__post_init__()
        return config

    def save(self, path: str = "config.json") -> None:
        """Save current configuration to a JSON file."""
        data = {
            "firefox_profile": self.firefox_profile_path,
            "headless": self.headless,
            "page_load_timeout": self.page_load_timeout,
            "implicit_wait": self.implicit_wait,
            "delay_range": list(self.delay_range),
            "rate_limits": self.rate_limits,
            "screenshot_on_error": self.screenshot_on_error,
            "log_level": self.log_level,
            "db_path": self.db_path,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        logger.info("Configuration saved to %s", path)

    def to_dict(self) -> dict:
        """Return configuration as a plain dict."""
        return asdict(self)
