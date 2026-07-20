"""Quick launcher for the LinkedIn Agent Dashboard."""

import uvicorn
import webbrowser
import threading
import time
import sys
import os

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def open_browser():
    """Open the dashboard in the default browser after a brief delay."""
    time.sleep(2)
    webbrowser.open("http://localhost:8000")


if __name__ == "__main__":
    print("╔══════════════════════════════════════════╗")
    print("║   LinkedIn Agent — Command Center        ║")
    print("║   Dashboard: http://localhost:8000        ║")
    print("╚══════════════════════════════════════════╝")
    print()
    print("Starting server...")

    threading.Thread(target=open_browser, daemon=True).start()

    uvicorn.run(
        "dashboard.app:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )
