"""LinkedIn Agent — Command Line Interface."""

import sys
import json
import click

from linkedin_agent.agent import LinkedInAgent


def get_agent() -> LinkedInAgent:
    """Instantiate and start the agent."""
    agent = LinkedInAgent("config.json")
    agent.start()
    return agent


def print_dict(data: dict, indent: int = 0) -> None:
    """Pretty-print a dict with colour."""
    prefix = "  " * indent
    for key, val in data.items():
        if isinstance(val, dict):
            click.echo(f"{prefix}{click.style(key, fg='cyan')}: ")
            print_dict(val, indent + 1)
        elif isinstance(val, list):
            click.echo(f"{prefix}{click.style(key, fg='cyan')}: [{len(val)} items]")
            for i, item in enumerate(val[:5]):
                if isinstance(item, dict):
                    click.echo(f"{prefix}  [{i}]")
                    print_dict(item, indent + 2)
                else:
                    click.echo(f"{prefix}  - {item}")
        else:
            click.echo(f"{prefix}{click.style(key, fg='cyan')}: {val}")


def print_results(results: list, fields: list = None) -> None:
    """Print a list of dicts as formatted results."""
    if not results:
        click.echo(click.style("  No results found.", fg="yellow"))
        return
    for i, item in enumerate(results, 1):
        click.echo(click.style(f"\n  [{i}]", fg="cyan", bold=True))
        if fields:
            for f in fields:
                val = item.get(f, "—")
                click.echo(f"    {click.style(f, fg='blue')}: {val}")
        else:
            print_dict(item, indent=2)


# ── CLI Groups ───────────────────────────────────────────────────────

@click.group()
def cli():
    """LinkedIn Agent — Full control from the command line."""
    pass


# ── Status ───────────────────────────────────────────────────────────

@cli.command()
def status():
    """Show agent status and daily stats."""
    agent = get_agent()
    try:
        data = agent.get_status()
        click.echo(click.style("\n═══ LinkedIn Agent Status ═══", fg="cyan", bold=True))
        click.echo(f"  Running: {click.style(str(data['is_running']), fg='green' if data['is_running'] else 'red')}")
        if data.get("stats"):
            click.echo(f"  Actions today: {data['stats'].get('today_actions', 0)}")
            click.echo(f"  Total connections: {data['stats'].get('total_connections', 0)}")
            click.echo(f"  Total messages: {data['stats'].get('total_messages', 0)}")
    finally:
        agent.stop()


# ── Profile ──────────────────────────────────────────────────────────

@cli.group()
def profile():
    """Profile viewing and editing."""
    pass


@profile.command("view")
@click.argument("url")
def profile_view(url):
    """View a LinkedIn profile."""
    agent = get_agent()
    try:
        data = agent.profile.view_profile(url)
        click.echo(click.style(f"\n═══ Profile: {data.get('name', '—')} ═══", fg="cyan", bold=True))
        print_dict(data, indent=1)
    finally:
        agent.stop()


@profile.command("me")
def profile_me():
    """View your own profile."""
    agent = get_agent()
    try:
        data = agent.profile.get_my_profile()
        click.echo(click.style(f"\n═══ My Profile ═══", fg="cyan", bold=True))
        print_dict(data, indent=1)
    finally:
        agent.stop()


# ── Network ──────────────────────────────────────────────────────────

@cli.group()
def network():
    """Connection management."""
    pass


@network.command("connect")
@click.argument("url")
@click.option("--note", "-n", default="", help="Connection request note")
def network_connect(url, note):
    """Send a connection request."""
    agent = get_agent()
    try:
        ok = agent.network.send_connection(url, note)
        if ok:
            click.echo(click.style("✓ Connection request sent!", fg="green"))
        else:
            click.echo(click.style("✗ Failed to send connection request", fg="red"))
    finally:
        agent.stop()


@network.command("accept")
@click.option("--limit", "-l", default=0, help="Max invitations to accept (0=all)")
def network_accept(limit):
    """Accept pending connection invitations."""
    agent = get_agent()
    try:
        accepted = agent.network.accept_connections(limit)
        click.echo(click.style(f"✓ Accepted {len(accepted)} connections:", fg="green"))
        for name in accepted:
            click.echo(f"  • {name}")
    finally:
        agent.stop()


