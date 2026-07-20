"""Job search, details, save, and Easy Apply on LinkedIn."""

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
    extract_text, extract_attribute, safe_click, human_type,
    scroll_into_view, random_sleep, try_selectors, ensure_linkedin_url,
)

logger = logging.getLogger(__name__)


class JobsManager:
    """Search, view, save, and apply to LinkedIn jobs."""

    def __init__(self, driver: WebDriver, rate_limiter: RateLimiter,
                 db: Database) -> None:
        self.driver = driver
        self.rl = rate_limiter
        self.db = db

    # ── Search Jobs ──────────────────────────────────────────────────

    def search_jobs(self, query: str, location: str = "",
                    filters: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
        """Search for jobs with optional location and filters."""
        if not self.rl.can_perform("search_jobs"):
            raise RuntimeError("Daily job search limit reached")

        self.rl.wait()
        url = f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(query)}"
        if location:
            url += f"&location={quote_plus(location)}"
        self.driver.get(url)
        random_sleep(2, 4)

        results: List[Dict[str, Any]] = []
        try:
            cards = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".jobs-search-results__list-item, "
                ".job-card-container, "
                ".scaffold-layout__list-item"
            )
            for card in cards[:30]:
                title_el = find_element_safe(card, By.CSS_SELECTOR,
                                             ".job-card-list__title strong, "
                                             "a.job-card-container__link strong, "
                                             ".artdeco-entity-lockup__title a")
                company_el = find_element_safe(card, By.CSS_SELECTOR,
                                               ".job-card-container__primary-description, "
                                               ".artdeco-entity-lockup__subtitle span")
                location_el = find_element_safe(card, By.CSS_SELECTOR,
                                                ".job-card-container__metadata-item, "
                                                ".artdeco-entity-lockup__caption span")
                link_el = find_element_safe(card, By.CSS_SELECTOR,
                                            "a.job-card-list__title, "
                                            "a.job-card-container__link, "
                                            ".artdeco-entity-lockup__title a")
                time_el = find_element_safe(card, By.CSS_SELECTOR,
                                            "time, .job-card-container__listed-time")
                applicants_el = find_element_safe(card, By.CSS_SELECTOR,
                                                  ".job-card-container__applicant-count")

                results.append({
                    "title": extract_text(title_el),
                    "company": extract_text(company_el),
                    "location": extract_text(location_el),
                    "job_url": extract_attribute(link_el, "href"),
                    "posted_time": extract_text(time_el),
                    "applicants": extract_text(applicants_el),
                })

        except Exception as exc:
            logger.error("Error searching jobs: %s", exc)

        self.rl.record_action("search_jobs", query, f"{len(results)} results")
        self.db.save_search(query, "jobs", len(results))
        logger.info("Job search '%s' in '%s': %d results", query, location, len(results))
        return results

    # ── Job Details ──────────────────────────────────────────────────

    def get_job_details(self, job_url: str) -> Dict[str, Any]:
        """Navigate to a job and extract full details."""
        if not self.rl.can_perform("job_view"):
            raise RuntimeError("Daily job view limit reached")

        self.rl.wait()
        job_url = ensure_linkedin_url(job_url)
        self.driver.get(job_url)
        random_sleep(2, 4)

        details: Dict[str, Any] = {"url": job_url}
        try:
            title_el = try_selectors(self.driver, [
                (By.CSS_SELECTOR, ".job-details-jobs-unified-top-card__job-title h1"),
                (By.CSS_SELECTOR, ".jobs-unified-top-card__job-title"),
                (By.CSS_SELECTOR, "h1.t-24"),
            ], timeout=5)
            details["title"] = extract_text(title_el)

            company_el = try_selectors(self.driver, [
                (By.CSS_SELECTOR, ".job-details-jobs-unified-top-card__company-name a"),
                (By.CSS_SELECTOR, ".jobs-unified-top-card__company-name a"),
            ])
            details["company"] = extract_text(company_el)

            location_el = try_selectors(self.driver, [
                (By.CSS_SELECTOR, ".job-details-jobs-unified-top-card__bullet"),
                (By.CSS_SELECTOR, ".jobs-unified-top-card__bullet"),
            ])
            details["location"] = extract_text(location_el)

            # Job description
            desc_el = try_selectors(self.driver, [
                (By.CSS_SELECTOR, ".jobs-description__content"),
                (By.CSS_SELECTOR, ".jobs-box__html-content"),
                (By.CSS_SELECTOR, "#job-details"),
            ])
            details["description"] = extract_text(desc_el)

            # Criteria items (employment type, seniority, etc.)
            criteria_items = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".jobs-unified-top-card__job-insight span, "
                ".job-details-jobs-unified-top-card__job-insight span"
            )
            criteria_texts = [extract_text(c) for c in criteria_items if extract_text(c)]
            details["criteria"] = criteria_texts

            # Check if Easy Apply available
            easy_apply_btn = find_element_safe(
                self.driver, By.CSS_SELECTOR,
                "button.jobs-apply-button, button[aria-label*='Easy Apply']"
            )
            details["easy_apply"] = easy_apply_btn is not None

        except Exception as exc:
            logger.error("Error getting job details: %s", exc)

        self.rl.record_action("job_view", job_url, details.get("title", ""))
        self.db.save_job(
            details.get("title", ""), details.get("company", ""),
            details.get("location", ""), job_url, "viewed"
        )
        return details

    # ── Save Job ─────────────────────────────────────────────────────

    def save_job(self, job_url: str) -> bool:
        """Save a job for later."""
        if not self.rl.can_perform("job_save"):
            raise RuntimeError("Daily job save limit reached")

        self.rl.wait()
        job_url = ensure_linkedin_url(job_url)
        self.driver.get(job_url)
        random_sleep(2, 3)

        try:
            save_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.jobs-save-button"),
                (By.XPATH, "//button[.//span[text()='Save']]"),
                (By.CSS_SELECTOR, "button[aria-label*='Save']"),
            ], timeout=5)
            if not save_btn:
                logger.warning("Save button not found")
                return False
            safe_click(self.driver, save_btn)
            random_sleep(1, 2)

            self.rl.record_action("job_save", job_url)
            self.db.save_job("", "", "", job_url, "saved")
            logger.info("Job saved: %s", job_url)
            return True

        except Exception as exc:
            logger.error("Failed to save job: %s", exc)
            return False

    # ── Easy Apply ───────────────────────────────────────────────────

    def apply_easy_apply(self, job_url: str) -> bool:
        """Submit an Easy Apply application (basic form filling)."""
        if not self.rl.can_perform("job_apply"):
            raise RuntimeError("Daily job apply limit reached")

        self.rl.wait()
        job_url = ensure_linkedin_url(job_url)
        self.driver.get(job_url)
        random_sleep(2, 4)

        try:
            apply_btn = try_selectors(self.driver, [
                (By.CSS_SELECTOR, "button.jobs-apply-button"),
                (By.XPATH, "//button[contains(.,'Easy Apply')]"),
                (By.CSS_SELECTOR, "button[aria-label*='Easy Apply']"),
            ], timeout=5)
            if not apply_btn:
                logger.warning("Easy Apply button not found — may not support Easy Apply")
                return False
            safe_click(self.driver, apply_btn)
            random_sleep(2, 3)

            # Step through the application form
            max_steps = 10
            for step in range(max_steps):
                random_sleep(1, 2)

                # Check for Submit button (final step)
                submit_btn = find_element_safe(
                    self.driver, By.XPATH,
                    "//button[.//span[text()='Submit application']]"
                )
                if submit_btn:
                    safe_click(self.driver, submit_btn)
                    random_sleep(2, 3)
                    self.rl.record_action("job_apply", job_url)
                    self.db.save_job("", "", "", job_url, "applied")
                    logger.info("Easy Apply submitted for: %s", job_url)
                    return True

                # Check for Review button
                review_btn = find_element_safe(
                    self.driver, By.XPATH,
                    "//button[.//span[text()='Review']]"
                )
                if review_btn:
                    safe_click(self.driver, review_btn)
                    random_sleep(1, 2)
                    continue

                # Click Next to proceed through steps
                next_btn = try_selectors(self.driver, [
                    (By.XPATH, "//button[.//span[text()='Next']]"),
                    (By.CSS_SELECTOR, "button[aria-label='Continue to next step']"),
                ], timeout=3)
                if next_btn:
                    safe_click(self.driver, next_btn)
                    continue

                # No navigation buttons found — might be stuck
                logger.warning("Easy Apply step %d: no navigation button found", step)
                break

            logger.warning("Easy Apply did not complete for: %s", job_url)
            self.db.log_action("job_apply", job_url, "Incomplete", status="error")
            return False

        except Exception as exc:
            logger.error("Failed Easy Apply for %s: %s", job_url, exc)
            self.db.log_action("job_apply", job_url, str(exc), status="error")
            return False

    # ── Saved / Applied Jobs ─────────────────────────────────────────

    def get_saved_jobs(self) -> List[Dict[str, Any]]:
        """List saved jobs from LinkedIn."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/my-items/saved-jobs/")
        random_sleep(2, 4)

        jobs: List[Dict[str, Any]] = []
        try:
            cards = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".reusable-search__result-container, "
                ".entity-result"
            )
            for card in cards[:30]:
                title_el = find_element_safe(card, By.CSS_SELECTOR,
                                             ".entity-result__title-text a span span")
                company_el = find_element_safe(card, By.CSS_SELECTOR,
                                               ".entity-result__primary-subtitle")
                location_el = find_element_safe(card, By.CSS_SELECTOR,
                                                ".entity-result__secondary-subtitle")
                link_el = find_element_safe(card, By.CSS_SELECTOR,
                                            ".entity-result__title-text a")
                jobs.append({
                    "title": extract_text(title_el),
                    "company": extract_text(company_el),
                    "location": extract_text(location_el),
                    "job_url": extract_attribute(link_el, "href"),
                    "status": "saved",
                })
        except Exception as exc:
            logger.error("Error fetching saved jobs: %s", exc)

        return jobs

    def get_applied_jobs(self) -> List[Dict[str, Any]]:
        """List previously applied jobs."""
        self.rl.wait()
        self.driver.get("https://www.linkedin.com/jobs/tracker/")
        random_sleep(2, 4)

        jobs: List[Dict[str, Any]] = []
        try:
            cards = find_elements_safe(
                self.driver, By.CSS_SELECTOR,
                ".job-card-container, .artdeco-list__item"
            )
            for card in cards[:30]:
                title_el = find_element_safe(card, By.CSS_SELECTOR,
                                             ".job-card-container__link strong, "
                                             "a strong")
                company_el = find_element_safe(card, By.CSS_SELECTOR,
                                               ".job-card-container__primary-description, "
                                               ".artdeco-entity-lockup__subtitle")
                link_el = find_element_safe(card, By.CSS_SELECTOR, "a")
                jobs.append({
                    "title": extract_text(title_el),
                    "company": extract_text(company_el),
                    "job_url": extract_attribute(link_el, "href"),
                    "status": "applied",
                })
        except Exception as exc:
            logger.error("Error fetching applied jobs: %s", exc)

        return jobs
