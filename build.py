#!/usr/bin/env python3
"""Builds the pixel profile cards as SVG, light and dark, from GitHub data.

Usage: GITHUB_TOKEN=... python3 build.py [out_dir]

GITHUB_TOKEN sees public repositories only. Set STATS_TOKEN to a personal token
that can read your private repositories to count those too: only totals are drawn.

With SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET and SPOTIFY_REFRESH_TOKEN set (tools/spotify-connect.sh
gets them) the Spotify card shows what is playing. "python3 build.py out_dir spotify" builds only
that card.

Standard library only. If Pillow is installed, the album cover is drawn too.
"""

import base64
import io
import json
import os
import random
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

LOGIN = "v1adicke"
TAGLINE = "data&chips"
UTC_OFFSET = 3  # commit hours and weekdays are shown in this timezone

# Each group gets its own chip colour.
SKILLS = [
    ["Python", "TypeScript", "C#", "SQL"],
    ["pandas", "NumPy", "SciPy", "scikit-learn", "PyTorch", "TensorFlow", "Jupyter"],
    ["Docker", "Git", "Linux", "LaTeX", "Figma", "Telegram bots"],
]

# Shortcuts drawn as desktop icons: label and picture. README.md links each one, so keep the two in step.
DESKTOP = [("FM27-Exporter", "folder"), ("fm27-tahoe-skin", "folder"), ("zhivchik", "folder"),
           ("drehmal-ru", "folder"), ("telegram", "plane")]

# What falls in the header, by month. Nothing falls in summer.
SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           9: "autumn", 10: "autumn", 11: "autumn"}

# Notebooks are mostly cell output, so they count at a fraction of their size.
LANGUAGE_WEIGHT = {"Jupyter Notebook": 0.05}
LANGUAGE_LABEL = {"Jupyter Notebook": "Jupyter"}

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# Name, first hour, headline when it is the busiest part of the day.
PERIODS = [("Night", 0, "Mostly codes at night"), ("Morning", 6, "Mostly codes in the morning"),
           ("Daytime", 12, "Mostly codes in the daytime"), ("Evening", 18, "Mostly codes in the evening")]

THEMES = {
    "dark": {
        "card": "#1B1622", "line": "#F5A9CB", "shadow": "#4A2B47", "bar": "#FFB3D1", "bar_ink": "#3B2242",
        "ink": "#FFEAF4", "muted": "#B49BB5", "accent": "#FFB3D1", "deep": "#8A4A72", "cell": "#2E2636",
        "chip_ink": "#2A1B30",
        "series": ["#FFB3D1", "#CDB4FF", "#B5EAD7", "#FFE5A5", "#A8D8FF", "#FFC8A2", "#E3B8F5", "#C9D7A8"],
        "heat": ["#2A2231", "#5E3550", "#9C4F7C", "#D977A8", "#FFB3D1"],
        "winter": "#FFFFFF", "spring": "#FFB3D1", "autumn": "#FFC8A2",
        "sky": ["#211A2A", "#281F33"], "orb": "#FFE5A5", "towers": ["#3D2F4C", "#4A3859", "#352942"],
        "pane": "#261E30", "glow": "#FFE5A5",
    },
    "light": {
        "card": "#FFFAFC", "line": "#E88FB5", "shadow": "#F6CBDD", "bar": "#FFC2DC", "bar_ink": "#3B2242",
        "ink": "#3B2242", "muted": "#9A7C93", "accent": "#E86BA4", "deep": "#F6BAD3", "cell": "#F6E6EE",
        "chip_ink": "#2A1B30",
        "series": ["#FFB3D1", "#CDB4FF", "#A5E3CB", "#FFDF8F", "#A8D8FF", "#FFC8A2", "#E3B8F5", "#C9D7A8"],
        "heat": ["#F6E6EE", "#FFD3E5", "#FFA9CC", "#F27DB0", "#C94F8A"],
        "winter": "#9CCBF5", "spring": "#F27DB0", "autumn": "#F0A36B",
        "sky": ["#FFF0F5", "#FFE3EE"], "orb": "#FFDF8F", "towers": ["#C9A0C8", "#B98DBB", "#D5B0D2"],
        "pane": "#A47CA6", "glow": "#FFF4BF",
    },
}

# The classic 5x7 dot matrix font, ASCII 0x20 to 0x7E. Five column bytes per glyph, top row in bit 0.
FONT = bytes.fromhex(
    "0000000000" "00005F0000" "0007000700" "147F147F14" "242A7F2A12" "2313086462" "3649552250" "0005030000"
    "001C224100" "0041221C00" "14083E0814" "08083E0808" "0050300000" "0808080808" "0060600000" "2010080402"
    "3E5149453E" "00427F4000" "4261514946" "2141454B31" "1814127F10" "2745454539" "3C4A494930" "0171090503"
    "3649494936" "064949291E" "0036360000" "0056360000" "0814224100" "1414141414" "0041221408" "0201510906"
    "324979413E" "7E1111117E" "7F49494936" "3E41414122" "7F4141221C" "7F49494941" "7F09090901" "3E4149497A"
    "7F0808087F" "00417F4100" "2040413F01" "7F08142241" "7F40404040" "7F020C027F" "7F0408107F" "3E4141413E"
    "7F09090906" "3E4151215E" "7F09192946" "4649494931" "01017F0101" "3F4040403F" "1F2040201F" "3F4038403F"
    "6314081463" "0708700807" "6151494543" "007F414100" "0204081020" "0041417F00" "0402010204" "4040404040"
    "0001020400" "2054545478" "7F48444438" "3844444428" "384444487F" "3854545418" "087E090102" "0C5252523E"
    "7F08040478" "00447D4000" "2040443D00" "7F10284400" "00417F4000" "7C04180478" "7C08040478" "3844444438"
    "7C14141408" "081414187C" "7C08040408" "4854545420" "043F444020" "3C4040207C" "1C2040201C" "3C4030403C"
    "4428102844" "0C5050503C" "4464544C44" "0008364100" "00007F0000" "0041360800" "0804081008"
)

