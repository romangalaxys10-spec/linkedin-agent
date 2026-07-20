"""Anti-detection rate limiter with humanised delays."""

import time
import random
import logging
from typing import Dict, Optional

from linkedin_agent.config import Config
from linkedin_agent.database import Database

logger = logging.getLogger(__name__)


class RateLimiter:
    """Token-bucket style rate limiter with gaussian-distributed delays."""

    def __init__(self, config: Config, db: Database) -> None:
        self.config = config
        self.db = db

    # ── Delays ───────────────────────────────────────────────────────

    def humanize_delay(self, base_delay: Optional[float] = None) -> float:
        """Return a human-like delay using a gaussian distribution.

        The delay is centred between the configured min and max, with a
        standard deviation of ~25 % of the range so most values cluster
        near the middle but still vary naturally.
        """
        lo, hi = self.config.delay_range
        if base_delay is not None:
            centre = base_delay
        else:
            centre = (lo + hi) / 2.0
        stddev = (hi - lo) / 4.0
        delay = random.gauss(centre, stddev)
        # Clamp to a sane range
        delay = max(lo * 0.5, min(delay, hi * 1.5))
        return round(delay, 2)

    def wait(self, base_delay: Optional[float] = None) -> float:
        """Sleep for a humanised duration and return the actual delay."""
        delay = self.humanize_delay(base_delay)
        logger.debug("Rate limiter sleeping for %.2fs", delay)
        time.sleep(delay)
        return delay

    # ── Limit Checking ───────────────────────────────────────────────

    def can_perform(self, action_type: str) -> bool:
        """Check whether the daily limit for *action_type* has been reached."""
        limit = self.config.rate_limits.get(action_type)
        if limit is None:
            # Unknown action type — allow by default
            return True
        used = self.db.get_actions_today(action_type)
        allowed = used < limit
        if not allowed:
            logger.warning(
                "Daily limit reached for '%s': %d / %d", action_type, used, limit
            )
        return allowed

    def record_action(self, action_type: str, target: str = "",
                      details: str = "") -> None:
        """Record that an action was performed (delegates to DB)."""
        self.db.log_action(action_type, target, details, status="success")

    # ── Remaining Queries ────────────────────────────────────────────

    def get_remaining(self, action_type: str) -> int:
        """Return how many more actions of this type are allowed today."""
        limit = self.config.rate_limits.get(action_type, 999)
        used = self.db.get_actions_today(action_type)
        return max(0, limit - used)

    def get_all_remaining(self) -> Dict[str, Dict[str, int]]:
        """Return remaining counts for every configured action type."""
        result: Dict[str, Dict[str, int]] = {}
        for action_type, limit in self.config.rate_limits.items():
            used = self.db.get_actions_today(action_type)
            result[action_type] = {
                "limit": limit,
                "used": used,
                "remaining": max(0, limit - used),
            }
        return result