@network.command("pending")
def network_pending():
    """List pending invitations."""
    agent = get_agent()
    try:
        invitations = agent.network.get_pending_invitations()
        click.echo(click.style("\n═══ Pending Invitations ═══", fg="cyan", bold=True))
        print_results(invitations, ["name", "headline"])
    finally:
        agent.stop()


@network.command("sent")
def network_sent():
    """List sent invitations."""
    agent = get_agent()
    try:
        invitations = agent.network.get_sent_invitations()
        click.echo(click.style("\n═══ Sent Invitations ═══", fg="cyan", bold=True))
        print_results(invitations, ["name", "headline"])
    finally:
        agent.stop()


# ── Messages ─────────────────────────────────────────────────────────

@cli.group()
def message():
    """Messaging."""
    pass


@message.command("send")
@click.argument("profile_url")
@click.argument("text")
def message_send(profile_url, text):
    """Send a message to a profile."""
    agent = get_agent()
    try:
        ok = agent.messaging.send_message(profile_url, text)
        if ok:
            click.echo(click.style("✓ Message sent!", fg="green"))
        else:
            click.echo(click.style("✗ Failed to send message", fg="red"))
    finally:
        agent.stop()


@message.command("list")
def message_list():
    """List recent conversations."""
    agent = get_agent()
    try:
        convos = agent.messaging.get_conversations()
        click.echo(click.style("\n═══ Recent Conversations ═══", fg="cyan", bold=True))
        print_results(convos, ["contact_name", "last_message_preview", "timestamp"])
    finally:
        agent.stop()


@message.command("read")
@click.argument("contact")
def message_read(contact):
    """Read a conversation by contact name."""
    agent = get_agent()
    try:
        messages = agent.messaging.read_conversation(contact)
        click.echo(click.style(f"\n═══ Conversation with {contact} ═══", fg="cyan", bold=True))
        for msg in messages:
            sender = msg.get("sender", "?")
            text = msg.get("text", "")
            click.echo(f"  {click.style(sender, fg='blue')}: {text}")
    finally:
        agent.stop()


# ── Content ──────────────────────────────────────────────────────────

@cli.group()
def content():
    """Post creation and interaction."""
    pass


@content.command("post")
@click.argument("text")
@click.option("--image", default=None, help="Path to image file")
def content_post(text, image):
    """Create a new post."""
    agent = get_agent()
    try:
        ok = agent.content.create_post(text, image)
        if ok:
            click.echo(click.style("✓ Post published!", fg="green"))
        else:
            click.echo(click.style("✗ Failed to create post", fg="red"))
    finally:
        agent.stop()


@content.command("like")
@click.argument("url")
def content_like(url):
    """Like a post."""
    agent = get_agent()
    try:
        ok = agent.content.like_post(url)
        if ok:
            click.echo(click.style("✓ Post liked!", fg="green"))
    finally:
        agent.stop()


@content.command("comment")
@click.argument("url")
@click.argument("text")
def content_comment(url, text):
    """Comment on a post."""
    agent = get_agent()
    try:
        ok = agent.content.comment_on_post(url, text)
        if ok:
            click.echo(click.style("✓ Comment posted!", fg="green"))
    finally:
        agent.stop()


# ── Search ───────────────────────────────────────────────────────────

@cli.group()
def search():
    """Search LinkedIn."""
    pass


@search.command("people")
@click.argument("query")
@click.option("--location", default=None)
def search_people(query, location):
    """Search for people."""
    agent = get_agent()
    try:
        filters = {}
        if location:
            filters["location"] = location
        results = agent.search.search_people(query, filters or None)
        click.echo(click.style(f"\n═══ People Search: '{query}' ({len(results)} results) ═══", fg="cyan", bold=True))
        print_results(results, ["name", "headline", "location", "connection_degree"])
    finally:
        agent.stop()


@search.command("companies")
@click.argument("query")
def search_companies(query):
    """Search for companies."""
    agent = get_agent()
    try:
        results = agent.search.search_companies(query)
        click.echo(click.style(f"\n═══ Company Search: '{query}' ({len(results)} results) ═══", fg="cyan", bold=True))
        print_results(results, ["name", "industry", "followers"])
    finally:
        agent.stop()


