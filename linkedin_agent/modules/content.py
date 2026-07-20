"""Content management — create posts, like, comment, share on LinkedIn."""

import os
import logging
from typing import Dict, Any, List, Optional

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


class ContentManager:
    """Create, like, comment, share, and manage LinkedIn posts."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db

    # ── Create Post ──────────────────────────────────────────────────

    def create_post(self, text: str, image_path: Optional[str] = None) -> bool:
        """Create a new LinkedIn post with optional image."""
        if not self.rl.can_perform("post_create"):
            raise RuntimeError("Daily post creation limit reached")

        self.rl.wait()
        self.driver.get("https://www.linkedin.com/feed/")
        random_sleep(2, 4)

        try:
            # Click "Start a post" button
            start_post = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.share-box-feed-entry__trigger"),
                (By.XPATH, "//button[contains(@class,'share-box')]"),
                (By.CSS_SELECTOR, ".share-box-feed-entry__top-bar button"),
                (By.XPATH, "//span[text()='Start a post']/ancestor::button"),
            ], timeout=8)
            if not start_post:
                logger.error("Could not find 'Start a post' button")
                return False
            safe_click(self.driver, start_post)
            random_sleep(1, 2)

            # Type in the post editor
            editor = try_selectors(self.driver, [
                (By.CSS_SELECTOR, ".ql-editor[contenteditable='true']"),
                (By.CSS_SELECTOR, "div[role='textbox'][contenteditable='true']"),
                (By.CSS_SELECTOR, ".share-creation-state__text-editor div[contenteditable]"),
            ], timeout=5)
            if not editor:
                logger.error("Post editor not found")
                return False
            safe_click(self.driver, editor)
            random_sleep(0.3, 0.5)
            human_type(editor, text, delay_range=(0.02, 0.06))
            random_sleep(1, 2)

            # Upload image if provided
            if image_path and os.path.isfile(image_path):
                photo_btn = try_selectors(self.driver, [
                    (By.CSS_SELECTOR, "button[aria-label='Add a photo']"),
                    (By.XPATH, "//button[contains(@aria-label,'photo')]"),
                    (By.CSS_SELECTOR, ".share-creation-state__footer button:first-child"),
                ], timeout=3)
                if photo_btn:
                    safe_click(self.driver, photo_btn)
                    random_sleep(1, 2)
                    file_input = try_selectors(self.driver, [
                        (By.CSS_SELECTOR, "input[type='file']"),
                        (By.XPATH, "//input[@type='file' and @accept]"),
                    ], timeout=5)
                    if file_input:
                        file_input.send_keys(os.path.abspath(image_path))
                        random_sleep(2, 4)

            # Click Post button
            post_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.share-actions__primary-action"),
                (By.XPATH, "//button[.//span[text()='Post']]"),
                (By.CSS_SELECTOR, ".share-box_actions button.artdeco-button--primary"),
            ], timeout=5)
            if post_btn:
                safe_click(self.driver, post_btn)
                random_sleep(2, 4)

            self.rl.record_action("post_create", "", text[:100])
            logger.info("Post created successfully")
            return True

        except Exception as exc:
            logger.error("Failed to create post: %s", exc)
            self.db.log_action("post_create", "", str(exc), status="error")
            return False

    # ── Like Post ────────────────────────────────────────────────────

    def like_post(self, post_url: str) -> bool:
        """Like a specific post by URL."""
        if not self.rl.can_perform("post_like"):
            raise RuntimeError("Daily like limit reached")

        self.rl.wait()
        post_url = ensure_linkedin_url(post_url)
        self.driver.get(post_url)
        random_sleep(2, 3)

        try:
            like_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.reactions-react-button:not(.react-button--active)"),
                (By.XPATH, "//button[contains(@aria-label,'Like')]"),
                (By.CSS_SELECTOR, ".social-actions-bar button:first-child"),
            ], timeout=5)
            if not like_btn:
                logger.info("Like button not found or post already liked")
                return False
            safe_click(self.driver, like_btn)
            random_sleep(1, 2)

            self.rl.record_action("post_like", post_url)
            logger.info("Liked post: %s", post_url)
            return True

        except Exception as exc:
            logger.error("Failed to like post: %s", exc)
            self.db.log_action("post_like", post_url, str(exc), status="error")
            return False

    # ── Comment on Post ──────────────────────────────────────────────

    def comment_on_post(self, post_url: str, comment: str) -> bool:
        """Add a comment to a post."""
        if not self.rl.can_perform("post_comment"):
            raise RuntimeError("Daily comment limit reached")

        self.rl.wait()
        post_url = ensure_linkedin_url(post_url)
        self.driver.get(post_url)
        random_sleep(2, 3)

        try:
            # Click Comment button to open comment box
            comment_btn = try_selectors(self.driver, [
                (By.XPATH, "//button[contains(@aria-label,'Comment')]"),
                (By.CSS_SELECTOR, "button.comment-button"),
                (By.CSS_SELECTOR, ".social-actions-bar button:nth-child(2)"),
            ], timeout=5)
            if comment_btn:
                safe_click(self.driver, comment_btn)
                random_sleep(1, 2)

            # Type comment
            comment_box = try_selectors(self.driver, [
                (By.CSS_SELECTOR, ".ql-editor[contenteditable='true']"),
                (By.CSS_SELECTOR, "div[role='textbox'][contenteditable='true']"),
                (By.CSS_SELECTOR, ".comments-comment-texteditor div[contenteditable]"),
            ], timeout=5)
            if not comment_box:
                logger.warning("Comment box not found")
                return False
            safe_click(self.driver, comment_box)
            random_sleep(0.3, 0.5)
            human_type(comment_box, comment, delay_range=(0.02, 0.08))
            random_sleep(0.5, 1)

            # Submit comment
            submit_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.comments-comment-box__submit-button"),
                (By.XPATH, "//button[contains(@class,'comments-comment-box__submit')]"),
                (By.CSS_SELECTOR, "button[data-control-name='comment_submit']"),
            ], timeout=3)
            if submit_btn:
                safe_click(self.driver, submit_btn)
            else:
                # Fallback: press Ctrl+Enter
                comment_box.send_keys(Keys.CONTROL + Keys.RETURN)
            random_sleep(1, 2)

            self.rl.record_action("post_comment", post_url, comment[:100])
            logger.info("Commented on post: %s", post_url)
            return True

        except Exception as exc:
            logger.error("Failed to comment on post: %s", exc)
            self.db.log_action("post_comment", post_url, str(exc), status="error")
            return False

    # ── Share Post ───────────────────────────────────────────────────

    def share_post(self, post_url: str, comment: str = "") -> bool:
        """Share/repost a post, optionally adding a comment."""
        if not self.rl.can_perform("post_share"):
            raise RuntimeError("Daily share limit reached")

        self.rl.wait()
        post_url = ensure_linkedin_url(post_url)
        self.driver.get(post_url)
        random_sleep(2, 3)

        try:
            repost_btn = try_selectors(self.driver, [
                (By.XPATH, "//button[contains(@aria-label,'Repost')]"),
                (By.CSS_SELECTOR, "button.social-reshare-button"),
                (By.CSS_SELECTOR, ".social-actions-bar button:nth-child(3)"),
            ], timeout=5)
            if not repost_btn:
                logger.warning("Repost button not found")
                return False
            safe_click(self.driver, repost_btn)
            random_sleep(1, 2)

            if comment:
                # Choose "Repost with your thoughts"
                with_thoughts = try_selectors(self.driver, [
                    (By.XPATH, "//span[contains(text(),'Repost with your thoughts')]/.."),
                    (By.CSS_SELECTOR, ".social-share-reshare-modal button"),
                ], timeout=3)
                if with_thoughts:
                    safe_click(self.driver, with_thoughts)
                    random_sleep(1, 2)
                    editor = try_selectors(self.driver, [
                        (By.CSS_SELECTOR, ".ql-editor[contenteditable='true']"),
                        (By.CSS_SELECTOR, "div[role='textbox'][contenteditable='true']"),
                    ], timeout=5)
                    if editor:
                        safe_click(self.driver, editor)
                        human_type(editor, comment)
                        random_sleep(0.5, 1)
                    post_btn = try_selectors(self.driver, [
                        (By.XPATH, "//button[.//span[text()='Post']]"),
                        (By.CSS_SELECTOR, "button.share-actions__primary-action"),
                    ], timeout=3)
                    if post_btn:
                        safe_click(self.driver, post_btn)
            else:
                # Quick repost
                quick_repost = try_selectors(self.driver, [
                    (By.XPATH, "//span[contains(text(),'Repost')]/.."),
                    (By.CSS_SELECTOR, ".social-share-reshare-modal li:first-child button"),
                ], timeout=3)
                if quick_repost:
                    safe_click(self.driver, quick_repost)

            random_sleep(1, 2)
            self.rl.record_action("post_share", post_url)
            logger.info("Shared post: %s", post_url)
            return True

        except Exception as exc:
            logger.error("Failed to share post: %s", exc)
            self.db.log_action("post_share", post_url, str(exc), status="error")
            return False

    # ── Delete Post ──────────────────────────────────────────────────

    def delete_post(self, post_url: str) -> bool:
        """Delete own post."""
        self.rl.wait()
        post_url = ensure_linkedin_url(post_url)
        self.driver.get(post_url)
        random_sleep(2, 3)

        try:
            menu_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.feed-shared-control-menu__trigger"),
                (By.CSS_SELECTOR, "button[aria-label*='more actions']"),
            ], timeout=5)
            if not menu_btn:
                logger.warning("Post menu not found")
                return False
            safe_click(self.driver, menu_btn)
            random_sleep(0.5, 1)

            delete_opt = try_selectors(self.driver, [
                (By.XPATH, "//span[text()='Delete post']/.."),
                (By.CSS_SELECTOR, "li.feed-shared-control-menu__item--delete"),
            ], timeout=3)
            if delete_opt:
                safe_click(self.driver, delete_opt)
                random_sleep(0.5, 1)
                confirm = try_selectors(self.driver, [
                    (By.XPATH, "//button[.//span[text()='Delete']]"),
                    (By.CSS_SELECTOR, ".artdeco-modal button.artdeco-button--primary"),
                ], timeout=3)
                if confirm:
                    safe_click(self.driver, confirm)
                    random_sleep(1, 2)

            self.db.log_action("post_delete", post_url)
            logger.info("Deleted post: %s", post_url)
            return True

        except Exception as exc:
            logger.error("Failed to delete post: %s", exc)
            return False

    # ── My Posts ──────────────────────────────────────────────────────

    def get_my_posts(self, limit: int = 10) -> List[Dict[str, Any]]:
        """List own recent posts with engagement stats."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/in/me/recent-activity/all/")
        random_sleep(2, 4)

        posts: List[Dict[str, Any]] = []
        try:
            post_items = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".feed-shared-update-v2, .profile-creator-shared-feed-update__container"
            )
            for item in post_items[:limit]:
                text_el = find_element_safe(item, By.CSS_SELECTOR,
                                            ".feed-shared-text__text-view, "
                                            ".feed-shared-update-v2__commentary span")
                likes_el = find_element_safe(item, By.CSS_SELECTOR,
                                             ".social-details-social-counts__reactions-count")
                comments_el = find_element_safe(item, By.CSS_SELECTOR,
                                                 "button.social-details-social-counts__comments")
                link_el = find_element_safe(item, By.CSS_SELECTOR,
                                            "a.feed-shared-update-v2__permalink, "
                                            "a[data-control-name='update_permalink']")
                posts.append({
                    "text": extract_text(text_el)[:200],
                    "likes": extract_text(likes_el),
                    "comments": extract_text(comments_el),
                    "post_url": extract_attribute(link_el, "href"),
                })
        except Exception as exc:
            logger.error("Error fetching own posts: %s", exc)

        return posts
