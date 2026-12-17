#!/usr/bin/env python3
"""Builds the profile cards as SVG, light and dark, from GitHub data. cards.py does the drawing.

Usage: GITHUB_TOKEN=... python3 build.py [out_dir]

GITHUB_TOKEN sees public repositories only. Set STATS_TOKEN to a personal token
that can read your private repositories to count those too: only totals are drawn.

Standard library only.
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cards import LOGIN, SEASONS, THEMES, UTC_OFFSET, every_card

# Notebooks are mostly cell output, so they count at a fraction of their size.
LANGUAGE_WEIGHT = {"Jupyter Notebook": 0.05}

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


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    out.mkdir(parents=True, exist_ok=True)

    personal = os.environ.get("STATS_TOKEN")
    token = personal or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("Set GITHUB_TOKEN to a token that can read public data.")

    user, commits = fetch(token, private=bool(personal))
    stats = collect(user, commits, private=bool(personal))
    season = SEASONS.get(datetime.now(timezone.utc).month)
    for theme in THEMES:
        for name, content in every_card(theme, stats, season).items():
            (out / f"{name}-{theme}.svg").write_text(content, encoding="utf-8")
    print(f"Wrote the cards to {out}/ from {len(commits)} commits")


if __name__ == "__main__":
    main()
