#!/usr/bin/env python3
"""One-time OAuth for the YouTube uploader. Env: YT_CLIENT_ID, YT_CLIENT_SECRET (never in files).
  yt_oauth.py url [REDIRECT]        -> consent link (offline + consent; upload + readonly + analytics)
  yt_oauth.py exchange CODE_OR_URL [REDIRECT] -> prints refresh_token (to stdout only)"""
import os, sys, json, urllib.parse, urllib.request
# v3 (24/12/2026): + readonly (stats, scout) + analytics (audience retention curve). Needs one new consent, then a new YT_REFRESH_TOKEN.
SCOPE = " ".join("https://www.googleapis.com/auth/" + s for s in ("youtube.upload", "youtube.readonly", "yt-analytics.readonly"))
red = sys.argv[3] if sys.argv[1] == "exchange" and len(sys.argv) > 3 else (sys.argv[2] if sys.argv[1] == "url" and len(sys.argv) > 2 else "http://localhost")
if sys.argv[1] == "url":
    print("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"], "redirect_uri": red, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent select_account"}))
else:
    c = sys.argv[2]
    if c.startswith("http"):
        c = urllib.parse.parse_qs(urllib.parse.urlparse(c).query)["code"][0]
    d = urllib.parse.urlencode({"code": c, "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
                                "redirect_uri": red, "grant_type": "authorization_code"}).encode()
    try:
        r = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", d, timeout=60))
    except urllib.error.HTTPError as e:
        sys.exit(e.read().decode())
    print(json.dumps({k: r.get(k) for k in ("refresh_token", "scope", "expires_in", "refresh_token_expires_in")}))
