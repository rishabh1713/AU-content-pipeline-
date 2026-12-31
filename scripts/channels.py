"""Connections to LinkedIn and Brevo through their official APIs."""
from __future__ import annotations

import os
from pathlib import Path

import requests
from dotenv import dotenv_values

from common import ROOT
from formats import linkedin_parts, newsletter_email

LINKEDIN = "https://api.linkedin.com/v2"
BREVO = "https://api.brevo.com/v3"
TIMEOUT = (10, 40)


class Retry(Exception):
    """Nothing was sent and trying again later may work."""


class Failed(Exception):
    """Nothing was sent and a person must fix something first."""


class Unknown(Exception):
    """It may have been sent, so trying again could post twice."""


def settings() -> dict:
    path = Path(os.environ.get("CONTENT_ENV", ROOT / ".env"))
    return {key: (value or "").strip() for key, value in dotenv_values(path).items()}


def live(config: dict) -> bool:
    return config.get("PUBLISH_LIVE", "").lower() == "yes"


def missing_brevo(config: dict) -> list[str]:
    return [k for k in ("BREVO_API_KEY", "BREVO_SENDER_EMAIL", "BREVO_LIST_ID") if not config.get(k)]


def route(channel: str, config: dict) -> tuple[str, str]:
    """How this channel would publish now: 'manual', 'dry run' or 'live', and why."""
    if channel in ("medium", "substack"):
        return "manual", f"{channel.capitalize()} has no open publishing API, so you post it and paste the link."
    if channel == "linkedin":
        if not config.get("LINKEDIN_ACCESS_TOKEN"):
            return "manual", "LinkedIn is not connected, so you post it and paste the link."
        target = "your LinkedIn profile"
    else:
        if missing_brevo(config):
            return "manual", "The finished email will be ready here for you to send yourself."
        target = f"Brevo list {config['BREVO_LIST_ID']}"
    if not live(config):
        return "dry run", f"Dry run is on, so nothing will reach {target}. A preview is saved instead."
    return "live", f"This will really be sent to {target}."


def call(method: str, url: str, sends: bool = False, **options) -> requests.Response:
    """Make a request and sort any failure by whether something could have been sent."""
    uncertain = Unknown if sends else Retry
    site = "LinkedIn" if url.startswith(LINKEDIN) else "Brevo"
    try:
        response = requests.request(method, url, timeout=TIMEOUT, allow_redirects=False, **options)
    except requests.ConnectTimeout as error:
        raise Retry(f"Could not reach {site}") from error
    except requests.ConnectionError as error:
        unreachable = any(text in str(error) for text in ("NewConnectionError", "NameResolutionError"))
        raise (Retry if unreachable else uncertain)(f"The connection to {site} failed") from error
    except requests.RequestException as error:
        raise uncertain(f"{site} did not answer in time") from error
    if response.ok and not response.is_redirect:
        return response
    try:
        detail = str(response.json().get("message", ""))[:200]
    except (ValueError, AttributeError):
        detail = ""
    message = f"{site} answered {response.status_code}. {detail}".strip()
    if response.status_code == 429:
        raise Retry(message)
    if response.status_code >= 500:
        raise uncertain(message)
    if response.status_code in (401, 403):
        raise Failed(f"{message} The key may be wrong, expired or missing a permission.")
    if "duplicate" in detail.lower() and sends:
        raise Unknown(message)
    raise Failed(message)


# LinkedIn

def linkedin_headers(config: dict) -> dict:
    return {"Authorization": f"Bearer {config['LINKEDIN_ACCESS_TOKEN']}",
            "X-Restli-Protocol-Version": "2.0.0"}


def linkedin_profile(config: dict) -> dict:
    return call("GET", f"{LINKEDIN}/userinfo", headers=linkedin_headers(config)).json()


def linkedin_payload(body: str, author: str) -> dict:
    post, _ = linkedin_parts(body)
    if len(post) > 3000:
        raise Failed(f"The post has {len(post)} characters; LinkedIn allows 3,000")
    return {"author": author, "lifecycleState": "PUBLISHED",
            "specificContent": {"com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": post}, "shareMediaCategory": "NONE"}},
            "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}}