@search.command("jobs")
@click.argument("query")
@click.option("--location", default=None)
def search_jobs_cmd(query, location):
    """Search for jobs."""
    agent = get_agent()
    try:
        results = agent.search.search_jobs(query)
        click.echo(click.style(f"\n═══ Job Search: '{query}' ({len(results)} results) ═══", fg="cyan", bold=True))
        print_results(results, ["title", "company", "location"])
    finally:
        agent.stop()


# ── Jobs ─────────────────────────────────────────────────────────────

@cli.group()
def jobs():
    """Job management."""
    pass


@jobs.command("search")
@click.argument("query")
@click.option("--location", default="", help="Location filter")
def jobs_search(query, location):
    """Search for jobs."""
    agent = get_agent()
    try:
        results = agent.jobs.search_jobs(query, location)
        click.echo(click.style(f"\n═══ Job Search ({len(results)} results) ═══", fg="cyan", bold=True))
        print_results(results, ["title", "company", "location", "posted_time"])
    finally:
        agent.stop()


@jobs.command("details")
@click.argument("url")
def jobs_details(url):
    """View job details."""
    agent = get_agent()
    try:
        data = agent.jobs.get_job_details(url)
        click.echo(click.style(f"\n═══ Job: {data.get('title', '—')} ═══", fg="cyan", bold=True))
        print_dict(data, indent=1)
    finally:
        agent.stop()


@jobs.command("save")
@click.argument("url")
def jobs_save(url):
    """Save a job."""
    agent = get_agent()
    try:
        ok = agent.jobs.save_job(url)
        if ok:
            click.echo(click.style("✓ Job saved!", fg="green"))
    finally:
        agent.stop()


@jobs.command("apply")
@click.argument("url")
def jobs_apply(url):
    """Submit Easy Apply for a job."""
    agent = get_agent()
    try:
        ok = agent.jobs.apply_easy_apply(url)
        if ok:
            click.echo(click.style("✓ Application submitted!", fg="green"))
        else:
            click.echo(click.style("✗ Application not completed", fg="red"))
    finally:
        agent.stop()


@jobs.command("saved")
def jobs_saved():
    """List saved jobs."""
    agent = get_agent()
    try:
        results = agent.jobs.get_saved_jobs()
        click.echo(click.style(f"\n═══ Saved Jobs ({len(results)}) ═══", fg="cyan", bold=True))
        print_results(results, ["title", "company", "location"])
    finally:
        agent.stop()


# ── Feed ─────────────────────────────────────────────────────────────

@cli.group()
def feed():
    """Feed interaction."""
    pass


@feed.command("view")
@click.option("--count", "-c", default=10, help="Number of posts to load")
def feed_view(count):
    """View feed posts."""
    agent = get_agent()
    try:
        posts = agent.feed.get_feed_posts(count)
        click.echo(click.style(f"\n═══ Feed ({len(posts)} posts) ═══", fg="cyan", bold=True))
        print_results(posts, ["author", "text", "likes_count", "comments_count"])
    finally:
        agent.stop()


@feed.command("scroll")
@click.option("--count", "-c", default=5, help="Number of scrolls")
def feed_scroll(count):
    """Scroll the feed."""
    agent = get_agent()
    try:
        agent.feed.scroll_feed(count)
        click.echo(click.style(f"✓ Scrolled feed {count} times", fg="green"))
    finally:
        agent.stop()


# ── Notifications ────────────────────────────────────────────────────

@cli.group()
def notifications():
    """Notification management."""
    pass


@notifications.command("list")
@click.option("--count", "-c", default=20)
def notifications_list(count):
    """List recent notifications."""
    agent = get_agent()
    try:
        notifs = agent.notifications.get_notifications(count)
        click.echo(click.style(f"\n═══ Notifications ({len(notifs)}) ═══", fg="cyan", bold=True))
        print_results(notifs, ["text", "type", "timestamp"])
    finally:
        agent.stop()


@notifications.command("unread")
def notifications_unread():
    """Show unread notification count."""
    agent = get_agent()
    try:
        count = agent.notifications.get_unread_count()
        click.echo(f"  Unread notifications: {click.style(str(count), fg='cyan', bold=True)}")
    finally:
        agent.stop()


# ── Campaigns ────────────────────────────────────────────────────────

@cli.group()
def campaign():
    """Automation campaign management."""
    pass


