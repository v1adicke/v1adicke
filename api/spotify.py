"""Draws the Spotify window at the moment somebody asks for it. Vercel serves this file as /api/spotify.

The drawing is build.py's, so the window looks like the other cards. Spotify is asked at most once
in 5 seconds and Vercel keeps an answer for 5, so a new track shows within about 10 seconds and a
busy profile still does not wear Spotify out.

The keys come from SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET and SPOTIFY_REFRESH_TOKEN, which
tools/spotify-connect.sh saves to Vercel. Without them the window says that Spotify is not connected.

To look at it here: python3 api/spotify.py, then open http://127.0.0.1:8975/api/spotify?theme=dark
"""

import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402

KEYS = ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN")
FRESH = 5     # seconds one answer from Spotify is good for
SPARE = 300   # seconds the last good answer stands in while Spotify does not answer
BUDGET = 3.5  # seconds Spotify gets for all its answers together
LIMIT = 4     # seconds a visitor waits for Spotify at the most
OFFLINE = {"state": "offline"}

# Lives as long as this copy of the function does. A new copy starts empty and asks Spotify again.
# "last" is what the latest try brought, None when it brought nothing. "good" is the last real music.
# "asking" is the thread that is out asking, and "heard" is where it leaves Spotify's answer.
LOCK = threading.Lock()
MEMORY = {"next": 0.0, "last": None, "good": None, "good_at": 0.0, "token": None, "token_until": 0.0,
          "asking": None, "heard": None}


def sign_in(client, secret, refresh, timeout):
    """The access token, fetched again only when the one in memory is about to run out."""
    if MEMORY["token"] is None or time.monotonic() >= MEMORY["token_until"]:
        MEMORY["token"], life = build.spotify_token(client, secret, refresh, timeout)
        MEMORY["token_until"] = time.monotonic() + life - 60
    return MEMORY["token"]


def ask(keys):
    """Spotify's answer, or None when there is none in time.

    One question is out at a time. While it is, nobody asks again, and an answer that comes late
    is taken on the next try. So a "come back later" is not lost and two tries never swap tokens.
    """
    if MEMORY["heard"] is None or not (MEMORY["heard"] or MEMORY["asking"].is_alive()):
        heard = MEMORY["heard"] = []

        def work():
            try:
                answer = build.listening(*keys, budget=BUDGET, sign_in=sign_in)
            except Exception as error:  # an answer cut short, or of a shape nobody expected, is no answer
                print(f"Spotify could not be read: {type(error).__name__}", file=sys.stderr)
            else:
                if answer:
                    heard.append(answer)

        MEMORY["asking"] = threading.Thread(target=work, name="spotify", daemon=True)
        MEMORY["asking"].start()
    # A timeout bounds each wait on the network but not a reply that trickles in, so the waiting is bounded here.
    MEMORY["asking"].join(LIMIT)
    return MEMORY["heard"].pop() if MEMORY["heard"] else None


def music():
    """What to draw, and whether Spotify said it just now. If not, it is a stand-in."""
    keys = [os.environ.get(name) for name in KEYS]
    if not all(keys):
        return OFFLINE, False
    with LOCK:
        if time.monotonic() >= MEMORY["next"]:
            answer, wait = ask(keys), FRESH
            heard = f" (the player said: {answer['heard']})" if answer and answer.get("heard") else ""
            print(f"Asked Spotify: {answer['state'] if answer else 'no answer'}{heard}")
            if answer and answer["state"] == "busy":
                answer, wait = None, max(FRESH, answer["wait"])
            if answer and answer["state"] == "offline":
                # The keys were turned down. The next try signs in from scratch, and the music got with them goes.
                MEMORY["token"] = MEMORY["good"] = None
            elif answer:
                MEMORY["good"], MEMORY["good_at"] = answer, time.monotonic()
            MEMORY["last"], MEMORY["next"] = answer, time.monotonic() + wait
        if MEMORY["last"]:
            return MEMORY["last"], MEMORY["last"]["state"] != "offline"
        kept = MEMORY["good"] and time.monotonic() - MEMORY["good_at"] < SPARE
        return (MEMORY["good"] if kept else OFFLINE), False


class handler(BaseHTTPRequestHandler):
    """Answers with the window as an SVG, whatever happens on the way."""

    def do_GET(self):
        theme = parse_qs(urlsplit(self.path).query).get("theme", [""])[-1]
        theme = theme if theme in build.THEMES else "light"
        try:
            answer, live = music()
            picture = build.spotify_window(theme, answer)
        except Exception as error:  # a broken image on the profile is worse than a plain window
            print(f"The window could not be drawn: {type(error).__name__}", file=sys.stderr)
            live, picture = False, build.spotify_window(theme, OFFLINE)
        body = picture.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        # GitHub's image proxy and browsers ask again every time. Vercel keeps the answer for a while.
        self.send_header("Cache-Control", "public, max-age=0, must-revalidate")
        self.send_header("Vercel-CDN-Cache-Control", f"public, s-maxage={5 if live else 10}")
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(body)

    do_HEAD = do_GET


if __name__ == "__main__":
    print("http://127.0.0.1:8975/api/spotify?theme=dark")
    HTTPServer(("127.0.0.1", 8975), handler).serve_forever()