def send_linkedin(config: dict, title: str, body: str, key: str) -> tuple[str | None, str | None]:
    """Post to the member's profile. Returns the link and a note for the person."""
    author = f"urn:li:person:{linkedin_profile(config)['sub']}"
    response = call("POST", f"{LINKEDIN}/ugcPosts", sends=True, headers=linkedin_headers(config),
                    json=linkedin_payload(body, author))
    post_id = response.headers.get("x-restli-id")
    url = f"https://www.linkedin.com/feed/update/{post_id}/" if post_id else None
    comment = linkedin_parts(body)[1]
    return url, "Posted. Add the first comment with the sources by hand." if comment else None


# Brevo

def brevo(config: dict, method: str, path: str, sends: bool = False, **options) -> requests.Response:
    return call(method, f"{BREVO}/{path}", sends=sends, headers={"api-key": config["BREVO_API_KEY"]},
                **options)


def brevo_list(config: dict) -> dict:
    return brevo(config, "GET", f"contacts/lists/{config['BREVO_LIST_ID']}").json()


def find_campaign(config: dict, key: str) -> dict | None:
    found = brevo(config, "GET", "emailCampaigns", params={"limit": 50, "sort": "desc"}).json()
    return next((c for c in found.get("campaigns") or [] if c["name"] == key), None)


def campaign_stats(config: dict, campaign_id: int) -> dict:
    found = brevo(config, "GET", f"emailCampaigns/{campaign_id}", params={"statistics": "globalStats"})
    return found.json()["statistics"]["globalStats"]


def share_link(campaign: dict | None) -> str | None:
    link = str((campaign or {}).get("shareLink") or "")
    return link if link.startswith("http") else None


def send_newsletter(config: dict, title: str, body: str, key: str) -> tuple[str | None, str | None]:
    """Send one Brevo campaign. The key names it, so a retry finds it and never sends it twice."""
    contacts = brevo_list(config)["uniqueSubscribers"]
    limit = int(config.get("BREVO_MAX_RECIPIENTS") or 10)
    if not 0 < contacts <= limit:
        raise Failed(f"The list has {contacts} contacts; the limit is 1 to {limit}. Nothing was sent.")
    campaign = find_campaign(config, key)
    if campaign and campaign["status"] != "draft":
        if campaign["status"] in ("queued", "in_process", "in_review", "sent", "archive"):
            return share_link(campaign), None
        raise Failed(f"Brevo shows this campaign as {campaign['status']}")
    if campaign:
        campaign_id = campaign["id"]
    else:
        name = config.get("BREVO_SENDER_NAME") or "Agentic Universe (sample)"
        preview, html = newsletter_email(body, name, config["BREVO_SENDER_EMAIL"])
        campaign_id = brevo(config, "POST", "emailCampaigns", json={
            "name": key, "subject": title, "previewText": preview, "htmlContent": html,
            "sender": {"name": name, "email": config["BREVO_SENDER_EMAIL"]},
            "recipients": {"listIds": [int(config["BREVO_LIST_ID"])]}}).json()["id"]
    brevo(config, "POST", f"emailCampaigns/{campaign_id}/sendNow", sends=True)
    return None, None  # Brevo creates the public link later; publish.py fills it in


SENDERS = {"linkedin": send_linkedin, "newsletter": send_newsletter}


def check(config: dict) -> list[tuple[str, bool | None, str]]:
    """Test each connection without sending anything. None means not set up."""
    results = []

    def test(name, ready, action):
        if not ready:
            return results.append((name, None, "Not connected"))
        try:
            results.append((name, True, action()))
        except (Retry, Failed, Unknown, KeyError, ValueError) as error:
            results.append((name, False, str(error)))

    def newsletter():
        found = brevo_list(config)
        return f"List “{found['name']}” with {found['uniqueSubscribers']} contacts"

    test("LinkedIn", config.get("LINKEDIN_ACCESS_TOKEN"),
         lambda: f"Posts as {linkedin_profile(config).get('name', 'your profile')}")
    test("Newsletter", not missing_brevo(config), newsletter)
    return results
