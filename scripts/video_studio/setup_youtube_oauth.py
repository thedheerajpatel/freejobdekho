#!/usr/bin/env python3
"""
One-time YouTube Data API v3 OAuth 2.0 Refresh Token helper for FreeJobDekho.
Exchanges an OAuth authorization code (or prints the consent URL) and saves
YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN to GitHub Secrets.
"""
import argparse
import json
import subprocess
import urllib.parse
import urllib.request

REPO = "thedheerajpatel/freejobdekho"
SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--client-id", required=True)
    p.add_argument("--client-secret", required=True)
    p.add_argument("--redirect-uri", default="http://localhost")
    p.add_argument("--code", default="", help="Authorization code from redirect URL (?code=...)")
    args = p.parse_args()

    if not args.code:
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": args.client_id,
            "redirect_uri": args.redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
        })
        print("Open this URL in AntiGem browser, authorize @freejobdekhoin channel, then pass --code '<CODE>':\n")
        print(url)
        return

    body = urllib.parse.urlencode({
        "code": args.code,
        "client_id": args.client_id,
        "client_secret": args.client_secret,
        "redirect_uri": args.redirect_uri,
        "grant_type": "authorization_code",
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=body, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        tok = json.loads(r.read().decode())

    refresh_token = tok.get("refresh_token")
    if not refresh_token:
        raise RuntimeError(f"No refresh_token returned: {tok}")

    for name, val in [
        ("YOUTUBE_CLIENT_ID", args.client_id),
        ("YOUTUBE_CLIENT_SECRET", args.client_secret),
        ("YOUTUBE_REFRESH_TOKEN", refresh_token),
    ]:
        subprocess.run(["gh", "secret", "set", name, "--repo", REPO, "--body", val], check=True)
        print("Saved GitHub Secret:", name)


if __name__ == "__main__":
    main()
