"""SSRF validation helpers for the Document MCP server."""
import ipaddress
import socket
from urllib.parse import urlparse


def validate_url_ssrf(url: str) -> bool:
    """Validate that a URL uses HTTP(S) and resolves to a public IP address."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False

        hostname = parsed.hostname
        if not hostname:
            return False

        # Reject obvious internal hostnames before DNS lookup
        lowered = hostname.lower()
        if lowered == "localhost" or lowered.endswith((".local", ".internal")):
            return False

        addr_infos = socket.getaddrinfo(hostname, None)
        if not addr_infos:
            return False

        for info in addr_infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                return False

        return True
    except Exception:
        return False
