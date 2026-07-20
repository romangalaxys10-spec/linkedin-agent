"""Network / connection management for LinkedIn."""

import logging
from typing import Dict, Any, List

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException

from linkedin_agent.rate_limiter import RateLimiter
from linkedin_agent.database import Database
from linkedin_agent.utils import (
    wait_and_find, wait_and_find_all, find_element_safe, find_elements_safe,
    extract_text, extract_attribute, safe_click, human_type,
    scroll_into_view, random_sleep, try_selectors, try_click_selectors,
    ensure_linkedin_url,
)

logger = logging.getLogger(__name__)


class NetworkManager:
    """Send, accept, reject, and manage LinkedIn connections."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db

    # ── Send Connection ──────────────────────────────────────────────

    def send_connection(self, profile_url: str, note: str = "") -> bool:
        """Send a connection request, optionally with a personalised note."""
        if not self.rl.can_perform("connection_send"):
            raise RuntimeError("Daily connection send limit reached")

        self.rl.wait()
        profile_url = ensure_linkedin_url(profile_url)
        self.driver.get(profile_url)
        random_sleep(2, 4)

        try:
            # Try to find a Connect button
            connect_btn = try_selectors(self.driver, [
                (By.XPATH, "//button[contains(@aria-label,'Invite') and contains(@aria-label,'connect')]"),
                (By.XPATH, "//button[.//span[text()='Connect']]"),
                (By.CSS_SELECTOR, "button.pvs-profile-actions__action[aria-label*='connect' i]"),
            ], timeout=5)

            # If not found, try More → Connect
            if not connect_btn:
                more_btn = try_selectors(self.driver, [
                    (By.CSS_SELECTOR, "button[aria-label='More actions']"),
                    (By.XPATH, "//button[.//span[text()='More']]"),
                ], timeout=3)
                if more_btn:
                    safe_click(self.driver, more_btn)
                    random_sleep(0.5, 1)
                    connect_btn = try_selectors(self.driver, [
                        (By.XPATH, "//div[contains(@class,'artdeco-dropdown')]//span[text()='Connect']/ancestor::li"),
                        (By.XPATH, "//span[text()='Connect']/.."),
                    ], timeout=3)

            if not connect_btn:
                logger.warning("Connect button not found on %s", profile_url)
                self.db.log_action("connection_send", profile_url,
                                   "Connect button not found", status="error")
                return False

            safe_click(self.driver, connect_btn)
            random_sleep(1, 2)

            # Add a note if requested
            if note:
                add_note_btn = try_selectors(self.driver, [
                    (By.XPATH, "//button[.//span[text()='Add a note']]"),
                    (By.CSS_SELECTOR, "button[aria-label='Add a note']"),
                ], timeout=3)
                if add_note_btn:
                    safe_click(self.driver, add_note_btn)
                    random_sleep(0.5, 1)
                    textarea = try_selectors(self.driver, [
                        (By.CSS_SELECTOR, "textarea[name='message']"),
                        (By.CSS_SELECTOR, "textarea#custom-message"),
                        (By.TAG_NAME, "textarea"),
                    ], timeout=3)
                    if textarea:
                        human_type(textarea, note[:300])
                        random_sleep(0.5, 1)

            # Click Send
            send_btn = try_selectors(self.driver, [
                (By.XPATH, "//button[.//span[text()='Send']]"),
                (By.CSS_SELECTOR, "button[aria-label='Send now']"),
                (By.CSS_SELECTOR, "button.artdeco-button--primary"),
            ], timeout=3)
            if send_btn:
                safe_click(self.driver, send_btn)
                random_sleep(1, 2)

            self.rl.record_action("connection_send", profile_url)
            self.db.save_connection("", profile_url, "", "sent")
            logger.info("Connection request sent to %s", profile_url)
            return True

        except Exception as exc:
            logger.error("Failed to send connection to %s: %s", profile_url, exc)
            self.db.log_action("connection_send", profile_url, str(exc), status="error")
            return False

    # ── Accept Connections ───────────────────────────────────────────

    def accept_connections(self, limit: int = 0) -> List[str]:
        """Accept pending connection invitations. limit=0 means all."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/mynetwork/invitation-manager/")
        random_sleep(2, 4)

        accepted: List[str] = []
        try:
            cards = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".invitation-card, .mn-invitation-list li, li.invitation-card__container"
            )
            if not cards:
                logger.info("No pending invitations found")
                return accepted

            max_accept = limit if limit > 0 else len(cards)
            for card in cards[:max_accept]:
                if not self.rl.can_perform("connection_accept"):
                    logger.warning("Connection accept limit reached")
                    break

                name_el = find_element_safe(card, By.CSS_SELECTOR,
                                            ".invitation-card__title, span.invitation-card__name")
                name = extract_text(name_el) or "Unknown"

                accept_btn = find_element_safe(card, By.XPATH,
                                               ".//button[.//span[text()='Accept']]")
                if not accept_btn:
                    accept_btn = find_element_safe(card, By.CSS_SELECTOR,
                                                   "button[aria-label*='Accept']")
                if accept_btn:
                    safe_click(self.driver, accept_btn)
                    random_sleep(1, 2)
                    self.rl.record_action("connection_accept", name)
                    self.db.save_connection(name, "", "", "accepted")
                    accepted.append(name)
                    logger.info("Accepted connection: %s", name)

        except Exception as exc:
            logger.error("Error accepting connections: %s", exc)

        return accepted

    # ── Reject Connection ────────────────────────────────────────────

    def reject_connection(self, name: str) -> bool:
        """Ignore a specific pending invitation by name."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/mynetwork/invitation-manager/")
        random_sleep(2, 3)

        try:
            cards = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".invitation-card, li.invitation-card__container"
            )
            for card in cards:
                name_el = find_element_safe(card, By.CSS_SELECTOR, ".invitation-card__title")
                card_name = extract_text(name_el)
                if name.lower() in card_name.lower():
                    ignore_btn = find_element_safe(card, By.XPATH,
                                                   ".//button[.//span[text()='Ignore']]")
                    if not ignore_btn:
                        ignore_btn = find_element_safe(card, By.CSS_SELECTOR,
                                                       "button[aria-label*='Ignore']")
                    if ignore_btn:
                        safe_click(self.driver, ignore_btn)
                        random_sleep(1, 2)
                        self.db.log_action("connection_reject", name)
                        self.db.save_connection(name, "", "", "rejected")
                        logger.info("Rejected connection: %s", name)
                        return True
            logger.warning("Invitation from '%s' not found", name)
            return False
        except Exception as exc:
            logger.error("Error rejecting connection: %s", exc)
            return False

    # ── Withdraw Sent Connection ─────────────────────────────────────

    def withdraw_connection(self, profile_url: str) -> bool:
        """Withdraw a pending sent connection request."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/mynetwork/invitation-manager/sent/")
        random_sleep(2, 3)

        try:
            cards = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".invitation-card, li.invitation-card__container"
            )
            for card in cards:
                link_el = find_element_safe(card, By.CSS_SELECTOR, "a[href*='/in/']")
                href = extract_attribute(link_el, "href")
                if profile_url.rstrip("/") in href:
                    withdraw_btn = find_element_safe(card, By.XPATH,
                                                     ".//button[.//span[text()='Withdraw']]")
                    if not withdraw_btn:
                        withdraw_btn = find_element_safe(card, By.CSS_SELECTOR,
                                                         "button[aria-label*='Withdraw']")
                    if withdraw_btn:
                        safe_click(self.driver, withdraw_btn)
                        random_sleep(0.5, 1)
                        # Confirm withdrawal
                        confirm = try_selectors(self.driver, [
                            (By.XPATH, "//button[.//span[text()='Withdraw']]"),
                            (By.CSS_SELECTOR, ".artdeco-modal button.artdeco-button--primary"),
                        ], timeout=3)
                        if confirm:
                            safe_click(self.driver, confirm)
                            random_sleep(1, 2)
                        self.db.log_action("connection_withdraw", profile_url)
                        logger.info("Withdrew connection request to %s", profile_url)
                        return True
            logger.warning("Sent invitation to %s not found", profile_url)
            return False
        except Exception as exc:
            logger.error("Error withdrawing connection: %s", exc)
            return False

    # ── Remove Connection ────────────────────────────────────────────

    def remove_connection(self, profile_url: str) -> bool:
        """Remove an existing connection."""
        self.rl.wait()
        profile_url = ensure_linkedin_url(profile_url)
        self.driver.get(profile_url)
        random_sleep(2, 3)

        try:
            more_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button[aria-label='More actions']"),
                (By.XPATH, "//button[.//span[text()='More']]"),
            ], timeout=5)
            if not more_btn:
                logger.warning("More button not found on profile")
                return False
            safe_click(self.driver, more_btn)
            random_sleep(0.5, 1)

            remove_btn = try_selectors(self.driver, [
                (By.XPATH, "//span[text()='Remove connection']/.."),
                (By.CSS_SELECTOR, "div[data-control-name='remove_connection']"),
            ], timeout=3)
            if not remove_btn:
                logger.warning("Remove connection option not found")
                return False
            safe_click(self.driver, remove_btn)
            random_sleep(0.5, 1)

            # Confirm
            confirm = try_selectors(self.driver, [
                (By.XPATH, "//button[.//span[text()='Remove']]"),
                (By.CSS_SELECTOR, ".artdeco-modal button.artdeco-button--primary"),
            ], timeout=3)
            if confirm:
                safe_click(self.driver, confirm)
                random_sleep(1, 2)

            self.db.log_action("connection_remove", profile_url)
            self.db.save_connection("", profile_url, "", "removed")
            logger.info("Removed connection: %s", profile_url)
            return True

        except Exception as exc:
            logger.error("Error removing connection: %s", exc)
            return False

    # ── List Invitations ─────────────────────────────────────────────

    def get_pending_invitations(self) -> List[Dict[str, str]]:
        """Return list of pending received invitations."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/mynetwork/invitation-manager/")
        random_sleep(2, 3)

        invitations: List[Dict[str, str]] = []
        cards = find_elements_safe(
            self.driver, By.CSS_SELECTOR,
            ".invitation-card, li.invitation-card__container"
        )
        for card in cards[:50]:
            name_el = find_element_safe(card, By.CSS_SELECTOR, ".invitation-card__title")
            headline_el = find_element_safe(card, By.CSS_SELECTOR, ".invitation-card__subtitle")
            link_el = find_element_safe(card, By.CSS_SELECTOR, "a[href*='/in/']")
            invitations.append({
                "name": extract_text(name_el),
                "headline": extract_text(headline_el),
                "profile_url": extract_attribute(link_el, "href"),
            })
        return invitations

    def get_sent_invitations(self) -> List[Dict[str, str]]:
        """Return list of sent pending invitations."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/mynetwork/invitation-manager/sent/")
        random_sleep(2, 3)

        invitations: List[Dict[str, str]] = []
        cards = find_elements_safe(
            self.driver, By.CSS_SELECTOR,
            ".invitation-card, li.invitation-card__container"
        )
        for card in cards[:50]:
            name_el = find_element_safe(card, By.CSS_SELECTOR, ".invitation-card__title")
            headline_el = find_element_safe(card, By.CSS_SELECTOR, ".invitation-card__subtitle")
            link_el = find_element_safe(card, By.CSS_SELECTOR, "a[href*='/in/']")
            invitations.append({
                "name": extract_text(name_el),
                "headline": extract_text(headline_el),
                "profile_url": extract_attribute(link_el, "href"),
            })
        return invitations
