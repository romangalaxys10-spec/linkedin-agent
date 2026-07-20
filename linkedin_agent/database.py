"""SQLite database for action logging, contacts, messages, and analytics."""

import sqlite3
import logging
from datetime import datetime, date
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)


class Database:
    """Manages all persistent storage for the LinkedIn agent."""

    def __init__(self, db_path: str = "linkedin_agent.db") -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
        logger.info("Database initialized at %s", db_path)

    def _create_tables(self) -> None:
        """Create all required tables if they don't exist."""
        cursor = self.conn.cursor()
        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_type TEXT NOT NULL,
                target TEXT DEFAULT '',
                details TEXT DEFAULT '',
                status TEXT DEFAULT 'success',
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                profile_url TEXT DEFAULT '',
                headline TEXT DEFAULT '',
                status TEXT DEFAULT 'sent',
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contact TEXT NOT NULL,
                direction TEXT DEFAULT 'sent',
                content TEXT DEFAULT '',
                conversation_id TEXT DEFAULT '',
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query TEXT NOT NULL,
                search_type TEXT DEFAULT 'people',
                results_count INTEGER DEFAULT 0,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                company TEXT DEFAULT '',
                location TEXT DEFAULT '',
                url TEXT DEFAULT '',
                status TEXT DEFAULT 'viewed',
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_actions_type ON actions(action_type);
            CREATE INDEX IF NOT EXISTS idx_actions_timestamp ON actions(timestamp);
            CREATE INDEX IF NOT EXISTS idx_connections_status ON connections(status);
        """)
        self.conn.commit()

    # ── Action Logging ───────────────────────────────────────────────

    def log_action(self, action_type: str, target: str = "",
                   details: str = "", status: str = "success") -> int:
        """Log an action and return the row ID."""
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO actions (action_type, target, details, status) VALUES (?, ?, ?, ?)",
            (action_type, target, details, status),
        )
        self.conn.commit()
        row_id = cursor.lastrowid
        logger.debug("Logged action: %s -> %s (%s)", action_type, target, status)
        return row_id

    def get_actions_today(self, action_type: Optional[str] = None) -> int:
        """Count actions performed today, optionally filtered by type."""
        today = date.today().isoformat()
        cursor = self.conn.cursor()
        if action_type:
            cursor.execute(
                "SELECT COUNT(*) FROM actions WHERE action_type = ? AND date(timestamp) = ?",
                (action_type, today),
            )
        else:
            cursor.execute(
                "SELECT COUNT(*) FROM actions WHERE date(timestamp) = ?",
                (today,),
            )
        return cursor.fetchone()[0]

    def get_action_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return recent action history."""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM actions ORDER BY timestamp DESC LIMIT ?", (limit,)
        )
        return [dict(row) for row in cursor.fetchall()]

    def get_actions_today_by_type(self) -> Dict[str, int]:
        """Return a breakdown of today's actions by type."""
        today = date.today().isoformat()
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT action_type, COUNT(*) as cnt FROM actions "
            "WHERE date(timestamp) = ? GROUP BY action_type",
            (today,),
        )
        return {row["action_type"]: row["cnt"] for row in cursor.fetchall()}

    # ── Connections ──────────────────────────────────────────────────

    def save_connection(self, name: str, profile_url: str = "",
                        headline: str = "", status: str = "sent") -> int:
        """Insert or update a connection record."""
        cursor = self.conn.cursor()
        # Check if exists
        cursor.execute(
            "SELECT id FROM connections WHERE profile_url = ? AND profile_url != ''",
            (profile_url,),
        )
        existing = cursor.fetchone()
        if existing:
            cursor.execute(
                "UPDATE connections SET name=?, headline=?, status=?, timestamp=CURRENT_TIMESTAMP "
                "WHERE id=?",
                (name, headline, status, existing["id"]),
            )
            self.conn.commit()
            return existing["id"]
        else:
            cursor.execute(
                "INSERT INTO connections (name, profile_url, headline, status) VALUES (?, ?, ?, ?)",
                (name, profile_url, headline, status),
            )
            self.conn.commit()
            return cursor.lastrowid

    def get_connections(self, status: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Return connections, optionally filtered by status."""
        cursor = self.conn.cursor()
        if status:
            cursor.execute(
                "SELECT * FROM connections WHERE status = ? ORDER BY timestamp DESC LIMIT ?",
                (status, limit),
            )
        else:
            cursor.execute(
                "SELECT * FROM connections ORDER BY timestamp DESC LIMIT ?", (limit,)
            )
        return [dict(row) for row in cursor.fetchall()]

    # ── Messages ─────────────────────────────────────────────────────

    def save_message(self, contact: str, direction: str = "sent",
                     content: str = "", conversation_id: str = "") -> int:
        """Insert a message record."""
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO messages (contact, direction, content, conversation_id) "
            "VALUES (?, ?, ?, ?)",
            (contact, direction, content, conversation_id),
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_messages(self, contact: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Return messages, optionally filtered by contact."""
        cursor = self.conn.cursor()
        if contact:
            cursor.execute(
                "SELECT * FROM messages WHERE contact = ? ORDER BY timestamp DESC LIMIT ?",
                (contact, limit),
            )
        else:
            cursor.execute(
                "SELECT * FROM messages ORDER BY timestamp DESC LIMIT ?", (limit,)
            )
        return [dict(row) for row in cursor.fetchall()]

    # ── Searches ─────────────────────────────────────────────────────

    def save_search(self, query: str, search_type: str = "people",
                    results_count: int = 0) -> int:
        """Insert a search record."""
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO searches (query, search_type, results_count) VALUES (?, ?, ?)",
            (query, search_type, results_count),
        )
        self.conn.commit()
        return cursor.lastrowid

    # ── Jobs ─────────────────────────────────────────────────────────

    def save_job(self, title: str, company: str = "", location: str = "",
                 url: str = "", status: str = "viewed") -> int:
        """Insert a job record."""
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO jobs (title, company, location, url, status) VALUES (?, ?, ?, ?, ?)",
            (title, company, location, url, status),
        )
        self.conn.commit()
        return cursor.lastrowid

    def get_jobs(self, status: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Return jobs, optionally filtered by status."""
        cursor = self.conn.cursor()
        if status:
            cursor.execute(
                "SELECT * FROM jobs WHERE status = ? ORDER BY timestamp DESC LIMIT ?",
                (status, limit),
            )
        else:
            cursor.execute(
                "SELECT * FROM jobs ORDER BY timestamp DESC LIMIT ?", (limit,)
            )
        return [dict(row) for row in cursor.fetchall()]

    # ── Stats ────────────────────────────────────────────────────────

    def get_stats(self) -> Dict[str, Any]:
        """Return overall statistics."""
        cursor = self.conn.cursor()
        stats: Dict[str, Any] = {}

        for table in ("actions", "connections", "messages", "searches", "jobs"):
            cursor.execute(f"SELECT COUNT(*) FROM {table}")  # noqa: S608
            stats[f"total_{table}"] = cursor.fetchone()[0]

        stats["today_actions"] = self.get_actions_today()
        stats["today_by_type"] = self.get_actions_today_by_type()
        return stats

    # ── Lifecycle ────────────────────────────────────────────────────

    def close(self) -> None:
        """Close the database connection."""
        if self.conn:
            self.conn.close()
            logger.info("Database connection closed")
