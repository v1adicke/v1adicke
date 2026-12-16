"""Checks the Spotify window that api/spotify.py serves, against a made-up Spotify and with no network.

    python3 -m unittest discover -s tests
    python3 tests/test_spotify.py preview [folder]    every state in both themes, to look at
"""

import base64
import contextlib
import http.client
import io
import json
import os
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api import spotify as card  # noqa: E402

build = card.build

SECRETS = {"SPOTIFY_CLIENT_ID": "id-KEEP-OUT", "SPOTIFY_CLIENT_SECRET": "secret-KEEP-OUT",
           "SPOTIFY_REFRESH_TOKEN": "refresh-KEEP-OUT"}
ACCESS = "access-KEEP-OUT"
BASIC = base64.b64encode(b"id-KEEP-OUT:secret-KEEP-OUT").decode()
BLANK = dict(card.MEMORY)
COVER = [[("#F4A6C0", "#7C5CFF", "#22313F", "#FFD166")[(x // 7 + y // 7) % 4] for x in range(26)] for y in range(26)]


def track(name, artist, album):
    return {"name": name, "artists": [{"name": artist}],
            "album": {"name": album, "images": [{"url": "https://covers.example/" + album}]}}


def refused(code, reason, **headers):
    message = http.client.HTTPMessage()
    for name, value in headers.items():
        message[name.replace("_", "-")] = value
    error = urllib.error.HTTPError("https://api.spotify.com/v1/me/player", code, reason, message, io.BytesIO())
    error.close()  # nobody reads its body, and one left open complains when Python exits
    return error


NOW = {"is_playing": True, "currently_playing_type": "track", "item": track("Night Drive", "The Pixels", "Arcade")}
EARLIER = [{"track": track(*names), "played_at": f"2026-12-15T16:{50 - index}:00.000Z"}
           for index, names in enumerate([("Paper Moon", "Lowlight", "Tides"), ("Зима близко", "Снег", "Север"),
                                          ("Paper Moon", "Lowlight", "Tides"), ("Slow Train", "Harbour", "Docks")])]

# What Spotify does in each state the window has, and words that only that window carries.
CASES = {
    "playing": {},
    "paused": {"now": dict(NOW, is_playing=False)},
    "last": {"now": None},
    "silent": {"now": None, "earlier": []},
    "offline": {"trouble": refused(401, "Unauthorized")},
}
WORDS = {
    "playing": "Spotify, playing now: Night Drive by The Pixels.",
    "paused": "Spotify, paused: Night Drive by The Pixels.",
    "last": "Spotify, last played Dec 15, 19:50: Paper Moon by Lowlight.",
    "silent": "Nothing has been played yet",
    "offline": "Spotify is not connected right now",
}


class Answer(io.BytesIO):
    def __init__(self, value):
        super().__init__(b"" if value is None else json.dumps(value).encode())


class Spotify:
    """Stands in for urlopen. Answers the way Spotify does and remembers what it was asked."""

    def __init__(self, now=NOW, earlier=EARLIER, trouble=None):
        self.now, self.earlier, self.trouble, self.asked = now, earlier, trouble, []
        self.life, self.stuck = 3600, None  # how long a token works, and a gate that an answer waits at

    def __call__(self, request, timeout=None):
        url = request if isinstance(request, str) else request.full_url
        self.asked.append((url, timeout))
        if self.stuck:
            self.stuck.wait(10)
        if self.trouble:
            raise self.trouble
        if url.endswith("/api/token"):
            return Answer({"access_token": ACCESS, "expires_in": self.life})
        if url.endswith("currently-playing"):
            return Answer(self.now)
        return Answer({"items": self.earlier})

    def count(self, part):
        return sum(part in url for url, _ in self.asked)


class Card(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), card.handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        card.MEMORY.update(BLANK)
        self.spotify, self.said, self.got = Spotify(), io.StringIO(), []
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(self.said))
        stack.enter_context(contextlib.redirect_stderr(self.said))
        stack.enter_context(mock.patch.dict(os.environ, SECRETS))
        stack.enter_context(mock.patch.object(build, "cover", lambda *args, **more: COVER))
        stack.enter_context(mock.patch.object(urllib.request, "urlopen", self.spotify))

    def tearDown(self):
        # Whatever path a test took, no key may have reached a visitor or a log.
        everything = self.said.getvalue() + "".join(self.got)
        for secret in ("KEEP-OUT", BASIC):
            self.assertNotIn(secret, everything)

    def get(self, path="/api/spotify?theme=dark", method="GET"):
        link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        link.request(method, path)
        answer = link.getresponse()
        body = answer.read().decode()
        link.close()
        self.got.append(f"{answer.status} {answer.getheaders()} {body}")
        return answer, body

    def later(self, seconds):
        """Moves the card's memory back, as if that many seconds had passed."""
        for name in ("next", "good_at", "token_until"):
            card.MEMORY[name] -= seconds

    def test_every_state_is_a_whole_window(self):
        for state, change in CASES.items():
            pictures = []
            for theme in build.THEMES:
                with self.subTest(state=state, theme=theme):
                    card.MEMORY.update(BLANK)
                    vars(self.spotify).update({"now": NOW, "earlier": EARLIER, "trouble": None, **change})
                    answer, body = self.get(f"/api/spotify?theme={theme}")
                    self.assertEqual(answer.status, 200)
                    self.assertEqual(answer.getheader("Content-Type"), "image/svg+xml; charset=utf-8")
                    svg = ElementTree.fromstring(body)
                    height = "172" if state in ("playing", "paused", "last") else "100"
                    self.assertEqual((svg.get("width"), svg.get("height")), ("824", height))
                    self.assertIn(WORDS[state], body)
                    self.assertEqual("@keyframes eq" in body, state == "playing")
                    for outside in ("<script", "<image", 'href="http', "url("):
                        self.assertNotIn(outside, body)
                    pictures.append(body)
            self.assertEqual(len(set(pictures)), len(build.THEMES))

    def test_headers_and_themes(self):
        answer, body = self.get()
        self.assertEqual(answer.getheader("Cache-Control"), "public, max-age=0, must-revalidate")
        self.assertEqual(answer.getheader("Vercel-CDN-Cache-Control"), "public, s-maxage=30")
        head, nothing = self.get(method="HEAD")
        self.assertEqual((head.status, nothing, head.getheader("Content-Length")), (200, "", str(len(body.encode()))))
        light = self.get("/api/spotify?theme=light")[1]
        self.assertEqual(self.get("/api/spotify?theme=neon")[1], light)
        self.assertEqual(self.get("/api/spotify")[1], light)
        self.assertNotEqual(body, light)

    def test_many_visits_ask_spotify_once(self):
        for visit in range(20):
            self.get(f"/api/spotify?theme={'dark' if visit % 2 else 'light'}&again={visit}")
        self.assertEqual([self.spotify.count(part) for part in ("api/token", "currently-playing", "recently-played")],
                         [1, 1, 1])
        self.assertTrue(all(0 < timeout <= card.BUDGET for _, timeout in self.spotify.asked))
        self.later(card.FRESH + 1)
        self.get()
        self.assertEqual((self.spotify.count("api/token"), self.spotify.count("currently-playing")), (1, 2))
        self.later(3600)
        self.get()
        self.assertEqual(self.spotify.count("api/token"), 2)

    def test_a_token_is_used_for_as_long_as_spotify_gives_it(self):
        self.spotify.life = 100  # less the minute kept in hand, 40 seconds of use
        self.get()
        self.later(card.FRESH + 1)
        self.get()
        self.assertEqual(self.spotify.count("api/token"), 1)
        self.later(card.FRESH + 1)
        self.get()
        self.assertEqual(self.spotify.count("api/token"), 2)

    def test_spotify_down_shows_the_last_good_answer_for_a_while(self):
        good = self.get()[1]
        for trouble in (refused(503, "Service Unavailable"), TimeoutError("slow"), urllib.error.URLError("no route"),
                        http.client.IncompleteRead(b"half an answer")):
            self.spotify.trouble = trouble
            self.later(card.FRESH + 1)
            answer, body = self.get()
            self.assertEqual(body, good)
            self.assertEqual(answer.getheader("Vercel-CDN-Cache-Control"), "public, s-maxage=10")
            asked = len(self.spotify.asked)
            self.get()
            self.assertEqual(len(self.spotify.asked), asked)
        self.later(card.SPARE)
        self.assertIn(WORDS["offline"], self.get()[1])

    def test_an_answer_that_never_ends_is_not_waited_for(self):
        good = self.get()[1]
        token = card.MEMORY["token"]
        self.spotify.stuck = threading.Event()
        self.addCleanup(self.spotify.stuck.set)
        with mock.patch.object(card, "LIMIT", 0.3):
            self.later(card.FRESH + 1)
            began = time.monotonic()
            self.assertEqual(self.get()[1], good)
            self.assertLess(time.monotonic() - began, 3)
            # While that question is out, nobody asks a second one.
            asked = len(self.spotify.asked)
            self.later(card.FRESH + 1)
            self.assertEqual(self.get()[1], good)
            self.assertEqual(len(self.spotify.asked), asked)
        # Its answer comes at last, and says to stay away for a quarter of an hour. That still counts.
        self.spotify.trouble = refused(429, "Too Many Requests", Retry_After="900")
        self.spotify.stuck.set()
        card.MEMORY["asking"].join(5)
        self.spotify.stuck = self.spotify.trouble = None
        for _ in range(2):
            self.later(card.FRESH + 1)
            self.assertEqual(self.get()[1], good)
        self.assertEqual(len(self.spotify.asked), asked)
        self.assertEqual(card.MEMORY["token"], token)
        self.later(900)
        self.get()
        self.assertGreater(len(self.spotify.asked), asked)

    def test_spotify_down_from_the_start(self):
        self.spotify.trouble = TimeoutError("slow")
        answer, body = self.get()
        self.assertEqual(answer.status, 200)
        self.assertIn(WORDS["offline"], body)

    def test_keys_turned_down_and_taken_again(self):
        self.get()
        self.spotify.trouble = refused(401, "Unauthorized")
        self.later(card.FRESH + 1)
        self.assertIn(WORDS["offline"], self.get()[1])
        # The music that the old keys brought is gone for good, not only while Spotify says no.
        self.spotify.trouble = TimeoutError("slow")
        self.later(card.FRESH + 1)
        self.assertIn(WORDS["offline"], self.get()[1])
        self.spotify.trouble = None
        self.later(card.FRESH + 1)
        self.assertIn(WORDS["playing"], self.get()[1])
        self.assertEqual(self.spotify.count("api/token"), 3)

    def test_too_many_requests_makes_it_wait(self):
        self.spotify.trouble = refused(429, "Too Many Requests", Retry_After="120")
        self.assertIn(WORDS["offline"], self.get()[1])
        asked = len(self.spotify.asked)
        self.spotify.trouble = None
        self.later(card.FRESH + 1)
        self.get()
        self.assertEqual(len(self.spotify.asked), asked)
        self.later(120)
        self.assertIn(WORDS["playing"], self.get()[1])

    def test_a_long_wait_does_not_keep_old_music_on_show(self):
        good = self.get()[1]
        self.spotify.trouble = refused(429, "Too Many Requests", Retry_After="900")
        self.later(card.FRESH + 1)
        self.assertEqual(self.get()[1], good)
        asked = len(self.spotify.asked)
        self.later(card.SPARE)
        self.assertIn(WORDS["offline"], self.get()[1])
        self.assertEqual(len(self.spotify.asked), asked)

    def test_the_log_says_what_the_player_answered(self):
        answers = {
            "playing (the player said: track, playing, with a track)": NOW,
            "last (the player said: nothing)": None,
            "last (the player said: ad, playing, without a track)":
                {"is_playing": True, "currently_playing_type": "ad", "item": None},
            "last (the player said: episode, paused, without a track)":
                {"is_playing": False, "currently_playing_type": "episode", "item": None},
        }
        for line, now in answers.items():
            with self.subTest(line=line):
                card.MEMORY.update(BLANK)
                self.spotify.now = now
                self.get()
                self.assertIn(f"Asked Spotify: {line}\n", self.said.getvalue())

    def test_without_keys_nobody_is_asked(self):
        with mock.patch.dict(os.environ, {name: "" for name in SECRETS}):
            self.assertIn(WORDS["offline"], self.get()[1])
        self.assertEqual(self.spotify.asked, [])

    def test_a_drawing_error_still_gives_a_window(self):
        draw = build.spotify_window

        def broken(theme, music):
            if music["state"] != "offline":
                raise ValueError("secret-KEEP-OUT in a message must stay out of the log")
            return draw(theme, music)

        with mock.patch.object(build, "spotify_window", broken):
            answer, body = self.get()
        self.assertEqual(answer.status, 200)
        self.assertIn(WORDS["offline"], body)
        self.assertIn("ValueError", self.said.getvalue())


def preview(folder):
    """Every state in both themes, and a page that puts them side by side."""
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    with mock.patch.dict(os.environ, SECRETS), mock.patch.object(build, "cover", lambda *args, **more: COVER):
        for state, change in CASES.items():
            card.MEMORY.update(BLANK)
            with mock.patch.object(urllib.request, "urlopen", Spotify(**change)):
                music, _ = card.music()
            for theme, paper in (("dark", "#0d1117"), ("light", "#ffffff")):
                (folder / f"{state}-{theme}.svg").write_text(build.spotify_window(theme, music), encoding="utf-8")
                rows.append(f'<p style="background:{paper};padding:16px;margin:0"><img src="{state}-{theme}.svg"></p>')
    (folder / "index.html").write_text("<!doctype html><title>Spotify window</title>" + "".join(rows), encoding="utf-8")
    print(f"Wrote {len(rows)} windows to {folder}/")


if __name__ == "__main__":
    if sys.argv[1:2] == ["preview"]:
        preview(Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "dist" / "preview")
    else:
        unittest.main()
