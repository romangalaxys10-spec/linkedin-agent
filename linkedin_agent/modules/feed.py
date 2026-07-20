"""Feed manager — scroll, read, and interact with the LinkedIn feed."""

import logging
import random
from typing import Dict, Any, List, Optional

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException

from linkedin_agent.rate_limiter import RateLimiter
from linkedin_agent.database import Database
from linkedin_agent.utils import (
    find_element_safe, find_elements_safe,
    extract_text, extract_attribute, safe_click,
    scroll_into_view, random_sleep, try_selectors, human_type,
)

logger = logging.getLogger(__name__)

DEFAULT_COMMENT_TEMPLATES = [
    "Great insights! Thanks for sharing.",
    "Very informative post, appreciate it!",
    "Thanks for sharing this perspective!",
    "Interesting take on this topic!",
    "Well said! Couldn't agree more.",
]


class FeedManager:
    """Scroll, read, and interact with the LinkedIn feed."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db

    # ── Get Feed Posts ───────────────────────────────────────────────

    def get_feed_posts(self, count: int = 10) -> List[Dict[str, Any]]:
        """Navigate to the feed and extract posts."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/feed/")
        random_sleep(2, 4)

        posts: List[Dict[str, Any]] = []
        scroll_attempts = 0
        max_scrolls = (count // 3) + 2  # ~3 posts per scroll

        while len(posts) < count and scroll_attempts < max_scrolls:
            try:
                post_elements = find_elements_safe(
                    self.driver, By.CSS_SELECTOR,
                    ".feed-shared-update-v2"
                )
                for el in post_elements[len(posts):]:
                    if len(posts) >= count:
                        break

                    author_el = find_element_safe(el, By.CSS_SELECTOR,
                                                  ".update-components-actor__name span, "
                                                  ".feed-shared-actor__name span")
                    text_el = find_element_safe(el, By.CSS_SELECTOR,
                                                ".feed-shared-text__text-view span, "
                                                ".feed-shared-update-v2__commentary span")
                    likes_el = find_element_safe(el, By.CSS_SELECTOR,
                                                 ".social-details-social-counts__reactions-count")
                    comments_el = find_element_safe(el, By.CSS_SELECTOR,
                                                     "button.social-details-social-counts__comments")
                    link_el = find_element_safe(el, By.CSS_SELECTOR,
                                                "a.feed-shared-update-v2__permalink, "
                                                ".feed-shared-update-v2 a[data-control-name='update_permalink']")
                    time_el = find_element_safe(el, By.CSS_SELECTOR,
                                                ".feed-shared-actor__sub-description span, "
                                                "time")

                    posts.append({
                        "author": extract_text(author_el),
                        "text": extract_text(text_el)[:300],
                        "likes_count": extract_text(likes_el),
                        "comments_count": extract_text(comments_el),
                        "post_url": extract_attribute(link_el, "href"),
                        "timestamp": extract_text(time_el),
                    })

                # Scroll down for more
                self.driver.execute_script(
                    "window.scrollBy({top: 800, behavior: 'smooth'});"
                )
                random_sleep(1.5, 3)
                scroll_attempts += 1

            except Exception as exc:
                logger.error("Error fetching feed posts: %s", exc)
                break

        self.db.log_action("feed_read", "", f"Read {len(posts)} posts")
        logger.info("Read %d feed posts", len(posts))
        return posts

    # ── Scroll Feed ──────────────────────────────────────────────────

    def scroll_feed(self, scroll_count: int = 5) -> None:
        """Simulate natural feed scrolling."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/feed/")
        random_sleep(2, 3)

        for i in range(scroll_count):
            if not self.rl.can_perform("feed_scroll"):
                logger.warning("Feed scroll limit reached")
                break
            pixels = random.randint(400, 900)
            self.driver.execute_script(
                f"window.scrollBy({{top: {pixels}, behavior: 'smooth'}});"
            )
            random_sleep(2, 5)
            self.rl.record_action("feed_scroll")
            logger.debug("Feed scroll %d/%d", i + 1, scroll_count)

        self.db.log_action("feed_scroll", "", f"Scrolled {scroll_count} times")
        logger.info("Scrolled feed %d times", scroll_count)

    # ── Auto-interact with Feed ──────────────────────────────────────

    def interact_with_feed(self, max_likes: int = 5, max_comments: int = 0,
                           comment_templates: Optional[List[str]] = None) -> Dict[str, int]:
        """Scroll feed and selectively like/comment on posts."""
        if comment_templates is None:
            comment_templates = DEFAULT_COMMENT_TEMPLATES

        self.rl.wait()
        self.driver.get("https://www.linkedin.com/feed/")
        random_sleep(2, 4)

        counts = {"likes": 0, "comments": 0, "scrolls": 0}

        post_elements = find_elements_safe(
            self.driver, By.CSS_SELECTOR, ".feed-shared-update-v2"
        )

        for post_el in post_elements:
            if counts["likes"] >= max_likes and counts["comments"] >= max_comments:
                break

            try:
                scroll_into_view(self.driver, post_el)
                random_sleep(1, 3)
                counts["scrolls"] += 1

                # Like
                if counts["likes"] < max_likes and self.rl.can_perform("post_like"):
                    like_btn = find_element_safe(post_el, By.CSS_SELECTOR,
                                                 "button.reactions-react-button:not(.react-button--active)")
                    if like_btn and random.random() > 0.3:
                        safe_click(self.driver, like_btn)
                        random_sleep(1, 2)
                        self.rl.record_action("post_like", "", "feed_auto_like")
                        counts["likes"] += 1

                # Comment
                if (counts["comments"] < max_comments
                        and comment_templates
                        and self.rl.can_perform("post_comment")):
                    if random.random() > 0.6:
                        comment_btn = find_element_safe(post_el, By.XPATH,
                                                        ".//button[contains(@aria-label,'Comment')]")
                        if comment_btn:
                            safe_click(self.driver, comment_btn)
                            random_sleep(1, 2)
                            comment_box = find_element_safe(
                                self.driver, By.CSS_SELECTOR,
                                ".ql-editor[contenteditable='true']"
                            )
                            if comment_box:
                                comment_text = random.choice(comment_templates)
                                safe_click(self.driver, comment_box)
                                human_type(comment_box, comment_text)
                                random_sleep(0.5, 1)
                                submit = find_element_safe(
                                    self.driver, By.CSS_SELECTOR,
                                    "button.comments-comment-box__submit-button"
                                )
                                if submit:
                                    safe_click(self.driver, submit)
                                    random_sleep(1, 2)
                                    self.rl.record_action("post_comment", "", "feed_auto_comment")
                                    counts["comments"] += 1

                # Scroll to next post
                self.driver.execute_script(
                    "window.scrollBy({top: 600, behavior: 'smooth'});"
                )
                random_sleep(1.5, 3)

            except Exception as exc:
                logger.debug("Error interacting with feed post: %s", exc)
                continue

        self.db.log_action("feed_interact", "",
                           f"Likes: {counts['likes']}, Comments: {counts['comments']}")
        logger.info("Feed interaction: %s", counts)
        return counts
