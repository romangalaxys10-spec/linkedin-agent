"""Profile viewing and editing on LinkedIn."""

import logging
from typing import Dict, Any, Optional, List

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from linkedin_agent.rate_limiter import RateLimiter
from linkedin_agent.database import Database
from linkedin_agent.utils import (
    wait_and_find, wait_and_find_all, find_element_safe, find_elements_safe,
    extract_text, extract_attribute, safe_click, human_type,
    scroll_into_view, random_sleep, try_selectors, ensure_linkedin_url,
)

logger = logging.getLogger(__name__)


class ProfileManager:
    """View and edit LinkedIn profiles."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db

    # ── View Profile ─────────────────────────────────────────────────

    def view_profile(self, profile_url: str) -> Dict[str, Any]:
        """Navigate to a profile and extract structured data."""
        if not self.rl.can_perform("profile_view"):
            raise RuntimeError("Daily profile view limit reached")

        self.rl.wait()
        profile_url = ensure_linkedin_url(profile_url)
        self.driver.get(profile_url)
        random_sleep(2, 4)

        data: Dict[str, Any] = {"url": profile_url}

        # Name
        name_el = try_selectors(self.driver, [
            (By.CSS_SELECTOR, "h1.text-heading-xlarge"),
            (By.CSS_SELECTOR, "h1.inline"),
            (By.CSS_SELECTOR, ".pv-top-card h1"),
            (By.TAG_NAME, "h1"),
        ], timeout=8)
        data["name"] = extract_text(name_el)

        # Headline
        headline_el = try_selectors(self.driver, [
            (By.CSS_SELECTOR, ".text-body-medium.break-words"),
            (By.CSS_SELECTOR, ".pv-top-card .text-body-medium"),
            (By.CSS_SELECTOR, "div.text-body-medium"),
        ])
        data["headline"] = extract_text(headline_el)

        # Location
        location_el = try_selectors(self.driver, [
            (By.CSS_SELECTOR, ".pv-top-card--list .text-body-small:not(.hoverable-link-text)"),
            (By.CSS_SELECTOR, "span.text-body-small.inline"),
        ])
        data["location"] = extract_text(location_el)

        # About
        about_el = try_selectors(self.driver, [
            (By.CSS_SELECTOR, "#about ~ div .inline-show-more-text span[aria-hidden='true']"),
            (By.CSS_SELECTOR, ".pv-about-section .inline-show-more-text"),
            (By.CSS_SELECTOR, "section.pv-about-section p"),
        ])
        data["about"] = extract_text(about_el)

        # Current company
        company_el = try_selectors(self.driver, [
            (By.CSS_SELECTOR, "button[aria-label*='Current company'] span"),
            (By.CSS_SELECTOR, ".pv-top-card--experience-list-item"),
        ])
        data["current_company"] = extract_text(company_el)

        # Connections count
        conn_el = try_selectors(self.driver, [
            (By.CSS_SELECTOR, "li.text-body-small a span"),
            (By.CSS_SELECTOR, ".pv-top-card--list-bullet span.t-bold"),
        ])
        data["connections_count"] = extract_text(conn_el)

        # Profile image
        img_el = try_selectors(self.driver, [
            (By.CSS_SELECTOR, ".pv-top-card-profile-picture__image--show"),
            (By.CSS_SELECTOR, "img.pv-top-card-profile-picture__image"),
            (By.CSS_SELECTOR, ".profile-photo-edit__preview"),
        ])
        data["profile_image_url"] = extract_attribute(img_el, "src")

        self.rl.record_action("profile_view", profile_url)
        self.db.log_action("profile_view", profile_url, f"Viewed: {data.get('name', 'unknown')}")
        logger.info("Viewed profile: %s (%s)", data.get("name"), profile_url)
        return data

    def get_my_profile(self) -> Dict[str, Any]:
        """View own profile."""
        return self.view_profile("https://www.linkedin.com/in/me/")

    # ── Edit Profile ─────────────────────────────────────────────────

    def update_headline(self, new_headline: str) -> bool:
        """Update the user's headline on their own profile."""
        if not self.rl.can_perform("profile_edit"):
            raise RuntimeError("Daily profile edit limit reached")

        self.rl.wait()
        self.driver.get("https://www.linkedin.com/in/me/")
        random_sleep(2, 4)

        try:
            # Click the pencil/edit intro button
            edit_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.pv-top-card__edit-button"),
                (By.CSS_SELECTOR, "button[aria-label='Edit intro']"),
                (By.CSS_SELECTOR, ".pv-top-card button.artdeco-button--muted"),
            ], timeout=8)
            if not edit_btn:
                logger.error("Could not find edit button on profile")
                return False
            safe_click(self.driver, edit_btn)
            random_sleep(1, 2)

            # Find headline input
            headline_input = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "input[name='headline']"),
                (By.CSS_SELECTOR, "input#single-line-text-form-component-profileEditFormElement-HEADLINE"),
                (By.XPATH, "//label[contains(text(),'Headline')]/..//input"),
            ], timeout=5)
            if not headline_input:
                logger.error("Could not find headline input field")
                return False

            headline_input.clear()
            human_type(headline_input, new_headline)
            random_sleep(0.5, 1)

            # Save
            save_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.artdeco-button--primary[type='submit']"),
                (By.XPATH, "//button[contains(@class,'artdeco-button--primary')]//span[text()='Save']/.."),
            ])
            if save_btn:
                safe_click(self.driver, save_btn)
                random_sleep(1, 2)

            self.rl.record_action("profile_edit", "headline", new_headline)
            logger.info("Updated headline to: %s", new_headline)
            return True

        except Exception as exc:
            logger.error("Failed to update headline: %s", exc)
            self.db.log_action("profile_edit", "headline", str(exc), status="error")
            return False

    def update_about(self, new_about: str) -> bool:
        """Update the About section of the user's profile."""
        if not self.rl.can_perform("profile_edit"):
            raise RuntimeError("Daily profile edit limit reached")

        self.rl.wait()
        self.driver.get("https://www.linkedin.com/in/me/")
        random_sleep(2, 4)

        try:
            # Scroll to About section
            about_section = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "#about"),
                (By.XPATH, "//section[.//span[text()='About']]"),
            ], timeout=5)
            if about_section:
                scroll_into_view(self.driver, about_section)
                random_sleep(0.5, 1)

            # Click edit on About section
            edit_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "#about ~ .pvs-header__actions button"),
                (By.XPATH, "//section[.//span[text()='About']]//button[contains(@aria-label,'Edit')]"),
            ], timeout=5)
            if not edit_btn:
                logger.error("Could not find About edit button")
                return False
            safe_click(self.driver, edit_btn)
            random_sleep(1, 2)

            # Find the textarea
            textarea = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "textarea[name='summary']"),
                (By.CSS_SELECTOR, ".artdeco-modal textarea"),
                (By.TAG_NAME, "textarea"),
            ], timeout=5)
            if not textarea:
                logger.error("Could not find About textarea")
                return False

            textarea.clear()
            human_type(textarea, new_about, delay_range=(0.02, 0.06))
            random_sleep(0.5, 1)

            # Save
            save_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.artdeco-button--primary[type='submit']"),
                (By.XPATH, "//button//span[text()='Save']/.."),
            ])
            if save_btn:
                safe_click(self.driver, save_btn)
                random_sleep(1, 2)

            self.rl.record_action("profile_edit", "about")
            logger.info("Updated About section")
            return True

        except Exception as exc:
            logger.error("Failed to update About: %s", exc)
            self.db.log_action("profile_edit", "about", str(exc), status="error")
            return False

    def get_profile_connections(self, profile_url: str) -> List[Dict[str, str]]:
        """Extract mutual connections listed on a profile (if visible)."""
        profile_url = ensure_linkedin_url(profile_url)
        self.driver.get(profile_url)
        random_sleep(2, 3)

        connections: List[Dict[str, str]] = []
        try:
            # Look for mutual connections link
            mutual_link = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "a[href*='facetConnectionOf']"),
                (By.XPATH, "//a[contains(@href, 'mutual')]"),
            ], timeout=5)
            if not mutual_link:
                return connections
            safe_click(self.driver, mutual_link)
            random_sleep(2, 3)

            cards = find_elements_safe(self.driver, By.CSS_SELECTOR,
                                       ".reusable-search__result-container")
            for card in cards[:20]:
                name_el = find_element_safe(card, By.CSS_SELECTOR,
                                            ".entity-result__title-text a span span")
                headline_el = find_element_safe(card, By.CSS_SELECTOR,
                                                ".entity-result__primary-subtitle")
                link_el = find_element_safe(card, By.CSS_SELECTOR,
                                            ".entity-result__title-text a")
                connections.append({
                    "name": extract_text(name_el),
                    "headline": extract_text(headline_el),
                    "profile_url": extract_attribute(link_el, "href"),
                })
        except Exception as exc:
            logger.debug("Could not extract mutual connections: %s", exc)

        return connections