# Russian letters that have no twin among the Latin ones, seven rows of five pixels each.
CYRILLIC = {
    "Б": "#####/#..../#..../####./#...#/#...#/####.", "Г": "#####/#..../#..../#..../#..../#..../#....",
    "Д": "..##./.#.#./.#.#./.#.#./.#.#./#####/#...#", "Ё": ".#.#./#####/#..../####./#..../#..../#####",
    "Ж": "#.#.#/#.#.#/.###./..#../.###./#.#.#/#.#.#", "З": ".###./#...#/....#/..##./....#/#...#/.###.",
    "И": "#...#/#...#/#..##/#.#.#/##..#/#...#/#...#", "Й": ".#.#./#...#/#..##/#.#.#/##..#/#...#/#...#",
    "Л": "..###/.#..#/.#..#/.#..#/.#..#/.#..#/#...#", "П": "#####/#...#/#...#/#...#/#...#/#...#/#...#",
    "У": "#...#/#...#/#...#/.####/....#/#...#/.###.", "Ф": "..#../.###./#.#.#/#.#.#/#.#.#/.###./..#..",
    "Ц": "#..#./#..#./#..#./#..#./#..#./#####/....#", "Ч": "#...#/#...#/#...#/.####/....#/....#/....#",
    "Ш": "#.#.#/#.#.#/#.#.#/#.#.#/#.#.#/#.#.#/#####", "Щ": "#.#.#/#.#.#/#.#.#/#.#.#/#.#.#/#####/....#",
    "Ъ": "##.../.#.../.#.../.###./.#..#/.#..#/.###.", "Ы": "#...#/#...#/#...#/##..#/#.#.#/#.#.#/##..#",
    "Ь": "#..../#..../#..../####./#...#/#...#/####.", "Э": ".###./#...#/....#/..###/....#/#...#/.###.",
    "Ю": "#..#./#.#.#/#.#.#/###.#/#.#.#/#.#.#/#..#.", "Я": ".####/#...#/#...#/.####/..#.#/.#..#/#...#",
    "б": "..###/.#.../#..../####./#...#/#...#/.###.", "в": "...../...../####./#...#/####./#...#/####.",
    "г": "...../...../####./#..../#..../#..../#....", "д": "...../...../..##./.#.#./.#.#./#####/#...#",
    "ё": ".#.#./...../.###./#...#/#####/#..../.###.", "ж": "...../...../#.#.#/#.#.#/.###./#.#.#/#.#.#",
    "з": "...../...../####./....#/.###./....#/####.", "и": "...../...../#...#/#..##/#.#.#/##..#/#...#",
    "й": ".#.#./..#../#...#/#..##/#.#.#/##..#/#...#", "к": "...../...../#..#./#.#../##.../#.#../#..#.",
    "л": "...../...../..###/.#..#/.#..#/.#..#/#...#", "м": "...../...../#...#/##.##/#.#.#/#...#/#...#",
    "н": "...../...../#...#/#...#/#####/#...#/#...#", "п": "...../...../#####/#...#/#...#/#...#/#...#",
    "т": "...../...../#####/..#../..#../..#../..#..", "ф": "..#../..#../.###./#.#.#/#.#.#/.###./..#..",
    "ц": "...../...../#..#./#..#./#..#./#####/....#", "ч": "...../...../#...#/#...#/.####/....#/....#",
    "ш": "...../...../#.#.#/#.#.#/#.#.#/#.#.#/#####", "щ": "...../...../#.#.#/#.#.#/#.#.#/#####/....#",
    "ъ": "...../...../##.../.#.../.###./.#..#/.###.", "ы": "...../...../#...#/#...#/##..#/#.#.#/##..#",
    "ь": "...../...../#..../#..../####./#...#/####.", "э": "...../...../####./....#/..###/....#/####.",
    "ю": "...../...../#..#./#.#.#/###.#/#.#.#/#..#.", "я": "...../...../.####/#...#/.####/.#..#/#...#",
}
# Bold is made by smearing a letter one pixel to the right, which would close gaps that are one pixel wide.
# These letters get the listed columns doubled first.
STRETCH = {**dict.fromkeys("ЖШЩЮФЫжшщюфы", (1, 3)), **dict.fromkeys("ДЁЙМдёйм", (2,))}
# The rest of the alphabet is drawn with the Latin letter of the same shape.
TWINS = dict(zip("АВЕКМНОРСТХаеорсух", "ABEKMHOPCTXaeopcyx"))
# Signs that have a plain equivalent in the font.
PLAIN = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "«": '"', "»": '"', "–": "-", "—": "-",
                       "…": "...", "×": "x", "•": "*", "\u00a0": " ", "і": "i", "І": "I", "ї": "i", "Ї": "I",
                       "є": "е", "Є": "Е", "ґ": "г", "Ґ": "Г", "ў": "у", "Ў": "У",
                       "æ": "ae", "Æ": "AE", "ø": "o", "Ø": "O", "ß": "ss", "ł": "l", "Ł": "L", "đ": "d", "ı": "i"})

HEART = [".##.##.", "#######", "#######", "#######", ".#####.", "..###..", "...#..."]
SPARKLE = ["...#...", "...#...", "..###..", "#######", "..###..", "...#...", "...#..."]
TWINKLE = ["..#..", "..#..", "#####", "..#..", "..#.."]
MOON = ["..###..", ".###...", "###....", "###....", "###...#", ".#####.", "..###.."]
SUN = ["#..#..#", ".......", "..###..", "#.###.#", "..###..", ".......", "#..#..#"]

# Sprites of several colours: # is the main one, the letters are details.
CAT_WALK_A = [
    "..............#......#..",
    ".............###....###.",
    ".............####..####.",
    "##..........###########.",
    ".##.........############",
    "..#.........###o####o###",
    "..#.........###o####o###",
    "..##........##p##nn##p##",
    "...####################.",
    "...################.....",
    "...################.....",
    "...################.....",
    "...##.##......##.##.....",
    "...##.##......##.##.....",
    "...##.##......##.##.....",
    "..###.###....###.###....",
]
CAT_WALK_B = [
    "........................",
    "..............#......#..",
    ".............###....###.",
    ".##..........####..####.",
    "#.#.........###########.",
    "..#.........############",
    "..#.........###o####o###",
    "..##........###o####o###",
    "...##.......##p##nn##p##",
    "...####################.",
    "...################.....",
    "...################.....",
    "....##.##....##.##......",
    "....##.##....##.##......",
    "....##..##..##...##.....",
    "...###..###.###..###....",
]
CAT_SIT = [
    "..#.......#.....",
    ".###.....###....",
    ".####...####....",
    ".###########....",
    ".###########....",
    ".##o#####o##....",
    ".##o#####o##....",
    ".#p###n###p#....",
    ".###########....",
    "..#########.....",
    "..#########..##.",
    ".###########..##",
    ".###########..##",
    ".###########.##.",
    ".#############..",
    ".###.#####.###..",
]
CAT_SLEEP = [
    "........................",
    "........................",
    "........................",
    "........................",
    "........................",
    "........................",
    "........................",
    "...#.....#..............",
    "..###...###.............",
    "..#########.............",
    "..#########.########....",
    ".###kk#kk############...",
    ".#####n###############..",
    ".######################.",
    ".######################.",
    "..####################..",
]
BOWL_FULL = [
    "...pppppp...",
    "..pppppppp..",
    "############",
    ".##########.",
    ".##########.",
    "..########..",
]
BOWL_EMPTY = [
    "............",
    "............",
    "############",
    ".##########.",
    ".##########.",
    "..########..",
]
FOLDER = [
    "..#######...............",
    ".#########..............",
    "######################..",
    "#wwwwwwwwwwwwwwwwwwwwww#",
    "#wwwwwwwwwwwwwwwwwwwwww#",
    "########################",
    "########################",
    "########################",
    "########################",
    "########################",
    "########################",
    "########################",
    "########################",
    "########################",
    "########################",
    "########################",
    "kkkkkkkkkkkkkkkkkkkkkkkk",
    ".kkkkkkkkkkkkkkkkkkkkkk.",
]
PLANE = [
    "....................##",
    "..................####",
    "...............######.",
    "............#########.",
    ".........####www#####.",
    "......####wwww.#####..",
    "...####wwwww..######..",
    "####wwwwww...#######..",
    ".#####ww....#######...",
    "....####...########...",
    "......##..########....",
    "......##.kk#######....",
    "......##kkkk#####.....",
    "......#kkk..#####.....",
    "......kk.....###......",
    ".............###......",
    "..............#.......",
]
MOON_BIG = [
    "....#####...",
    "..#####.....",
    ".####.......",
    ".###........",
    "####........",
    "####........",
    "####........",
    "#####.....#.",
    ".#####...##.",
    ".#########..",
    "..#######...",
    "....####....",
]
TREE = [
    "..##..",
    ".####.",
    "######",
    "######",
    ".####.",
    "..kk..",
    "..kk..",
]
FLAG = [
    "k####",
    "k####",
    "k####",
    "k....",
    "k....",
    "k....",
]
SNOWFLAKE = [
    ".#.",
    "###",
    ".#.",
]
PETAL = [
    ".##",
    "###",
    "##.",
]
LEAF = [
    "..##",
    ".###",
    "###.",
    "#...",
]
NOTE = [
    "....######",
    "....######",
    "....#....#",
    "....#....#",
    "....#....#",
    "..###..###",
    ".####.####",
    ".###..###.",
]
YARN = [
    "..###..",
    ".#####.",
    "##k####",
    "#k##k##",
    "###k###",
    ".#####.",
    "..###..",
]
FALLING = {"winter": SNOWFLAKE, "spring": PETAL, "autumn": LEAF}
STILL = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"

