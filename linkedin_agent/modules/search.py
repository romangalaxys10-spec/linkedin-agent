"""Search engine for LinkedIn — people, companies, jobs, and posts."""

import logging
from typing import Dict, Any, List, Optional
from urllib.parse import quote_plus

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException

from linkedin_agent.rate_limiter import RateLimiter
from linkedin_agent.database import Database
from linkedin_agent.utils import (
    wait_and_find, wait_and_find_all, find_element_safe, find_elements_safe,
    extract_text, extract_attribute, safe_click, scroll_into_view,
    random_sleep, try_selectors,
)

logger = logging.getLogger(__name__)


class SearchEngine:
    """Search LinkedIn for people, companies, jobs, and content."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db

    # ── Search People ────────────────────────────────────────────────

    def search_people(self, query: str, filters: Optional[Dict[str, str]] = None,
                      max_pages: int = 3) -> List[Dict[str, Any]]:
        """Search for people by keyword with optional filters."""
        if not self.rl.can_perform("search_people"):
            raise RuntimeError("Daily people search limit reached")

        self.rl.wait()
        url = f"https://www.linkedin.com/search/results/people/?keywords={quote_plus(query)}"
        if filters:
            if "location" in filters:
                url += f"&geoUrn={quote_plus(filters['location'])}"
            if "company" in filters:
                url += f"&company={quote_plus(filters['company'])}"
        self.driver.get(url)
        random_sleep(2, 4)

        all_results: List[Dict[str, Any]] = []
        for page in range(max_pages):
            try:
                cards = find_elements_safe(
                    self.driver, By.CSS_SELECTOR,
                    ".reusable-search__result-container, "
                    "li.reusable-search__result-container"
                )
                for card in cards:
                    name_el = find_element_safe(card, By.CSS_SELECTOR,
                                                ".entity-result__title-text a span span, "
                                                ".entity-result__title-line a span")
                    headline_el = find_element_safe(card, By.CSS_SELECTOR,
                                                    ".entity-result__primary-subtitle")
                    location_el = find_element_safe(card, By.CSS_SELECTOR,
                                                    ".entity-result__secondary-subtitle")
                    link_el = find_element_safe(card, By.CSS_SELECTOR,
                                                ".entity-result__title-text a, "
                                                ".entity-result__title-line a")
                    degree_el = find_element_safe(card, By.CSS_SELECTOR,
                                                  ".entity-result__badge-text span")
                    all_results.append({
                        "name": extract_text(name_el),
                        "headline": extract_text(headline_el),
                        "location": extract_text(location_el),
                        "profile_url": extract_attribute(link_el, "href"),
                        "connection_degree": extract_text(degree_el),
                    })

                # Try next page
                if page < max_pages - 1:
                    next_btn = try_selectors(self.driver, [
                        (By.CSS_SELECTOR, "button.artdeco-pagination__button--next"),
                        (By.XPATH, "//button[@aria-label='Next']"),
                    ], timeout=3)
                    if next_btn:
                        safe_click(self.driver, next_btn)
                        random_sleep(2, 4)
                    else:
                        break
            except Exception as exc:
                logger.error("Error on search page %d: %s", page + 1, exc)
                break

        self.rl.record_action("search_people", query, f"{len(all_results)} results")
        self.db.save_search(query, "people", len(all_results))
        logger.info("People search '%s': %d results", query, len(all_results))
        return all_results

    # ── Search Companies ─────────────────────────────────────────────

    def search_companies(self, query: str) -> List[Dict[str, Any]]:
        """Search for companies."""
        if not self.rl.can_perform("search_companies"):
            raise RuntimeError("Daily company search limit reached")

        self.rl.wait()
        url = f"https://www.linkedin.com/search/results/companies/?keywords={quote_plus(query)}"
        self.driver.get(url)
        random_sleep(2, 4)

        results: List[Dict[str, Any]] = []
        try:
            cards = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".reusable-search__result-container"
            )
            for card in cards:
                name_el = find_element_safe(card, By.CSS_SELECTOR,
                                            ".entity-result__title-text a span span")
                subtitle_el = find_element_safe(card, By.CSS_SELECTOR,
                                                ".entity-result__primary-subtitle")
                followers_el = find_element_safe(card, By.CSS_SELECTOR,
                                                 ".entity-result__secondary-subtitle")
                link_el = find_element_safe(card, By.CSS_SELECTOR,
                                            ".entity-result__title-text a")
                results.append({
                    "name": extract_text(name_el),
                    "industry": extract_text(subtitle_el),
                    "followers": extract_text(followers_el),
                    "company_url": extract_attribute(link_el, "href"),
                })
        except Exception as exc:
            logger.error("Error searching companies: %s", exc)

        self.rl.record_action("search_companies", query, f"{len(results)} results")
        self.db.save_search(query, "companies", len(results))
        return results

    # ── Search Jobs ──────────────────────────────────────────────────

    def search_jobs(self, query: str, filters: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
        """Search for jobs."""
        if not self.rl.can_perform("search_jobs"):
            raise RuntimeError("Daily job search limit reached")

        self.rl.wait()
        url = f"https://www.linkedin.com/search/results/content/?keywords={quote_plus(query)}&searchType=jobs"
        self.driver.get(f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(query)}")
        random_sleep(2, 4)

        results: List[Dict[str, Any]] = []
        try:
            cards = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".jobs-search-results__list-item, "
                ".job-card-container, "
                ".scaffold-layout__list-item"
            )
            for card in cards[:25]:
                title_el = find_element_safe(card, By.CSS_SELECTOR,
                                             ".job-card-list__title, "
                                             "a.job-card-container__link strong")
                company_el = find_element_safe(card, By.CSS_SELECTOR,
                                               ".job-card-container__primary-description, "
                                               ".artdeco-entity-lockup__subtitle")
                location_el = find_element_safe(card, By.CSS_SELECTOR,
                                                ".job-card-container__metadata-item, "
                                                ".artdeco-entity-lockup__caption")
                link_el = find_element_safe(card, By.CSS_SELECTOR,
                                            "a.job-card-list__title, "
                                            "a.job-card-container__link")
                results.append({
                    "title": extract_text(title_el),
                    "company": extract_text(company_el),
                    "location": extract_text(location_el),
                    "job_url": extract_attribute(link_el, "href"),
                })
        except Exception as exc:
            logger.error("Error searching jobs: %s", exc)

        self.rl.record_action("search_jobs", query, f"{len(results)} results")
        self.db.save_search(query, "jobs", len(results))
        return results

    # ── Search Posts ──────────────────────────────────────────────────

    def search_posts(self, query: str) -> List[Dict[str, Any]]:
        """Search for content/posts."""
        self.rl.wait()
        url = f"https://www.linkedin.com/search/results/content/?keywords={quote_plus(query)}"
        self.driver.get(url)
        random_sleep(2, 4)

        results: List[Dict[str, Any]] = []
        try:
            posts = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".feed-shared-update-v2, "
                ".reusable-search__result-container"
            )
            for post in posts[:20]:
                author_el = find_element_safe(post, By.CSS_SELECTOR,
                                              ".update-components-actor__name span, "
                                              ".feed-shared-actor__name span")
                text_el = find_element_safe(post, By.CSS_SELECTOR,
                                            ".feed-shared-text__text-view span, "
                                            ".feed-shared-update-v2__commentary span")
                likes_el = find_element_safe(post, By.CSS_SELECTOR,
                                             ".social-details-social-counts__reactions-count")
                comments_el = find_element_safe(post, By.CSS_SELECTOR,
                                                 "button.social-details-social-counts__comments")
                link_el = find_element_safe(post, By.CSS_SELECTOR,
                                            "a.feed-shared-update-v2__permalink, "
                                            "a[data-control-name='update_permalink']")
                results.append({
                    "author": extract_text(author_el),
                    "text_preview": extract_text(text_el)[:200],
                    "likes": extract_text(likes_el),
                    "comments": extract_text(comments_el),
                    "post_url": extract_attribute(link_el, "href"),
                })
        except Exception as exc:
            logger.error("Error searching posts: %s", exc)

        self.db.save_search(query, "posts", len(results))
        return results