@campaign.command("types")
def campaign_types():
    """List available campaign types."""
    from linkedin_agent.modules.campaign import CampaignEngine
    types = CampaignEngine.get_campaign_types()
    click.echo(click.style("\n═══ Campaign Types ═══", fg="cyan", bold=True))
    for t in types:
        click.echo(f"\n  {click.style(t['id'], fg='green', bold=True)} — {t['name']}")
        click.echo(f"    {t['description']}")
        if t.get("config_fields"):
            click.echo(f"    Config: {', '.join(f['key'] for f in t['config_fields'])}")


@campaign.command("create")
@click.argument("name")
@click.argument("campaign_type")
@click.option("--config", "-c", default="{}", help="JSON config string")
def campaign_create(name, campaign_type, config):
    """Create a new campaign. Config is a JSON string, e.g. '{"search_query":"python dev"}'"""
    agent = get_agent()
    try:
        cfg = json.loads(config)
        c = agent.campaigns.create_campaign(name, campaign_type, cfg)
        click.echo(click.style(f"✓ Campaign '{c.name}' created ({c.campaign_type})", fg="green"))
    except json.JSONDecodeError:
        click.echo(click.style("✗ Invalid JSON config", fg="red"))
    finally:
        agent.stop()


@campaign.command("list")
def campaign_list():
    """List all campaigns."""
    agent = get_agent()
    try:
        campaigns = agent.campaigns.list_campaigns()
        click.echo(click.style(f"\n═══ Campaigns ({len(campaigns)}) ═══", fg="cyan", bold=True))
        for c in campaigns:
            status_color = {"running": "yellow", "completed": "green", "idle": "white"}.get(c["status"], "white")
            click.echo(f"\n  {click.style(c['name'], bold=True)} [{click.style(c['status'], fg=status_color)}]")
            click.echo(f"    Type: {c['type']}")
            click.echo(f"    Steps: {c['results']['steps_completed']} | Errors: {c['results']['errors']}")
            if c["results"]["details"]:
                for d in c["results"]["details"][-5:]:
                    click.echo(f"    · {d}")
    finally:
        agent.stop()


@campaign.command("run")
@click.argument("name")
@click.option("--sync", is_flag=True, help="Run synchronously (wait for completion)")
def campaign_run(name, sync):
    """Run a campaign by name."""
    agent = get_agent()
    try:
        if sync:
            click.echo(click.style(f"Running campaign '{name}' (sync)...", fg="cyan"))
            result = agent.campaigns.run_campaign(name)
            click.echo(click.style(f"\n═══ Campaign Result ═══", fg="cyan", bold=True))
            print_dict(result, indent=1)
        else:
            ok = agent.campaigns.run_campaign_async(name)
            if ok:
                click.echo(click.style(f"✓ Campaign '{name}' started in background", fg="green"))
            else:
                click.echo(click.style("✗ Campaign not found or already running", fg="red"))
    finally:
        agent.stop()


@campaign.command("stop")
def campaign_stop():
    """Stop the currently running campaign."""
    agent = get_agent()
    try:
        agent.campaigns.stop_running()
        click.echo(click.style("✓ Stop signal sent", fg="green"))
    finally:
        agent.stop()


@campaign.command("delete")
@click.argument("name")
def campaign_delete(name):
    """Delete a campaign by name."""
    agent = get_agent()
    try:
        ok = agent.campaigns.delete_campaign(name)
        if ok:
            click.echo(click.style(f"✓ Campaign '{name}' deleted", fg="green"))
        else:
            click.echo(click.style(f"✗ Campaign '{name}' not found", fg="red"))
    finally:
        agent.stop()


# ── Dashboard Launcher ──────────────────────────────────────────────

@cli.command()
def dashboard():
    """Launch the web dashboard."""
    import uvicorn
    import webbrowser
    import threading
    import time

    def open_browser():
        time.sleep(2)
        webbrowser.open("http://localhost:8000")

    click.echo(click.style("Starting LinkedIn Agent Dashboard...", fg="cyan"))
    click.echo("Opening http://localhost:8000")
    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run("dashboard.app:app", host="0.0.0.0", port=8000, reload=False)


# ── Entry Point ──────────────────────────────────────────────────────

if __name__ == "__main__":
    cli()
