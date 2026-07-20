"""Messaging engine for LinkedIn — send, read, and reply to messages."""

import logging
from typing import Dict, Any, List

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import TimeoutException

from linkedin_agent.rate_limiter import RateLimiter
from linkedin_agent.database import Database
from linkedin_agent.utils import (
    wait_and_find, wait_and_find_all, find_element_safe, find_elements_safe,
    extract_text, extract_attribute, safe_click, human_type,
    scroll_into_view, random_sleep, try_selectors, ensure_linkedin_url,
)

logger = logging.getLogger(__name__)


class MessagingEngine:
    """Send, read, and reply to LinkedIn messages."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db

    # ── List Conversations ───────────────────────────────────────────

    def get_conversations(self, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent conversations with previews."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/messaging/")
        random_sleep(2, 4)

        conversations: List[Dict[str, Any]] = []
        try:
            items = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".msg-conversation-listitem, li.msg-conversation-listitem__link"
            )
            if not items:
                items = find_elements_safe(
                    self.driver, By.CSS_SELECTOR,
                    ".msg-conversations-container__convo-item-link"
                )

            for item in items[:limit]:
                name_el = find_element_safe(item, By.CSS_SELECTOR,
                                            ".msg-conversation-listitem__participant-names, "
                                            ".msg-conversation-card__participant-names")
                preview_el = find_element_safe(item, By.CSS_SELECTOR,
                                               ".msg-conversation-card__message-snippet, "
                                               ".msg-conversation-listitem__message-snippet")
                time_el = find_element_safe(item, By.CSS_SELECTOR,
                                            ".msg-conversation-listitem__time-stamp, "
                                            ".msg-conversation-card__time-stamp")
                unread_el = find_element_safe(item, By.CSS_SELECTOR,
                                              ".msg-conversation-card__unread-count")

                conversations.append({
                    "contact_name": extract_text(name_el),
                    "last_message_preview": extract_text(preview_el),
                    "timestamp": extract_text(time_el),
                    "unread": unread_el is not None,
                })

        except Exception as exc:
            logger.error("Error listing conversations: %s", exc)

        return conversations

    # ── Read Conversation ────────────────────────────────────────────

    def read_conversation(self, contact_name: str) -> List[Dict[str, str]]:
        """Open a conversation by contact name and extract all messages."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/messaging/")
        random_sleep(2, 3)

        messages: List[Dict[str, str]] = []
        try:
            # Search for the contact in the messaging sidebar
            search_input = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "input.msg-search-form__search-field"),
                (By.CSS_SELECTOR, "input[placeholder*='Search messages']"),
            ], timeout=5)
            if search_input:
                search_input.clear()
                human_type(search_input, contact_name)
                random_sleep(1, 2)

            # Click on the conversation
            convo_items = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".msg-conversation-listitem, .msg-conversations-container__convo-item-link"
            )
            for item in convo_items:
                name_el = find_element_safe(item, By.CSS_SELECTOR,
                                            ".msg-conversation-listitem__participant-names")
                if contact_name.lower() in extract_text(name_el).lower():
                    safe_click(self.driver, item)
                    random_sleep(1, 2)
                    break

            # Extract messages from the thread
            msg_items = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".msg-s-event-listitem, .msg-s-message-list__event"
            )
            for msg in msg_items:
                sender_el = find_element_safe(msg, By.CSS_SELECTOR,
                                              ".msg-s-message-group__name, "
                                              ".msg-s-event-listitem__profile-name")
                text_el = find_element_safe(msg, By.CSS_SELECTOR,
                                            ".msg-s-event-listitem__body, "
                                            ".msg-s-message-group__text")
                time_el = find_element_safe(msg, By.CSS_SELECTOR,
                                            ".msg-s-message-group__timestamp, "
                                            ".msg-s-event-listitem__timestamp")
                messages.append({
                    "sender": extract_text(sender_el),
                    "text": extract_text(text_el),
                    "timestamp": extract_text(time_el),
                })

        except Exception as exc:
            logger.error("Error reading conversation with %s: %s", contact_name, exc)

        return messages

    # ── Send Message ─────────────────────────────────────────────────

    def send_message(self, profile_url: str, text: str) -> bool:
        """Send a new message to someone via their profile page."""
        if not self.rl.can_perform("message_send"):
            raise RuntimeError("Daily message send limit reached")

        self.rl.wait()
        profile_url = ensure_linkedin_url(profile_url)
        self.driver.get(profile_url)
        random_sleep(2, 3)

        try:
            # Click the Message button on profile
            msg_btn = try_selectors(self.driver, [
                (By.XPATH, "//button[.//span[text()='Message']]"),
                (By.CSS_SELECTOR, "button[aria-label*='Message']"),
                (By.CSS_SELECTOR, ".pvs-profile-actions button.artdeco-button--primary"),
            ], timeout=5)
            if not msg_btn:
                logger.warning("Message button not found on %s", profile_url)
                return False
            safe_click(self.driver, msg_btn)
            random_sleep(1, 2)

            # Type message in the composer
            composer = try_selectors(self.driver, [
                (By.CSS_SELECTOR, ".msg-form__contenteditable"),
                (By.CSS_SELECTOR, "div[role='textbox'][contenteditable='true']"),
                (By.CSS_SELECTOR, ".msg-form__msg-content-container div[contenteditable]"),
            ], timeout=5)
            if not composer:
                logger.warning("Message composer not found")
                return False

            safe_click(self.driver, composer)
            random_sleep(0.3, 0.6)
            human_type(composer, text)
            random_sleep(0.5, 1)

            # Click Send
            send_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.msg-form__send-button"),
                (By.XPATH, "//button[.//span[text()='Send']]"),
                (By.CSS_SELECTOR, "button[type='submit'].msg-form__send-button"),
            ], timeout=3)
            if send_btn:
                safe_click(self.driver, send_btn)
                random_sleep(1, 2)

            self.rl.record_action("message_send", profile_url)
            self.db.save_message(profile_url, "sent", text)
            logger.info("Message sent to %s", profile_url)
            return True

        except Exception as exc:
            logger.error("Failed to send message to %s: %s", profile_url, exc)
            self.db.log_action("message_send", profile_url, str(exc), status="error")
            return False

    # ── Reply to Conversation ────────────────────────────────────────

    def reply_to_conversation(self, contact_name: str, text: str) -> bool:
        """Reply to an existing conversation found by contact name."""
        if not self.rl.can_perform("message_reply"):
            raise RuntimeError("Daily message reply limit reached")

        self.rl.wait()
        self.driver.get("https://www.linkedin.com/messaging/")
        random_sleep(2, 3)

        try:
            # Find the conversation
            convo_items = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".msg-conversation-listitem, .msg-conversations-container__convo-item-link"
            )
            found = False
            for item in convo_items:
                name_el = find_element_safe(item, By.CSS_SELECTOR,
                                            ".msg-conversation-listitem__participant-names")
                if contact_name.lower() in extract_text(name_el).lower():
                    safe_click(self.driver, item)
                    random_sleep(1, 2)
                    found = True
                    break

            if not found:
                logger.warning("Conversation with '%s' not found", contact_name)
                return False

            # Type reply
            composer = try_selectors(self.driver, [
                (By.CSS_SELECTOR, ".msg-form__contenteditable"),
                (By.CSS_SELECTOR, "div[role='textbox'][contenteditable='true']"),
            ], timeout=5)
            if not composer:
                logger.warning("Reply composer not found")
                return False

            safe_click(self.driver, composer)
            random_sleep(0.3, 0.6)
            human_type(composer, text)
            random_sleep(0.5, 1)

            # Send
            send_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.msg-form__send-button"),
                (By.XPATH, "//button[.//span[text()='Send']]"),
            ], timeout=3)
            if send_btn:
                safe_click(self.driver, send_btn)
                random_sleep(1, 2)

            self.rl.record_action("message_reply", contact_name)
            self.db.save_message(contact_name, "sent", text)
            logger.info("Replied to %s", contact_name)
            return True

        except Exception as exc:
            logger.error("Failed to reply to %s: %s", contact_name, exc)
            self.db.log_action("message_reply", contact_name, str(exc), status="error")
            return False

    # ── Unread Count ─────────────────────────────────────────────────

    def get_unread_count(self) -> int:
        """Return the number of unread message conversations."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/messaging/")
        random_sleep(2, 3)

        try:
            unread_badges = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".msg-conversation-card__unread-count"
            )
            return len(unread_badges)
        except Exception:
            # Try nav badge
            badge = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "#messaging-tab-icon .notification-badge__count"),
                (By.CSS_SELECTOR, ".msg-overlay-bubble-header__unread-count"),
            ], timeout=3)
            if badge:
                text = extract_text(badge)
                try:
                    return int(text.replace("+", ""))
                except ValueError:
                    pass
            return 0
