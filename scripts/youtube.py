#!/usr/bin/env python3
"""YouTube Shorts uploader (YouTube Data API v3). Secrets (env only): YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN.
NOTE: until Google's API audit passes, uploads from this project are locked to PRIVATE by YouTube.
Usage: youtube.py upload ITEM_ID   (called by publish.py after Instagram/Facebook; never blocks them)"""
import json, os, sys, urllib.request, urllib.parse, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent


def access_token():
    d = urllib.parse.urlencode({"client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
                                "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    return json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", d, timeout=60))["access_token"]


def upload(item):
    tok = access_token(); video = ROOT / item["video"]
    title = (item.get("yt_title") or item["caption"].split("\n")[0])[:88] + " #Shorts"  # yt_title: مسؤول الواجهة (v3)
    desc = item["caption"] + "\n\n#Shorts #صنع_بالذكاء_الاصطناعي"
    kids = item.get("made_for_kids", True)   # kids' stories = True (COPPA); parent-facing (behind the scenes) = False
    privacy = item.get("yt_privacy", "public")
    meta = {"snippet": {"title": title, "description": desc, "categoryId": "1", "defaultLanguage": "ar",
                        "tags": ["بطل حكايتي", "قصص أطفال", "حواديت"]},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": kids, "containsSyntheticMedia": True}}
    req = urllib.request.Request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                                 data=json.dumps(meta).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                                          "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(video.stat().st_size)})
    loc = urllib.request.urlopen(req, timeout=60).headers["Location"]
    put = urllib.request.Request(loc, data=video.read_bytes(), method="PUT", headers={"Content-Type": "video/mp4"})
    vid = json.load(urllib.request.urlopen(put, timeout=900))
    yid = vid["id"]; status = vid.get("status", {}).get("privacyStatus")
    cov = item.get("cover_youtube")
    if cov and (ROOT / cov).exists():  # needs a phone-verified channel; failure is non-fatal
        try:
            t = urllib.request.Request(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={yid}",
                                       data=(ROOT / cov).read_bytes(), method="POST",
                                       headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"})
            urllib.request.urlopen(t, timeout=120)
        except Exception as e:
            print("thumbnail failed:", e)
    return yid, f"https://youtube.com/shorts/{yid}", status


if __name__ == "__main__":
    # test: youtube.py test r02  -> uploads UNLISTED; if YouTube returns "private" the project is locked (needs audit)
    q = json.loads((ROOT / "queue.json").read_text("utf-8"))
    item = dict([i for i in q if i["id"] == sys.argv[2]][0])
    if sys.argv[1] == "test":
        item["yt_privacy"] = "unlisted"
    yid, link, st = upload(item)
    print(json.dumps({"id": yid, "link": link, "privacyStatus": st, "locked": st == "private"}))