PROFILE_QUERY = """
query($login: String!, $pulls: String!) {
  pulls: search(type: ISSUE, query: $pulls) { issueCount }
  user(login: $login) {
    id
    createdAt
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    owned: repositories(first: 100, ownerAffiliations: OWNER, isFork: false%(privacy)s) {
      nodes {
        isPrivate stargazerCount diskUsage
        languages(first: 20) { edges { size node { name } } }
      }
    }
    affiliated: repositories(first: 100, isFork: false,
        ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]%(privacy)s) {
      nodes { name isPrivate owner { login } defaultBranchRef { name } }
    }
  }
}
"""

HISTORY_QUERY = """
query($owner: String!, $name: String!, $author: ID!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef { target { ... on Commit {
      history(first: 100, after: $cursor, author: {id: $author}) {
        pageInfo { hasNextPage endCursor }
        nodes { oid authoredDate additions deletions }
      }
    } } }
  }
}
"""


def graphql(token, query, variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = json.load(response)
    if body.get("errors"):
        sys.exit(f"GitHub API error: {body['errors']}")
    return body["data"]


def fetch(token, private):
    privacy = "" if private else ", privacy: PUBLIC"
    pulls = f"author:{LOGIN} is:pr" + ("" if private else " is:public")
    data = graphql(token, PROFILE_QUERY % {"privacy": privacy}, {"login": LOGIN, "pulls": pulls})
    user = data["user"]
    user["pulls"] = data["pulls"]["issueCount"]

    # Own commits on the default branch of every repository, each one counted once.
    commits = {}
    for repo in user["affiliated"]["nodes"]:
        if not repo["defaultBranchRef"]:
            continue
        cursor = None
        while True:
            variables = {"owner": repo["owner"]["login"], "name": repo["name"], "author": user["id"], "cursor": cursor}
            history = graphql(token, HISTORY_QUERY, variables)["repository"]["defaultBranchRef"]["target"]["history"]
            repo["commits"] = repo.get("commits", 0) + len(history["nodes"])
            for commit in history["nodes"]:
                commits[commit["oid"]] = commit
            if not history["pageInfo"]["hasNextPage"]:
                break
            cursor = history["pageInfo"]["endCursor"]
    return user, list(commits.values())


def spotify_token(client, secret, refresh, timeout=30):
    """Trades the long-lived refresh token for an access token and the seconds it works for, an hour as a rule."""
    basic = base64.b64encode(f"{client}:{secret}".encode()).decode()
    request = urllib.request.Request(
        "https://accounts.spotify.com/api/token",
        data=urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": refresh}).encode(),
        headers={"Authorization": f"Basic {basic}"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        answer = json.load(response)
    return answer["access_token"], answer.get("expires_in", 3600)


def player(token, path, timeout=30):
    """Asks Spotify's player. The answer is empty when nothing is playing."""
    request = urllib.request.Request(f"https://api.spotify.com/v1/me/player/{path}",
                                     headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read()
    return json.loads(body) if body else None


def cover(url, size=26, timeout=30):
    """The album cover shrunk to a few big pixels, as rows of colours. Needs Pillow, else there is none."""
    try:
        from PIL import Image
    except ImportError:
        return None
    with urllib.request.urlopen(url, timeout=timeout) as response:
        image = Image.open(io.BytesIO(response.read())).convert("RGB")
    image = image.resize((size, size), Image.Resampling.BOX).quantize(24).convert("RGB")
    return [["#%02X%02X%02X" % image.getpixel((x, y)) for x in range(size)] for y in range(size)]


def listening(client, secret, refresh, budget=90, sign_in=None):
    """What is playing on Spotify, or played last, and the tracks before it.

    The state is "offline" when Spotify turns the keys down, and "busy" when it says to come back
    in "wait" seconds. None means Spotify could not be reached, which says nothing about the keys.
    All the calls together get budget seconds. sign_in, when given, hands out the access token.
    """
    deadline = time.monotonic() + budget

    def left():
        """The seconds the next call may take. Running out counts as Spotify not answering."""
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Spotify took too long")
        return min(remaining, 30)

    def track(item):
        album = item.get("album") or {}
        return {"title": plain(item.get("name") or "?"),
                "artist": plain(", ".join(artist["name"] for artist in item.get("artists", []))),
                "album": plain(album.get("name") or ""), "images": album.get("images") or []}

    try:
        token = sign_in(client, secret, refresh, left()) if sign_in else spotify_token(client, secret, refresh, left())[0]
        current = player(token, "currently-playing", left())
        history = (player(token, "recently-played?limit=12", left()) or {}).get("items", [])
    except urllib.error.HTTPError as error:
        print(f"Spotify said {error.code} {error.reason}", file=sys.stderr)
        if error.code == 429:
            pause = error.headers.get("Retry-After", "") if error.headers else ""
            return {"state": "busy", "wait": int(pause) if pause.isdigit() else 30}
        # 400 or 401: the sign-in has run out, it lasts 180 days, or a key is wrong. 403: the account has no Premium.
        return {"state": "offline"} if error.code in (400, 401, 403) else None
    except (OSError, ValueError, KeyError) as error:
        print(f"Spotify could not be read: {error}", file=sys.stderr)
        return None

    before = [track(entry["track"]) for entry in history]
    if current and current.get("item") and current.get("currently_playing_type") == "track":
        now = datetime.now(timezone.utc) + timedelta(hours=UTC_OFFSET)
        music = dict(track(current["item"]), state="playing" if current.get("is_playing") else "paused",
                     checked=f"{now:%H:%M}")
    elif before:
        played = datetime.fromisoformat(history[0]["played_at"].replace("Z", "+00:00")) + timedelta(hours=UTC_OFFSET)
        music = dict(before.pop(0), state="last", when=f"{played:%b} {played.day}, {played:%H:%M}")
    else:
        return {"state": "silent"}

    # The tracks before this one, each named once.
    seen, earlier = {(music["title"], music["artist"])}, []
    for entry in before:
        if (entry["title"], entry["artist"]) not in seen:
            seen.add((entry["title"], entry["artist"]))
            earlier.append(entry)
    music["before"] = earlier[:3]
    try:
        music["cover"] = cover(music["images"][-1]["url"], timeout=left()) if music["images"] else None
    except (OSError, ValueError, KeyError) as error:
        print(f"The cover could not be read: {error}", file=sys.stderr)
        music["cover"] = None
    return music


def collect(user, commits, private):
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [day for week in calendar["weeks"] for day in week["contributionDays"]]
    counts = [day["contributionCount"] for day in days]

    longest = run = 0
    for count in counts:
        run = run + 1 if count else 0
        longest = max(longest, run)

    # An empty today does not break the streak, the day is not over yet.
    finished = counts[:-1] if counts and counts[-1] == 0 else counts
    current = 0
    for count in reversed(finished):
        if not count:
            break
        current += 1

    by_hour, by_weekday = [0] * 24, [0] * 7
    for commit in commits:
        moment = datetime.fromisoformat(commit["authoredDate"].replace("Z", "+00:00")) + timedelta(hours=UTC_OFFSET)
        by_hour[moment.hour] += 1
        by_weekday[moment.weekday()] += 1

    languages = {}
    for repo in user["owned"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            languages[name] = languages.get(name, 0) + edge["size"] * LANGUAGE_WEIGHT.get(name, 1)

    owned = user["owned"]["nodes"]
    busiest = max(days, key=lambda day: day["contributionCount"], default=None)
    busiest_date = datetime.fromisoformat(busiest["date"]) if busiest else None
    joined = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    # Only public repositories of my own are ever named on a card.
    repos = sorted(
        ((repo["name"], repo.get("commits", 0)) for repo in user["affiliated"]["nodes"]
         if repo["owner"]["login"] == LOGIN and not repo["isPrivate"] and repo.get("commits")),
        key=lambda item: item[1], reverse=True,
    )
    return {
        "private": private,
        "weeks": calendar["weeks"],
        "total": calendar["totalContributions"],
        "last_30": sum(counts[-30:]),
        "last_7": sum(counts[-7:]),
        "fed": [bool(count) for count in counts[-7:]],
        "days_since": next((index for index, count in enumerate(reversed(counts)) if count), None),
        "days": len(counts),
        "active_days": sum(1 for count in counts if count),
        "current_streak": current,
        "longest_streak": longest,
        "best_day": max(counts, default=0),
        "best_date": f"{busiest_date:%b} {busiest_date.day}" if busiest_date else "",
        "repos": repos,
        "commits": len(commits),
        "added": sum(commit["additions"] for commit in commits),
        "removed": sum(commit["deletions"] for commit in commits),
        "by_hour": by_hour,
        "by_weekday": by_weekday,
        "pull_requests": user["pulls"],
        "stars": sum(repo["stargazerCount"] for repo in owned),
        "public_repos": sum(1 for repo in owned if not repo["isPrivate"]),
        "private_repos": sum(1 for repo in owned if repo["isPrivate"]),
        "storage": sum(repo["diskUsage"] or 0 for repo in owned),
        "since": f"{joined:%b %Y}",
        "languages": languages,
    }


def short(number):
    if number >= 1_000_000:
        return f"{number / 1_000_000:.1f}M"
    if number >= 10_000:
        return f"{number / 1000:.1f}k"
    return f"{number:,}"


def share(part, whole):
    percent = 100 * part / whole if whole else 0
    if 0 < percent < 0.1:
        return "<0.1%"
    return f"{percent:.0f}%" if percent >= 10 or percent == 0 else f"{percent:.1f}%"


def runs(rows, char="#"):
    """Turns the pixels of a bitmap, a list of strings, that hold this character into SVG path data."""
    path = []
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            if row[x] == char:
                start = x
                while x < len(row) and row[x] == char:
                    x += 1
                path.append(f"M{start} {y}h{x - start}v1h-{x - start}z")
            else:
                x += 1
    return "".join(path)


def plain(text):
    """Keeps what the font can draw, ASCII and Russian. Accents are dropped, anything else becomes "?"."""
    out = []
    for char in text.translate(PLAIN):
        if " " <= char <= "~" or char in CYRILLIC or char in TWINS:
            out.append(char)
        else:
            base = unicodedata.normalize("NFKD", char)[0]
            out.append(base if " " <= base <= "~" else "?")
    return "".join(out)


def fit(text, width, scale=2, bold=False):
    """Cuts text that is wider than this many pixels and marks the cut with two dots."""
    if text_width(text, bold) * scale <= width:
        return text
    while text and text_width(text.rstrip() + "..", bold) * scale > width:
        text = text[:-1]
    return text.rstrip() + ".."


def glyph(char, bold):
    stretch = STRETCH.get(char, ()) if bold else ()
    char = TWINS.get(char, char)
    if char in CYRILLIC:
        rows = CYRILLIC[char].split("/")
        columns = [sum(1 << row for row in range(7) if rows[row][column] == "#") for column in range(5)]
    else:
        index = ord(char) - 32
        if not 0 <= index < len(FONT) // 5:
            index = ord("?") - 32
        columns = list(FONT[index * 5:index * 5 + 5])
    columns = [column for index, column in enumerate(columns) for _ in range(1 + (index in stretch))]
    if char == " ":
        columns = [0, 0]
    elif not char.isdigit():  # digits keep their full width so that numbers line up
        while columns and not columns[0]:
            columns.pop(0)
        while columns and not columns[-1]:
            columns.pop()
    if bold:
        columns = [a | b for a, b in zip(columns + [0], [0] + columns)]
    return ["".join("#" if column >> row & 1 else "." for column in columns) for row in range(7)]


def text_width(string, bold=False):
    return sum(len(glyph(char, bold)[0]) + 1 for char in string) - 1


def mirrored(rows):
    return [row[::-1] for row in rows]


def disc(radius):
    """A filled circle as a bitmap."""
    return ["".join("#" if (x - radius + 0.5) ** 2 + (y - radius + 0.5) ** 2 <= radius ** 2 else "."
                    for x in range(radius * 2)) for y in range(radius * 2)]


def mix(colour, other, amount):
    """Blends two #RRGGBB colours."""
    first, second = ([int(value[index:index + 2], 16) for index in (1, 3, 5)] for value in (colour, other))
    return "#" + "".join(f"{round(a + (b - a) * amount):02X}" for a, b in zip(first, second))


def wrap(label, limit):
    """Splits a label that is too wide into two lines, after a hyphen, an underscore or a space."""
    breaks = [index + 1 for index, char in enumerate(label[:-1]) if char in "-_ " and index]
    if text_width(label) * 2 <= limit or not breaks:
        return [label]
    best = min(breaks, key=lambda index: max(text_width(label[:index]), text_width(label[index:])))
    return [label[:best].strip(), label[best:]]


def stepped(x, y, width, height, step=2):
    """A rectangle with one pixel cut out of each corner."""
    return (
        f"M{x + step} {y}H{x + width - step}V{y + step}H{x + width}V{y + height - step}H{x + width - step}"
        f"V{y + height}H{x + step}V{y + height - step}H{x}V{y + step}H{x + step}Z"
    )


class Canvas:
    def __init__(self, theme, width, height, title):
        self.t = THEMES[theme]
        self.width, self.height, self.title = width, height, title
        self.body, self.glyphs, self.defs, self.style = [], {}, [], ""

    def begin(self, attributes=""):
        self.body.append(f"<g{attributes}>")

    def end(self):
        self.body.append("</g>")

    def rect(self, x, y, width, height, fill, extra=""):
        self.body.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{fill}"{extra}/>')

    def path(self, data, fill, extra=""):
        self.body.append(f'<path d="{data}" fill="{fill}"{extra}/>')

    def bitmap(self, rows, x, y, scale, fill, extra=""):
        self.body.append(
            f'<path transform="translate({x} {y}) scale({scale})" d="{runs(rows)}" fill="{fill}"{extra}/>'
        )

    def sprite(self, rows, x, y, scale, palette, extra=""):
        """A bitmap of several colours: the palette maps each character to a fill."""
        paths = "".join(f'<path d="{runs(rows, char)}" fill="{fill}"/>' for char, fill in palette.items()
                        if any(char in row for row in rows))
        self.body.append(f'<g transform="translate({x} {y}) scale({scale})"{extra}>{paths}</g>')

    def text(self, string, x, y, fill, scale=2, bold=False, anchor="start"):
        width = text_width(string, bold) * scale
        if anchor == "end":
            x -= width
        elif anchor == "middle":
            x -= width // 2
        uses, cursor = [], 0
        for char in string:
            rows = glyph(char, bold)
            name = f"{'b' if bold else 'g'}{ord(char)}"
            self.glyphs[name] = runs(rows)
            uses.append(f'<use href="#{name}" x="{cursor}"/>')
            cursor += len(rows[0]) + 1
        self.body.append(f'<g transform="translate({x} {y}) scale({scale})" fill="{fill}">{"".join(uses)}</g>')
        return width

    def render(self):
        defs = "".join(f'<path id="{name}" d="{data}"/>' for name, data in sorted(self.glyphs.items()))
        defs += "".join(self.defs)
        style = f"<style>{self.style}</style>\n" if self.style else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}" shape-rendering="crispEdges" role="img" '
            f'aria-label="{escape(self.title)}">\n<title>{escape(self.title)}</title>\n{style}'
            f"<defs>{defs}</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )


def window(theme, width, height, name, title):
    """A retro desktop window with a hard shadow. Content starts below y = 28."""
    canvas = Canvas(theme, width, height, title)
    t = canvas.t
    w, h = width - 4, height - 4
    canvas.path(stepped(4, 4, w, h), t["shadow"])
    canvas.path(stepped(0, 0, w, h), t["line"])
    canvas.path(stepped(2, 2, w - 4, h - 4), t["card"])
    canvas.path(f"M4 2H{w - 4}V4H{w - 2}V26H2V4H4Z", t["bar"])
    canvas.rect(2, 26, w - 4, 2, t["line"])
    canvas.text(name, 12, 8, t["bar_ink"])
    for index, colour in enumerate([t["series"][3], t["series"][2], t["card"]]):
        canvas.rect(w - 22 - index * 14, 9, 10, 10, t["bar_ink"])
        canvas.rect(w - 20 - index * 14, 11, 6, 6, colour)
    return canvas


def falling(canvas, season, width, height):
    """Snow, petals or leaves drifting down inside a window. Without motion they hang where they are."""
    rows, colour = FALLING[season], canvas.t[season]
    drop = height - 28
    canvas.defs.append(f'<clipPath id="inside"><rect x="2" y="28" width="{width - 8}" height="{height - 34}"/></clipPath>')
    canvas.style += (
        f".fall{{animation:fall linear infinite}}@keyframes fall{{from{{transform:translateY(0)}}to{{transform:translateY({drop}px)}}}}"
        ".sway{animation:sway 2.8s ease-in-out infinite alternate}"
        "@keyframes sway{from{transform:translateX(-5px)}to{transform:translateX(5px)}}"
    )
    rng = random.Random(7)  # seeded, so that a rebuild does not reshuffle the picture
    canvas.begin(' clip-path="url(#inside)"')
    for _ in range(30 if season == "winter" else 18):
        x = 10 + 2 * int(rng.random() * (width - 40) / 2)
        duration = 8 + rng.random() * 8
        canvas.begin(f' class="fall" transform="translate(0 {int(rng.random() * drop)})" '
                     f'style="animation-duration:{duration:.1f}s;animation-delay:-{rng.random() * duration:.1f}s"')
        canvas.begin(f' class="sway" style="animation-delay:-{rng.random() * 2.8:.1f}s"')
        small = season == "winter" and rng.random() < 0.4
        canvas.bitmap(["#"] if small else rows, x, 14, 2, colour)
        canvas.end()
        canvas.end()
    canvas.end()


def hero(theme, stats, season=None):
    t = THEMES[theme]
    weeks = stats["weeks"]
    total = f"{stats['total']:,}"
    canvas = window(theme, 824, 336, f"{LOGIN}.exe", f"{LOGIN}. {TAGLINE}. {total} contributions in the last 12 months.")

    # The window types itself in on load: the name letter by letter, then everything else.
    start, beat = 0.3, 0.11
    typed = start + beat * (len(LOGIN) - 1)

    # A part stays hidden until its moment. Its animation is already running when the picture loads and
    # ends at that moment: inside an image, browsers skip a short animation that starts late.
    def at(moment):
        return f' class="pop" style="animation-delay:{moment - 4:.2f}s"'

    x, stops = 40, []
    for index, char in enumerate(LOGIN):
        rows = glyph(char, True)
        canvas.begin(at(start + beat * index))
        canvas.bitmap(rows, x + 4, 52, 8, t["deep"])
        canvas.bitmap(rows, x, 48, 8, t["accent"])
        if season == "winter":  # snow lies on top of every letter
            for column in range(len(rows[0])):
                top = next((row for row in range(7) if rows[row][column] == "#"), None)
                if top is not None:
                    canvas.rect(x + column * 8, 44 + top * 8, 8, 6, t["winter"])
        canvas.end()
        x += (len(rows[0]) + 1) * 8
        stops.append(x)
    end = x - 8

    # The cursor follows the typing, then stays at the end and blinks.
    frames = [(0, 40 - end - 12)] + [(100 * (start + beat * index) / typed, stop - end - 8)
                                     for index, stop in enumerate(stops)]
    keyframes = "".join(f"{moment:.1f}%{{transform:translateX({offset}px)}}" for moment, offset in frames)
    canvas.style = (
        ".pop{animation:pop 4s steps(1) both}@keyframes pop{from{opacity:0}to{opacity:1}}"
        f".type{{animation:type {typed:.2f}s steps(1) both}}@keyframes type{{{keyframes}}}"
        f".blink{{animation:blink 1.1s steps(1) {typed:.2f}s infinite}}@keyframes blink{{50%{{opacity:0}}}}"
        ".twinkle{animation:twinkle 2.4s steps(1) infinite}@keyframes twinkle{60%{opacity:.25}}"
    )
    canvas.begin(' class="type"')
    canvas.rect(end + 12, 96, 40, 8, t["ink"], ' class="blink"')
    canvas.end()

    canvas.begin(at(typed + 0.1))
    canvas.text(TAGLINE, 40, 122, t["muted"])
    for rows, x, y, scale, colour, delay in [
        (SPARKLE, end + 30, 40, 2, t["series"][3], 0), (TWINKLE, end + 72, 72, 2, t["series"][1], 0.8),
        (TWINKLE, end + 4, 34, 2, t["series"][2], 1.6),
    ]:
        canvas.bitmap(rows, x, y, scale, colour, f' class="twinkle" style="animation-delay:-{delay}s"')
    canvas.end()

    canvas.begin(at(typed + 0.25))
    canvas.text(total, 780, 46, t["ink"], scale=6, bold=True, anchor="end")
    canvas.text("contributions in the", 780, 98, t["muted"], anchor="end")
    canvas.text("last 12 months: commits,", 780, 118, t["muted"], anchor="end")
    canvas.text("pull requests and issues", 780, 138, t["muted"], anchor="end")
    canvas.end()

    # The contribution calendar, one column per week, with the month under which each one starts.
    left = (820 - (len(weeks) * 14 - 2)) // 2
    right = left + len(weeks) * 14 - 2
    levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    month = None
    for index, week in enumerate(weeks):
        canvas.begin(at(typed + 0.4 + index * 0.012))
        first = datetime.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != month and index < len(weeks) - 2:
            if month is not None or first.day <= 7:
                canvas.text(first.strftime("%b"), left + index * 14, 170, t["muted"])
            month = first.month
        for day in week["contributionDays"]:
            row = (datetime.fromisoformat(day["date"]).weekday() + 1) % 7  # Sunday on top, as on GitHub
            colour = t["heat"][levels.index(day["contributionLevel"])]
            canvas.rect(left + index * 14, 192 + row * 14, 12, 12, colour)
        canvas.end()

    canvas.begin(at(typed + 0.5 + len(weeks) * 0.012))
    canvas.text("One square is one day", left, 302, t["muted"])
    x = right - canvas.text("more", right, 302, t["muted"], anchor="end") - 8
    for colour in reversed(t["heat"]):
        x -= 14
        canvas.rect(x + 2, 303, 12, 12, colour)
    canvas.text("less", x - 6, 302, t["muted"], anchor="end")
    canvas.end()

    if season in FALLING:
        falling(canvas, season, 824, 336)
    canvas.style += STILL
    return canvas.render()


def icon(theme, label, picture, index):
    """A desktop shortcut. It sits on the page itself, without a window around it."""
    t = THEMES[theme]
    canvas = Canvas(theme, 160, 100, label)
    colour = t["series"][index % len(t["series"])]
    rows = FOLDER if picture == "folder" else PLANE
    canvas.sprite(rows, (160 - len(rows[0]) * 3) // 2, 4, 3,
                  {"#": colour, "w": mix(colour, "#FFFFFF", 0.6), "k": mix(colour, t["chip_ink"], 0.4)})
    for line, part in enumerate(wrap(label, 152)):
        canvas.text(part, 80, 64 + line * 18, t["ink"], anchor="middle")
    return canvas.render()


def spotify_window(theme, music):
    t = THEMES[theme]
    state = music["state"]
    if state in ("offline", "silent"):
        message = "Nothing has been played yet" if state == "silent" else "Spotify is not connected right now"
        canvas = window(theme, 824, 100, "spotify", f"Spotify. {message}.")
        canvas.bitmap(NOTE, 20, 46, 4, t["series"][1])
        canvas.text(message, 76, 54, t["muted"])
        return canvas.render()

    zone = f"UTC+{UTC_OFFSET}"
    status, name = {
        "playing": ("playing now", f"now playing - checked at {music.get('checked')} {zone}"),
        "paused": ("paused", f"paused - checked at {music.get('checked')} {zone}"),
        "last": (f"last played {music.get('when')}", f"last played - {zone}"),
    }[state]
    canvas = window(theme, 824, 172, f"spotify - {name}", f"Spotify, {status}: {music['title']} by {music['artist']}.")

    # The cover, or a note where it would be.
    canvas.rect(18, 42, 108, 108, t["line"])
    if music.get("cover"):
        for colour in sorted({pixel for row in music["cover"] for pixel in row}):
            canvas.bitmap(["".join("#" if pixel == colour else "." for pixel in row) for row in music["cover"]],
                          20, 44, 4, colour)
    else:
        canvas.rect(20, 44, 104, 104, t["cell"])
        canvas.bitmap(NOTE, 42, 64, 6, t["series"][1])

    # A level meter of five bars. It moves while something plays.
    playing = state == "playing"
    levels, rest = [2, 4, 3, 4, 1, 3, 2, 4], [2, 4, 3, 1, 3]
    if playing:
        canvas.style = "".join(
            f"@keyframes eq{cell}{{" + "".join(f"{index * 12.5}%{{opacity:{1 if level > cell else 0.18}}}"
                                              for index, level in enumerate(levels)) + "}"
            for cell in range(4)
        ) + STILL
    for bar in range(5):
        for cell in range(4):
            motion = (f' style="animation:eq{cell} {1 + bar % 3 * 0.17:.2f}s steps(1) -{bar * 0.37:.2f}s infinite"'
                      if playing else "")
            canvas.rect(144 + bar * 6, 56 - cell * 4, 4, 3, t["accent"] if playing else t["muted"],
                        f' opacity="{1 if playing and rest[bar] > cell else 0.18}"{motion}')
    canvas.text(status, 182, 46, t["accent"] if playing else t["muted"])

    earlier = music.get("before") or []
    room = 326 if earlier else 660
    if text_width(music["title"], True) * 3 <= room:
        canvas.text(music["title"], 144, 72, t["ink"], scale=3, bold=True)
    else:
        canvas.text(fit(music["title"], room, 2, True), 144, 76, t["ink"], bold=True)
    canvas.text(fit(music["artist"], room), 144, 106, t["accent"])
    canvas.text(fit(music["album"], room), 144, 128, t["muted"])

    if earlier:
        for y in range(44, 148, 6):
            canvas.rect(486, y, 2, 2, t["cell"])
        canvas.text("before that", 504, 46, t["muted"])
        for index, entry in enumerate(earlier):
            y = 72 + index * 28
            canvas.bitmap(NOTE, 504, y - 1, 2, t["series"][index % len(t["series"])])
            end = 532 + canvas.text(fit(entry["title"], 270), 532, y, t["ink"])
            if 800 - end - 14 > 60:
                canvas.text(fit(entry["artist"], 800 - end - 14), end + 14, y, t["muted"])
    return canvas.render()


def pet_window(theme, stats):
    t = THEMES[theme]
    since = stats["days_since"]
    mood = "asleep" if since is None or since > 6 else "hungry" if since > 1 else "happy"
    last = {None: "never", 0: "today", 1: "yesterday"}.get(since, f"{since} days ago")
    fed = stats["fed"]
    canvas = window(theme, 824, 184, "pet.exe", f"A cat that eats my contributions. Mood: {mood}. Last fed: {last}. "
                    f"{stats['last_7']:,} contributions eaten in the last 7 days.")
    canvas.style = (
        # One pace is one sprite pixel every 0.2 seconds, thirty paces there and thirty back.
        ".walk{animation:walk 12s steps(30) infinite}@keyframes walk{50%{transform:translateX(180px)}}"
        ".east{animation:east 12s steps(1) infinite}@keyframes east{50%{opacity:0}}"
        ".west{opacity:0;animation:west 12s steps(1) infinite}@keyframes west{50%{opacity:1}}"
        ".step{animation:east .4s steps(1) infinite}.stride{opacity:0;animation:west .4s steps(1) infinite}"
        ".beat{animation:east 1.6s steps(1) infinite}"
        ".zzz{animation:zzz 2.4s steps(1) infinite both}@keyframes zzz{0%{opacity:0}40%{opacity:1}}" + STILL
    )
    cat = {"#": t["series"][0], "o": t["chip_ink"], "p": "#F27DB0", "n": "#9C4F7C", "k": "#9C4F7C"}
    floor = 154
    top = floor - 96

    canvas.rect(16, floor, 396, 2, t["line"])
    for x in range(22, 408, 12):
        canvas.rect(x, floor + 6, 4, 2, t["cell"])
    canvas.sprite(BOWL_FULL if mood == "happy" else BOWL_EMPTY, 356, floor - 24, 4,
                  {"#": t["series"][1], "p": t["series"][5]})
    canvas.sprite(YARN, 196, floor - 28, 4, {"#": t["series"][2], "k": mix(t["series"][2], t["chip_ink"], 0.35)})
    canvas.rect(224, floor - 4, 20, 4, t["series"][2])  # the loose end
    if mood == "happy":  # walks up and down the room
        canvas.begin(' class="walk"')
        for facing, frames, heart in (("east", (CAT_WALK_A, CAT_WALK_B), 122),
                                      ("west", (mirrored(CAT_WALK_A), mirrored(CAT_WALK_B)), 8)):
            canvas.begin(f' class="{facing}"')
            canvas.sprite(frames[0], 24, top, 6, cat, ' class="step"')
            canvas.sprite(frames[1], 24, top, 6, cat, ' class="stride"')
            canvas.bitmap(HEART, 24 + heart, top - 16, 2, t["accent"], ' class="beat"')
            canvas.end()
        canvas.end()
    elif mood == "hungry":  # waits at the empty bowl
        canvas.sprite(CAT_SIT, 250, top, 6, cat)
        canvas.text("feed me", 298, top - 18, t["muted"], anchor="middle")
    else:
        canvas.sprite(CAT_SLEEP, 40, top, 6, cat)
        for index, (letter, x, y) in enumerate([("z", 116, 72), ("z", 132, 56), ("Z", 150, 36)]):
            canvas.begin(f' class="zzz" style="animation-delay:{index * 0.5}s"')
            canvas.text(letter, x, y, t["muted"], scale=2 + index // 2)
            canvas.end()

    canvas.text("It eats my contributions", 440, 44, t["muted"])
    lines(canvas, [(None, "Mood", mood), (None, "Last fed", last),
                   (None, "Eaten in the last 7 days", f"{stats['last_7']:,}")], 70, 440, 800, 26)
    start = 440 + canvas.text("Fed days", 440, 148, t["ink"]) + 14
    for index, day in enumerate(fed):
        canvas.rect(start + index * 16, 149, 12, 12, t["accent"] if day else t["cell"])
    canvas.text(f"{sum(fed)} of {len(fed)}", 800, 148, t["accent"], anchor="end")
    return canvas.render()


def city_window(theme, stats):
    """A skyline: one building per week, as tall as the week was busy, with a lit window per active day."""
    t = THEMES[theme]
    weeks = stats["weeks"]
    totals = [sum(day["contributionCount"] for day in week["contributionDays"]) for week in weeks]
    active = [sum(1 for day in week["contributionDays"] if day["contributionCount"]) for week in weeks]
    peak = max(totals, default=0)
    busiest = totals.index(peak) if peak else None
    floors = [max(-(-days // 2), 1 + round(15 * (count / peak) ** 0.5)) if count else 0
              for count, days in zip(totals, active)]
    canvas = window(theme, 824, 272, "contribution city - last 12 months",
                    f"A skyline with one building per week of the last 12 months. The busiest week had {peak:,} contributions.")
    canvas.style = (
        ".twinkle{animation:twinkle 2.4s steps(1) infinite}@keyframes twinkle{60%{opacity:.25}}"
        ".flick{animation:flick 5s steps(1) infinite}@keyframes flick{90%{opacity:.3}95%{opacity:1}}" + STILL
    )
    rng, stars = random.Random(11), random.Random(5)
    ground, storey = 204, 8
    left = (820 - (len(weeks) * 14 - 2)) // 2
    right = left + len(weeks) * 14 - 2

    # The sky: a glow at the horizon, then the moon over the quiet end of the year, or the setting sun.
    for index, colour in enumerate(t["sky"]):
        canvas.rect(2, ground - 96 + index * 48, 816, 48, colour)
    west = busiest is None or busiest >= len(weeks) / 2  # the half that has no flag in it
    if theme == "dark":
        for _ in range(34):
            x, y = 12 + 2 * int(stars.random() * 398), 38 + 2 * int(stars.random() * 50)
            canvas.rect(x, y, 2, 2, t["ink"], f' opacity=".6" class="twinkle" style="animation-delay:-{stars.random() * 2.4:.1f}s"'
                        if stars.random() < 0.4 else ' opacity=".6"')
        canvas.bitmap(MOON_BIG, 64 if west else 720, 44, 3, t["orb"])
    else:
        canvas.bitmap(disc(10)[:13], 60 if west else 680, ground - 52, 4, t["orb"])

    lit, dark = [], []
    for index, height in enumerate(floors):
        x = left + index * 14
        if not height:
            if rng.random() < 0.45:  # nothing was built this week, so something grew
                canvas.sprite(TREE, x, ground - 14, 2, {"#": t["series"][2], "k": t["towers"][0]})
            continue
        top = ground - height * storey
        body = t["towers"][int(rng.random() * len(t["towers"]))]
        canvas.rect(x, top, 12, height * storey, body)
        roof = rng.random()
        if index == busiest:
            canvas.sprite(FLAG, x + 5, top - 12, 2, {"k": t["ink"], "#": t["accent"]})
            label = f"busiest week: {peak:,}"
            width = text_width(label) * 2
            canvas.text(label, min(max(x + 6 - width // 2, left), right - width), top - 34, t["accent"])
        elif roof < 0.3:
            canvas.rect(x + 5, top - 8, 2, 8, body)
        elif roof < 0.6:
            canvas.rect(x + 2, top - 4, 8, 4, body)
        slots = [(x + 2 + column * 5, top + 2 + level * storey) for level in range(height) for column in range(2)]
        order = sorted(range(len(slots)), key=lambda _: rng.random())
        for place, slot in enumerate(order):
            wx, wy = slots[slot]
            if place >= active[index]:
                dark.append(f"M{wx} {wy}h3v4h-3z")
            elif rng.random() < 0.12:  # a few windows flicker
                canvas.rect(wx, wy, 3, 4, t["glow"], f' class="flick" style="animation-duration:{3 + rng.random() * 5:.1f}s;'
                                                      f'animation-delay:-{rng.random() * 5:.1f}s"')
            else:
                lit.append(f"M{wx} {wy}h3v4h-3z")
    canvas.path("".join(dark), t["pane"])
    canvas.path("".join(lit), t["glow"])

    canvas.rect(left - 12, ground, right - left + 24, 2, t["line"])
    canvas.rect(left - 12, ground + 2, right - left + 24, 2, t["shadow"])
    month = None
    for index, week in enumerate(weeks):
        first = datetime.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != month and index < len(weeks) - 2:
            if month is not None or first.day <= 7:
                canvas.text(first.strftime("%b"), left + index * 14, ground + 12, t["muted"])
            month = first.month
    canvas.text("One building is one week, lit windows are active days", 40, ground + 36, t["muted"])
    return canvas.render()


def skills(theme):
    t = THEMES[theme]
    chips = [(label, group) for group, labels in enumerate(SKILLS) for label in labels]
    inner, gap, height = 780, 8, 26
    lines, line, used = [], [], 0
    for label, group in chips:
        width = text_width(label) * 2 + 24
        if line and used + gap + width > inner:
            lines.append((line, used))
            line, used = [], 0
        used += (gap if line else 0) + width
        line.append((label, group, width))
    lines.append((line, used))

    title = "Skills: " + ", ".join(label for label, _ in chips)
    canvas = window(theme, 824, 28 + 16 + len(lines) * (height + gap) - gap + 16 + 4, "skills", title)
    for row, (line, used) in enumerate(lines):
        x = (820 - used) // 2
        y = 44 + row * (height + gap)
        for label, group, width in line:
            canvas.path(stepped(x, y, width, height), t["series"][group])
            canvas.text(label, x + 12, y + 6, t["chip_ink"])
            x += width + gap
    return canvas.render()


ROWS = 8        # every list window is this many lines tall, so that neighbours line up
PITCH = 28


def list_window(theme, name, title):
    return window(theme, 410, 28 + 16 + ROWS * PITCH - 14 + 14 + 4, name, title)


def rows_window(theme, name, rows):
    """A window of label and value lines joined by a dotted leader."""
    title = f"{name}: " + ", ".join(f"{label} {value}" for label, value in rows)
    canvas = list_window(theme, name, title)
    t = canvas.t
    for index, (label, value) in enumerate(rows):
        y = 44 + index * PITCH
        canvas.bitmap(HEART, 16, y, 2, t["series"][index % len(t["series"])])
        start = 40 + canvas.text(label, 40, y, t["ink"])
        end = 390 - canvas.text(value, 390, y, t["accent"], anchor="end")
        for x in range(start + 8, end - 6, 6):
            canvas.rect(x, y + 10, 2, 2, t["cell"])
    return canvas.render()


def activity_window(theme, stats):
    average = stats["total"] / stats["active_days"] if stats["active_days"] else 0
    busiest = f"{stats['best_day']} ({stats['best_date']})" if stats["best_day"] else "0"
    return rows_window(theme, "activity - last 12 months", [
        ("Contributions", f"{stats['total']:,}"),
        ("In the last 30 days", f"{stats['last_30']:,}"),
        ("In the last 7 days", f"{stats['last_7']:,}"),
        ("Active days", f"{stats['active_days']} of {stats['days']}"),
        ("Days in a row now", str(stats["current_streak"])),
        ("Most days in a row", str(stats["longest_streak"])),
        ("Most in one day", busiest),
        ("Average per active day", f"{average:.1f}"),
    ])


def totals_window(theme, stats):
    return rows_window(theme, "totals - all time", [
        ("Commits", f"{stats['commits']:,}"),
        ("Lines of code added", f"+{short(stats['added'])}"),
        ("Lines of code removed", f"-{short(stats['removed'])}"),
        ("Pull requests opened", f"{stats['pull_requests']:,}"),
        ("Stars on my repos", f"{stats['stars']:,}"),
        ("Public repos", str(stats["public_repos"])),
        ("Private repos", str(stats["private_repos"])) if stats["private"]
        else ("Size of all repos", f"{stats['storage'] / 1024:.0f} MB"),
        ("On GitHub since", stats["since"]),
    ])


def bars_window(theme, name, rows, cells, left):
    """A window of name, cell bar and value lines. Rows are (label, size, value)."""
    title = f"{name}: " + ", ".join(f"{label} {value}" for label, _, value in rows)
    canvas = list_window(theme, name, title)
    t = canvas.t
    peak = max((size for _, size, _ in rows), default=0) or 1
    for index, (label, size, value) in enumerate(rows):
        y = 44 + index * PITCH
        colour = t["series"][index % len(t["series"])]
        canvas.rect(16, y + 2, 10, 10, colour)
        canvas.text(label, 36, y, t["ink"])
        lit = max(1, round(cells * size / peak))
        for cell in range(cells):
            canvas.rect(left + cell * 10, y + 1, 8, 12, colour if cell < lit else t["cell"])
        canvas.text(value, 390, y, t["accent"], anchor="end")
    return canvas.render()


def languages_window(theme, stats):
    sizes = stats["languages"]
    everything = sum(sizes.values())
    top = sorted(sizes, key=lambda name: sizes[name], reverse=True)[:ROWS]
    rows = [(LANGUAGE_LABEL.get(name) or name, sizes[name], share(sizes[name], everything)) for name in top]
    return bars_window(theme, "languages - share of code", rows, 14, 164)


def repos_window(theme, stats):
    rows = [(name if len(name) <= 16 else name[:14] + "..", count, f"{count:,}") for name, count in stats["repos"][:ROWS]]
    return bars_window(theme, "top repos - my commits", rows, 9, 236)


def columns(canvas, values, left, top, width, gap, colours):
    """Draws a column chart out of stacked cells, ten cells for the largest value."""
    t = canvas.t
    peak = max(values) or 1
    for index, value in enumerate(values):
        lit = max(1, round(10 * value / peak)) if value else 0
        for cell in range(10):
            canvas.rect(left + index * (width + gap), top + (9 - cell) * 8, width, 6,
                        colours[index] if cell < lit else t["cell"])


def lines(canvas, rows, top, left=16, right=390, pitch=22):
    """Label and value lines joined by a dotted leader. Rows are (colour or None, label, value)."""
    t = canvas.t
    for index, (colour, label, value) in enumerate(rows):
        y = top + index * pitch
        if colour:
            canvas.rect(left, y + 2, 10, 10, colour)
        indent = left + 20 if colour else left
        start = indent + canvas.text(label, indent, y, t["ink"])
        end = right - canvas.text(value, right, y, t["accent"], anchor="end")
        for x in range(start + 8, end - 6, 6):
            canvas.rect(x, y + 10, 2, 2, t["cell"])


def hours_window(theme, stats):
    by_hour = stats["by_hour"]
    everything = sum(by_hour)
    totals = [sum(by_hour[start:start + 6]) for _, start, _ in PERIODS]
    busiest = max(range(4), key=lambda index: totals[index])
    summary = ", ".join(f"{name} {share(total, everything)}" for (name, _, _), total in zip(PERIODS, totals))
    canvas = window(theme, 410, 284, f"commits by hour - UTC+{UTC_OFFSET}", f"Commits by hour, UTC+{UTC_OFFSET}: {summary}")
    t = canvas.t
    colours = [t["series"][1], t["series"][3], t["series"][0], t["series"][5]]

    canvas.bitmap(MOON if busiest in (0, 3) else SUN, 16, 44, 2, t["accent"])
    canvas.text(PERIODS[busiest][2], 40, 44, t["ink"])
    columns(canvas, by_hour, 36, 72, 12, 2, [colours[hour // 6] for hour in range(24)])
    for hour in (0, 6, 12, 18):
        canvas.text(f"{hour:02d}:00", 36 + hour * 14, 156, t["muted"])
    lines(canvas, [
        (colours[index], f"{name}, {start:02d}:00-{start + 6:02d}:00", share(total, everything))
        for index, ((name, start, _), total) in enumerate(zip(PERIODS, totals))
    ], 184)
    return canvas.render()


def week_window(theme, stats):
    by_weekday = stats["by_weekday"]
    everything = sum(by_weekday)
    busiest = max(range(7), key=lambda day: by_weekday[day])
    summary = ", ".join(f"{name} {count}" for name, count in zip(WEEKDAYS, by_weekday))
    canvas = window(theme, 410, 284, "commits by weekday", f"Commits by weekday: {summary}")
    t = canvas.t

    canvas.bitmap(HEART, 16, 44, 2, t["accent"])
    canvas.text(f"Most productive on {WEEKDAYS[busiest]}", 40, 44, t["ink"])
    colours = [t["accent"] if day == busiest else t["series"][1] for day in range(7)]
    columns(canvas, by_weekday, 27, 90, 40, 12, colours)
    for day in range(7):
        x = 27 + day * 52 + 20
        canvas.text(short(by_weekday[day]), x, 70, t["accent"] if day == busiest else t["muted"], anchor="middle")
        canvas.text(WEEKDAYS[day][:3], x, 174, t["ink"] if day == busiest else t["muted"], anchor="middle")
    weekend = by_weekday[5] + by_weekday[6]
    lines(canvas, [
        (None, "Weekdays, Mon-Fri", share(everything - weekend, everything)),
        (None, "Weekends, Sat-Sun", share(weekend, everything)),
        (None, "Commits counted", f"{everything:,}"),
    ], 206)
    return canvas.render()


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    out.mkdir(parents=True, exist_ok=True)

    keys = [os.environ.get(name) for name in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN")]
    music = listening(*keys) if all(keys) else {"state": "offline"}
    if music and music["state"] == "busy":
        music = None
    if sys.argv[2:] == ["spotify"]:
        if music is None:
            print("Spotify did not answer, the card stays as it was")
            return
        for theme in THEMES:
            (out / f"spotify-{theme}.svg").write_text(spotify_window(theme, music), encoding="utf-8")
        print(f"Wrote the Spotify card to {out}/: {music['state']}")
        return

    personal = os.environ.get("STATS_TOKEN")
    token = personal or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("Set GITHUB_TOKEN to a token that can read public data.")

    user, commits = fetch(token, private=bool(personal))
    stats = collect(user, commits, private=bool(personal))
    season = SEASONS.get(datetime.now(timezone.utc).month)
    for theme in THEMES:
        cards = {
            "hero": hero(theme, stats, season),
            "pet": pet_window(theme, stats),
            "city": city_window(theme, stats),
            "skills": skills(theme),
            "activity": activity_window(theme, stats),
            "totals": totals_window(theme, stats),
            "languages": languages_window(theme, stats),
            "repos": repos_window(theme, stats),
            "hours": hours_window(theme, stats),
            "week": week_window(theme, stats),
        }
        for index, (label, picture) in enumerate(DESKTOP):
            cards[f"icon-{label.lower()}"] = icon(theme, label, picture, index)
        cards["spotify"] = spotify_window(theme, music or {"state": "offline"})
        for name, content in cards.items():
            (out / f"{name}-{theme}.svg").write_text(content, encoding="utf-8")
    print(f"Wrote the cards to {out}/ from {len(commits)} commits")


if __name__ == "__main__":
    main()
