"""Firefox Selenium session manager — handles browser lifecycle with profile cloning."""

import os
import shutil
import tempfile
import logging
from typing import Optional, List

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.remote.webelement import WebElement
from selenium.common.exceptions import (
    TimeoutException,
    WebDriverException,
    NoSuchElementException,
)

from linkedin_agent.config import Config

logger = logging.getLogger(__name__)


class BrowserManager:
    """Manages a Firefox Selenium session using a cloned user profile."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self._driver: Optional[webdriver.Firefox] = None
        self._temp_profile_dir: Optional[str] = None

    # ── Lifecycle ────────────────────────────────────────────────────

    def start(self) -> None:
        """Clone Firefox profile and launch a Selenium-controlled Firefox instance."""
        if self._driver is not None:
            logger.warning("Browser already running — skipping start")
            return

        # Clone the profile so we don't interfere with normal browsing
        src_profile = self.config.firefox_profile_path
        if not src_profile or not os.path.isdir(src_profile):
            raise FileNotFoundError(
                f"Firefox profile not found at '{src_profile}'. "
                "Set 'firefox_profile' in config.json or log in to Firefox first."
            )

        self._temp_profile_dir = tempfile.mkdtemp(prefix="linkedin_agent_profile_")
        logger.info("Cloning Firefox profile from %s to %s", src_profile, self._temp_profile_dir)

        # Copy profile — skip lock files and cache to speed up and avoid conflicts
        skip_names = {"lock", ".parentlock", "parent.lock", "cache2", "startupCache"}
        for item in os.listdir(src_profile):
            if item in skip_names:
                continue
            src = os.path.join(src_profile, item)
            dst = os.path.join(self._temp_profile_dir, item)
            try:
                if os.path.isdir(src):
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, dst)
            except (PermissionError, OSError) as exc:
                logger.debug("Skipped copying %s: %s", item, exc)

        # Build Firefox options
        options = Options()
        options.add_argument("-profile")
        options.add_argument(self._temp_profile_dir)

        if self.config.headless:
            options.add_argument("-headless")

        # Anti-detection preferences
        options.set_preference("dom.webdriver.enabled", False)
        options.set_preference("useAutomationExtension", False)
        options.set_preference("dom.webnotifications.enabled", False)
        options.set_preference("geo.enabled", False)
        options.set_preference("media.navigator.enabled", False)
        options.set_preference("network.http.referer.spoofSource", True)
        # Disable telemetry
        options.set_preference("toolkit.telemetry.enabled", False)
        options.set_preference("datareporting.healthreport.uploadEnabled", False)

        if os.path.isfile(self.config.firefox_binary):
            options.binary_location = self.config.firefox_binary

        logger.info("Launching Firefox...")
        self._driver = webdriver.Firefox(options=options)
        self._driver.set_page_load_timeout(self.config.page_load_timeout)
        self._driver.implicitly_wait(self.config.implicit_wait)
        self._driver.maximize_window()
        logger.info("Firefox started successfully")

    def quit(self) -> None:
        """Quit the browser and clean up the temporary profile."""
        if self._driver:
            try:
                self._driver.quit()
                logger.info("Firefox closed")
            except WebDriverException as exc:
                logger.warning("Error closing Firefox: %s", exc)
            finally:
                self._driver = None

        if self._temp_profile_dir and os.path.isdir(self._temp_profile_dir):
            try:
                shutil.rmtree(self._temp_profile_dir, ignore_errors=True)
                logger.info("Temp profile cleaned up")
            except OSError as exc:
                logger.warning("Could not remove temp profile: %s", exc)
            finally:
                self._temp_profile_dir = None

    def is_alive(self) -> bool:
        """Check if the browser session is still valid."""
        if self._driver is None:
            return False
        try:
            _ = self._driver.current_url
            return True
        except WebDriverException:
            return False

    # ── Navigation ───────────────────────────────────────────────────

    def navigate(self, url: str) -> None:
        """Navigate to a URL and wait for the page to settle."""
        logger.debug("Navigating to %s", url)
        self.driver.get(url)

    def get_current_url(self) -> str:
        """Return the current page URL."""
        return self.driver.current_url

    def check_login(self) -> bool:
        """Navigate to LinkedIn feed and verify we are logged in."""
        try:
            self.navigate("https://www.linkedin.com/feed/")
            WebDriverWait(self.driver, 10).until(
                lambda d: "feed" in d.current_url or "login" in d.current_url
                or "checkpoint" in d.current_url
            )
            current = self.driver.current_url
            if "login" in current or "checkpoint" in current or "authwall" in current:
                logger.warning("Not logged in — redirected to %s", current)
                return False
            logger.info("LinkedIn session is active")
            return True
        except (TimeoutException, WebDriverException) as exc:
            logger.error("Login check failed: %s", exc)
            return False

    # ── Element Helpers ──────────────────────────────────────────────

    def wait_for_element(self, by: str, value: str,
                         timeout: int = 10) -> WebElement:
        """Wait for a single element to be present and return it."""
        return WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located((by, value))
        )

    def wait_for_elements(self, by: str, value: str,
                          timeout: int = 10) -> List[WebElement]:
        """Wait for multiple elements to be present and return them."""
        WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located((by, value))
        )
        return self.driver.find_elements(by, value)

    def wait_for_clickable(self, by: str, value: str,
                           timeout: int = 10) -> WebElement:
        """Wait for an element to be clickable."""
        return WebDriverWait(self.driver, timeout).until(
            EC.element_to_be_clickable((by, value))
        )

    # ── Scrolling ────────────────────────────────────────────────────

    def scroll_to_bottom(self) -> None:
        """Smoothly scroll to the bottom of the page."""
        self.driver.execute_script(
            "window.scrollTo({top: document.body.scrollHeight, behavior: 'smooth'});"
        )

    def scroll_page(self, pixels: int = 500) -> None:
        """Scroll down by a given number of pixels."""
        self.driver.execute_script(f"window.scrollBy({{top: {pixels}, behavior: 'smooth'}});")

    # ── Screenshots ──────────────────────────────────────────────────

    def take_screenshot(self, name: str = "screenshot") -> str:
        """Save a screenshot and return the file path."""
        os.makedirs(self.config.screenshot_dir, exist_ok=True)
        filepath = os.path.join(self.config.screenshot_dir, f"{name}.png")
        self.driver.save_screenshot(filepath)
        logger.info("Screenshot saved: %s", filepath)
        return filepath

    # ── Properties ───────────────────────────────────────────────────

    @property
    def driver(self) -> webdriver.Firefox:
        """Return the WebDriver instance, raising if not started."""
        if self._driver is None:
            raise RuntimeError("Browser not started. Call start() first.")
        return self._driver
