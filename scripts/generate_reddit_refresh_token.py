#!/usr/bin/env python3
from __future__ import annotations

import argparse
import secrets
import sys
from urllib.parse import urlencode

import requests


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a Reddit OAuth permanent refresh token for read-only scouting")
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--client-secret", required=True)
    parser.add_argument("--redirect-uri", default="http://localhost:8080")
    parser.add_argument("--scope", default="read")
    parser.add_argument("--user-agent", required=True, help="Unique Reddit User-Agent")
    args = parser.parse_args()

    state = secrets.token_urlsafe(16)
    params = {
        "client_id": args.client_id,
        "response_type": "code",
        "state": state,
        "redirect_uri": args.redirect_uri,
        "duration": "permanent",
        "scope": args.scope,
    }
    print("Open this URL in your browser and approve the app:\n")
    print("https://www.reddit.com/api/v1/authorize?" + urlencode(params))
    print("\nAfter redirect, copy the `code` query parameter from the redirected URL.")
    code = input("code: ").strip()
    if not code:
        print("Empty code", file=sys.stderr)
        return 2

    resp = requests.post(
        "https://www.reddit.com/api/v1/access_token",
        auth=(args.client_id, args.client_secret),
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": args.redirect_uri},
        headers={"User-Agent": args.user_agent},
        timeout=20,
    )
    if resp.status_code != 200:
        print(f"Token exchange failed: {resp.status_code} {resp.text}", file=sys.stderr)
        return 2
    payload = resp.json()
    refresh_token = payload.get("refresh_token")
    if not refresh_token:
        print(f"No refresh_token returned. Make sure duration=permanent and app settings match redirect URI. Response: {payload}", file=sys.stderr)
        return 2
    print("\nAdd this to .env:")
    print(f"REDDIT_REFRESH_TOKEN={refresh_token}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
