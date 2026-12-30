"""Download a scheduled feed from the merchant's web address.

The address comes from a user, so it must not reach our own network: only https, only public IP
addresses, no redirects, and a size limit.
"""
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings


class FeedSourceError(Exception):
    pass


def check_address(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.port not in (None, 443):
        raise FeedSourceError("Use a normal https address")
    try:
        found = {i[4][0] for i in socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise FeedSourceError("The address could not be found") from exc
    if any(not ipaddress.ip_address(ip).is_global for ip in found):
        raise FeedSourceError("The address is not public")


def download(url: str) -> tuple[str, bytes]:
    """Returns a file name and the content."""
    check_address(url)
    limit = get_settings().max_upload_mb * 1024 * 1024
    try:
        with httpx.stream("GET", url, timeout=20, follow_redirects=False) as response:
            if response.status_code != 200:
                raise FeedSourceError(f"The address answered with status {response.status_code}")
            content = b""
            for chunk in response.iter_bytes():
                content += chunk
                if len(content) > limit:
                    raise FeedSourceError("The file is too large")
    except httpx.HTTPError as exc:
        raise FeedSourceError("The address could not be reached") from exc
    return urlsplit(url).path.rsplit("/", 1)[-1] or "feed.csv", content
