#!/usr/bin/env python3
"""Make an iOS configuration profile that switches the whole iPhone to an ad-blocking
DNS-over-HTTPS server. No app, no Xcode, no developer account needed.

    python3 tools/make_dns_profile.py                       # AdGuard DNS (default)
    python3 tools/make_dns_profile.py https://dns.nextdns.io/abc123 "NextDNS"

Output: dist/AdShield-DNS.mobileconfig

Install: send the file to the iPhone (AirDrop, Mail, or a download), open it, then
Settings > General > VPN & Device Management > Downloaded Profile > Install.
iOS says "Not Signed" because we don't have a signing certificate. That is expected.
To remove it later: Settings > General > VPN & Device Management > the profile > Remove.
"""
import plistlib
import sys
import uuid
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_URL = "https://dns.adguard-dns.com/dns-query"
DEFAULT_NAME = "AdGuard DNS"
# Bootstrap IPs for AdGuard DNS (only used to look up the server's address).
DEFAULT_IPS = ["94.140.14.14", "94.140.15.15", "2a10:50c0::ad1:ff", "2a10:50c0::ad2:ff"]


def build(url: str, name: str, ips: list) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        sys.exit("The DNS-over-HTTPS address must start with https://")

    dns_settings = {"DNSProtocol": "HTTPS", "ServerURL": url}
    if ips:
        dns_settings["ServerAddresses"] = ips

    payload = {
        "DNSSettings": dns_settings,
        "PayloadType": "com.apple.dnsSettings.managed",
        "PayloadIdentifier": "com.example.adshield.dns.payload",
        "PayloadUUID": str(uuid.uuid4()).upper(),
        "PayloadVersion": 1,
        "PayloadDisplayName": f"AdShield DNS ({name})",
        "PayloadDescription": "Sends DNS lookups through an ad-blocking resolver.",
        "ProhibitDisablement": False,  # the user can always switch it off
    }
    profile = {
        "PayloadContent": [payload],
        "PayloadType": "Configuration",
        "PayloadIdentifier": "com.example.adshield.dns",
        "PayloadUUID": str(uuid.uuid4()).upper(),
        "PayloadVersion": 1,
        "PayloadDisplayName": f"AdShield DNS ({name})",
        "PayloadDescription": "System-wide ad and tracker blocking via encrypted DNS.",
        "PayloadOrganization": "AdShield",
        "PayloadRemovalDisallowed": False,
    }
    return plistlib.dumps(profile, fmt=plistlib.FMT_XML)


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    name = sys.argv[2] if len(sys.argv) > 2 else (DEFAULT_NAME if url == DEFAULT_URL else urlparse(url).netloc)
    ips = DEFAULT_IPS if url == DEFAULT_URL else []
    out = Path(__file__).resolve().parent.parent / "dist" / "AdShield-DNS.mobileconfig"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(build(url, name, ips))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
