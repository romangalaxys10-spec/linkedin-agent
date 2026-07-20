"""Shared DOM-interaction utilities for LinkedIn modules."""

import re
import time
import random
import logging
from typing import Optional, List
from urllib.parse import urlparse

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    ElementNotInteractableException,
    StaleElementReferenceException,
    TimeoutException,
    NoSuchElementException,
)

logger = logging.getLogger(__name__)


# ── Typing ───────────────────────────────────────────────────────────

def human_type(element: WebElement, text: str,
               delay_range: tuple = (0.04, 0.14)) -> None:
    """Type *text* into *element* one character at a time with random delays."""
    for char in text:
        element.send_keys(char)
        time.sleep(random.uniform(*delay_range))


# ── Clicking ─────────────────────────────────────────────────────────

def safe_click(driver: WebDriver, element: WebElement) -> None:
    """Scroll an element into view and click it, falling back to JS click."""
    try:
        scroll_into_view(driver, element)
        time.sleep(random.uniform(0.2, 0.5))
        element.click()
    except (ElementClickInterceptedException, ElementNotInteractableException):
        logger.debug("Normal click intercepted — trying JS click")
        driver.execute_script("arguments[0].click();", element)


# ── Finding Elements ─────────────────────────────────────────────────

def wait_and_find(driver: WebDriver, by: str, value: str,
                  timeout: int = 10) -> WebElement:
    """Wait for and return a single matching element."""
    return WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located((by, value))
    )


def wait_and_find_all(driver: WebDriver, by: str, value: str,
                      timeout: int = 10) -> List[WebElement]:
    """Wait for at least one match and return all matching elements."""
    WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located((by, value))
    )
    return driver.find_elements(by, value)


def find_element_safe(driver: WebDriver, by: str, value: str) -> Optional[WebElement]:
    """Return element or None without raising."""
    try:
        return driver.find_element(by, value)
    except (NoSuchElementException, StaleElementReferenceException):
        return None


def find_elements_safe(driver: WebDriver, by: str, value: str) -> List[WebElement]:
    """Return elements or empty list without raising."""
    try:
        return driver.find_elements(by, value)
    except (NoSuchElementException, StaleElementReferenceException):
        return []


def try_selectors(driver: WebDriver, selectors: List[tuple],
                  timeout: int = 5) -> Optional[WebElement]:
    """Try a list of (By, value) selectors and return the first match found."""
    for by, value in selectors:
        try:
            el = WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((by, value))
            )
            return el
        except TimeoutException:
            continue
    return None


def try_click_selectors(driver: WebDriver, selectors: List[tuple],
                        timeout: int = 5) -> bool:
    """Try clicking the first matching element from a list of selectors."""
    el = try_selectors(driver, selectors, timeout)
    if el:
        safe_click(driver, el)
        return True
    return False


# ── Scrolling ────────────────────────────────────────────────────────

def scroll_into_view(driver: WebDriver, element: WebElement) -> None:
    """Scroll an element into the visible viewport."""
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'smooth'});",
        element,
    )
    time.sleep(0.3)


# ── Text Extraction ──────────────────────────────────────────────────

def extract_text(element: Optional[WebElement]) -> str:
    """Safely extract text from an element, returning '' on failure."""
    if element is None:
        return ""
    try:
        return element.text.strip()
    except (StaleElementReferenceException, AttributeError):
        return ""


def extract_attribute(element: Optional[WebElement], attr: str) -> str:
    """Safely extract an attribute value from an element."""
    if element is None:
        return ""
    try:
        val = element.get_attribute(attr)
        return val.strip() if val else ""
    except (StaleElementReferenceException, AttributeError):
        return ""


# ── Sleeping ─────────────────────────────────────────────────────────

def random_sleep(min_s: float = 1.0, max_s: float = 3.0) -> None:
    """Sleep for a uniformly random duration."""
    time.sleep(random.uniform(min_s, max_s))


# ── URL Helpers ──────────────────────────────────────────────────────

def parse_linkedin_id(url: str) -> str:
    """Extract the LinkedIn profile vanity name from a URL.

    E.g. 'https://www.linkedin.com/in/john-doe/' → 'john-doe'
    """
    path = urlparse(url).path.rstrip("/")
    parts = path.split("/")
    # /in/<id> or /company/<id>
    if len(parts) >= 3:
        return parts[-1]
    return path


def sanitize_filename(name: str) -> str:
    """Remove characters that are invalid in filenames."""
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip()


def ensure_linkedin_url(url: str) -> str:
    """Ensure a URL starts with the LinkedIn base."""
    if not url.startswith("http"):
        url = "https://www.linkedin.com" + ("" if url.startswith("/") else "/") + url
    return url
