"""Sync public pull requests into the marked section of this profile."""

import json
import re
import subprocess
from pathlib import Path

LOGIN = "KrysT4L75"
START = "<!-- external-prs:start -->"
END = "<!-- external-prs:end -->"
SEARCH_URL = (
    "https://github.com/search?q=is%3Apr+is%3Apublic+"
    f"author%3A{LOGIN}+-user%3A{LOGIN}&type=pullrequests"
)
LABELS = {"MERGED": "🟣 Merged", "OPEN": "🟢 Open", "DRAFT": "⚪ Draft", "CLOSED": "🔴 Closed"}
QUERY = """
query($login: String!, $endCursor: String) {
  user(login: $login) {
    pullRequests(first: 100, after: $endCursor, orderBy: {field: CREATED_AT, direction: DESC}) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        url title state isDraft createdAt mergedAt closedAt
        author { login }
        repository { visibility owner { login } }
      }
    }
  }
}
"""

# Optional handwritten descriptions. New PRs use their public titles.
DESCRIPTIONS = {
    "https://github.com/mchittineni/bengaluru-traffic/pull/60":
        "Calculate peak delay across individual traffic queues",
    "https://github.com/quangshuynh/steam-value-lookup/pull/12":
        "Handle malformed Steam profiles without a server error",
    "https://github.com/groupsum/portwyrm/pull/64":
        "Test JSON input from files and the command line",
    "https://github.com/i2mint/stream2py/pull/51":
        "Let readers finish when a stream ends",
    "https://github.com/AkaruiYami/syFinance/pull/75":
        "Add editable priorities to wishlist items",
    "https://github.com/arobirosa/learn-bulgarian-flashcard-creator/pull/28":
        "Show translation notes as plain text",
    "https://github.com/swapnanil/vectr/pull/7":
        "Skip empty prompts when no notes match",
    "https://github.com/tenalisriharsha/chaos-kit/pull/39":
        "Distinguish invalid Prometheus URLs from invalid JSON",
    "https://github.com/egfanboy/mediapire-common/pull/13":
        "Let individual routes opt out of CORS headers while preserving preflight handling.",
    "https://github.com/brokeyourbike/clearbank-api-client-go/pull/66":
        "Check an API token with `GET /v1/Test` without signing a request body.",
    "https://github.com/andersmarkendahl/satellit/pull/12":
        "Detect collisions with moons so rockets can’t fly through them.",
    "https://github.com/nyetwurk/rait/pull/70":
        "Limit “Replace All in Tabs” to bookmark folders and leave tabs open for empty folders.",
}


def fetch_pages():
    result = subprocess.check_output([
        "gh", "api", "graphql", "--paginate", "--slurp",
        "-f", f"login={LOGIN}", "-f", f"query={QUERY}",
    ])
    return json.loads(result)


def external_prs(pages):
    if not pages:
        raise ValueError("No GitHub response")
    seen = set()
    prs = []
    for page in pages:
        if page.get("errors"):
            raise ValueError("GitHub returned partial data")
        connection = page["data"]["user"]["pullRequests"]
        for pr in connection["nodes"]:
            repo = pr["repository"]
            seen.add(pr["url"])
            if (
                repo["visibility"] == "PUBLIC"
                and repo["owner"]["login"].casefold() != LOGIN.casefold()
                and pr["author"]["login"].casefold() == LOGIN.casefold()
            ):
                prs.append(pr)
    if connection["pageInfo"]["hasNextPage"] or len(seen) != connection["totalCount"]:
        raise ValueError("Incomplete pull request history")
    if not prs:
        raise ValueError("Unexpected empty result, keeping the previous table")
    # Keep the most recent merges first within their group, even for older PRs.
    return sorted(prs, key=lambda pr: (
        pr["mergedAt"] or pr["closedAt"] or pr["createdAt"], pr["url"]
    ), reverse=True)


def status(pr):
    if pr["mergedAt"]:
        return "MERGED"
    if pr["state"] == "OPEN" and pr["isDraft"]:
        return "DRAFT"
    return pr["state"]


def plain_title(title):
    # Keep arbitrary titles in a single Markdown cell, including pipes and HTML.
    text = " ".join(title.split())
    return re.sub(r"[^\w\s.,:;?!'/-]", lambda m: f"&#{ord(m[0])};", text)


def table(prs):
    rows = ["| Pull request | Status | Change |", "| :--- | :--- | :--- |"]
    for pr in prs:
        url = pr["url"]
        match = re.fullmatch(r"https://github\.com/[\w-]+/([\w.-]+)/pull/(\d+)", url)
        if not match:
            raise ValueError("Unexpected GitHub PR URL")
        repo, number = match.groups()
        change = DESCRIPTIONS.get(url) or plain_title(pr["title"])
        rows.append(f"| [{repo} #{number}]({url}) | {LABELS[status(pr)]} | {change} |")
    return "\n".join(rows)


def update(readme, prs):
    if (
        readme.count(START) != 1
        or readme.count(END) != 1
        or readme.index(END) < readme.index(START)
    ):
        raise ValueError("Missing or ambiguous README markers")
    groups = {key: [] for key in LABELS}
    for pr in prs:
        groups[status(pr)].append(pr)
    ordered = [pr for group in groups.values() for pr in group]
    count = len(ordered)
    summary = "View 1 pull request" if count == 1 else f"View all {count} pull requests"
    content = (
        f"<details>\n<summary>{summary}</summary>\n\n"
        f"{table(ordered)}\n\n"
        f"[Browse pull requests on GitHub →]({SEARCH_URL})\n\n"
        "</details>"
    )
    before = readme.split(START)[0]
    after = readme.split(END)[1]
    return f"{before}{START}\n\n{content}\n\n{END}{after}"


if __name__ == "__main__":
    path = Path("README.md")
    current = path.read_bytes().decode("utf-8")
    prs = external_prs(fetch_pages())
    updated = update(current, prs)
    if current != updated:
        path.write_bytes(updated.encode("utf-8"))
    print(f"{len(prs)} public external PRs. README {'updated' if current != updated else 'unchanged'}.")
