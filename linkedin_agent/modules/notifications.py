"""Notification management for LinkedIn."""

import logging
from typing import Dict, Any, List

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By

from linkedin_agent.rate_limiter import RateLimiter
from linkedin_agent.database import Database
from linkedin_agent.utils import (
    find_element_safe, find_elements_safe,
    extract_text, extract_attribute, safe_click,
    scroll_into_view, random_sleep, try_selectors,
)

logger = logging.getLogger(__name__)


class NotificationManager:
    """Read and manage LinkedIn notifications."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db

    # ── Get Notifications ────────────────────────────────────────────

    def get_notifications(self, count: int = 20) -> List[Dict[str, Any]]:
        """List recent notifications."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/notifications/")
        random_sleep(2, 4)

        notifications: List[Dict[str, Any]] = []
        try:
            items = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".nt-card, .notification-card, "
                ".nt-card__text-container"
            )
            if not items:
                items = find_elements_safe(
                    self.driver, By.CSS_SELECTOR,
                    ".nt-card-list__card-container"
                )

            for item in items[:count]:
                text_el = find_element_safe(item, By.CSS_SELECTOR,
                                            ".nt-card__text, "
                                            ".nt-card__text--multi-line, "
                                            ".notification-card__text")
                time_el = find_element_safe(item, By.CSS_SELECTOR,
                                            ".nt-card__time-ago, "
                                            ".notification-card__time-ago, "
                                            "time")
                # Determine if read/unread
                is_unread = False
                try:
                    classes = item.get_attribute("class") or ""
                    is_unread = "unread" in classes.lower() or "nt-card--unread" in classes
                except Exception:
                    pass

                notification_text = extract_text(text_el)
                if not notification_text:
                    continue

                # Determine notification type from text
                notif_type = "general"
                text_lower = notification_text.lower()
                if "liked" in text_lower or "reacted" in text_lower:
                    notif_type = "reaction"
                elif "commented" in text_lower:
                    notif_type = "comment"
                elif "connection" in text_lower or "accepted" in text_lower:
                    notif_type = "connection"
                elif "message" in text_lower:
                    notif_type = "message"
                elif "job" in text_lower or "hiring" in text_lower:
                    notif_type = "job"
                elif "post" in text_lower or "shared" in text_lower:
                    notif_type = "post"
                elif "birthday" in text_lower or "anniversary" in text_lower:
                    notif_type = "milestone"
                elif "endorsed" in text_lower:
                    notif_type = "endorsement"

                notifications.append({
                    "text": notification_text,
                    "timestamp": extract_text(time_el),
                    "type": notif_type,
                    "is_read": not is_unread,
                })

        except Exception as exc:
            logger.error("Error fetching notifications: %s", exc)

        self.db.log_action("notifications_read", "", f"Read {len(notifications)} notifications")
        logger.info("Read %d notifications", len(notifications))
        return notifications

    # ── Unread Count ─────────────────────────────────────────────────

    def get_unread_count(self) -> int:
        """Get the unread notification count from the nav badge."""
        try:
            badge = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "#notifications-tab-icon .notification-badge__count"),
                (By.CSS_SELECTOR, ".notification-badge--show .notification-badge__count"),
                (By.CSS_SELECTOR, "span.notification-badge__count"),
            ], timeout=5)
            if badge:
                text = extract_text(badge)
                try:
                    return int(text.replace("+", "").strip())
                except ValueError:
                    pass
        except Exception as exc:
            logger.debug("Could not get unread count: %s", exc)

        return 0

    # ── Mark All Read ────────────────────────────────────────────────

    def mark_all_read(self) -> bool:
        """Scroll through notifications to mark them as read."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/notifications/")
        random_sleep(2, 3)

        try:
            # Scroll through all notifications
            for _ in range(5):
                self.driver.execute_script(
                    "window.scrollBy({top: 800, behavior: 'smooth'});"
                )
                random_sleep(1, 2)

            self.db.log_action("notifications_mark_read")
            logger.info("Scrolled through notifications to mark as read")
            return True

        except Exception as exc:
            logger.error("Error marking notifications as read: %s", exc)
            return False
