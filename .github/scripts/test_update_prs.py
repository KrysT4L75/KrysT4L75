import unittest

from update_prs import END, LOGIN, START, external_prs, update


def pr(number, owner="other", visibility="PUBLIC", **changes):
    return {
        "author": {"login": LOGIN},
        "url": f"https://github.com/{owner}/app/pull/{number}",
        "repository": {"owner": {"login": owner}, "visibility": visibility},
        "title": "Fix scrolling",
        "state": "OPEN",
        "isDraft": False,
        "createdAt": "2025-01-01T00:00:00Z",
        "mergedAt": None,
        "closedAt": None,
        **changes,
    }


def page(nodes, total=None, more=False):
    return {"data": {"user": {"pullRequests": {
        "nodes": nodes,
        "totalCount": len(nodes) if total is None else total,
        "pageInfo": {"hasNextPage": more},
    }}}}


class ProfileTests(unittest.TestCase):
    template = f"Intro\n{START}\nOld table\n{END}\nFooter"

    def test_public_external_authored_only_across_pages(self):
        results = external_prs([
            page([pr(1, LOGIN.lower()), pr(2, visibility="PRIVATE")], 5, True),
            page([pr(3, author={"login": "someone"}), pr(4, visibility="INTERNAL"), pr(5)], 5),
        ])
        self.assertEqual(results, [pr(5)])

    def test_new_pr_and_merge_update_in_place(self):
        old = update(self.template, [pr(1)])
        merged = pr(1, state="MERGED", mergedAt="2026-06-02T01:00:00Z")
        new = pr(2, createdAt="2026-06-01T01:00:00Z")
        prs = external_prs([page([new, merged, pr(3, state="CLOSED"), pr(4, isDraft=True)])])
        result = update(old, prs)
        self.assertTrue(result.startswith(f"Intro\n{START}"))
        self.assertTrue(result.endswith(f"{END}\nFooter"))
        self.assertLess(result.index(merged["url"]), result.index(new["url"]))
        self.assertEqual(result.count(merged["url"]), 1)
        for label in ("Merged", "Open", "Closed", "Draft"):
            self.assertEqual(result.count(label), 1)
        self.assertEqual(update(result, prs), result)

    def test_all_prs_share_one_collapsed_table(self):
        merged = [pr(i, state="MERGED") for i in range(6)]
        opened = [pr(100 + i) for i in range(4)]
        prs = [pr(200, state="CLOSED"), pr(201, isDraft=True)] + opened + merged
        result = update(self.template, prs)
        before, rest = result.split("<details>")
        inside, after = rest.split("</details>")
        self.assertNotIn("|", before + after)
        self.assertNotIn("github.com", before + after)
        self.assertIn("<summary>View all 12 pull requests</summary>\n\n|", inside)
        self.assertEqual(inside.count("| Pull request |"), 1)
        self.assertLess(inside.rindex("Merged"), inside.index("Open"))
        self.assertIn("https://github.com/search?", inside)
        for item in prs:
            self.assertEqual(inside.count(f'({item["url"]})'), 1)

    def test_one_pr_is_also_collapsed(self):
        result = update(self.template, [pr(1)])
        self.assertIn("<details>\n<summary>View 1 pull request</summary>", result)
        self.assertLess(result.index("<details>"), result.index(pr(1)["url"]))
        self.assertLess(result.index(pr(1)["url"]), result.index("</details>"))

    def test_only_drafts_and_closed_does_not_show_an_empty_table(self):
        result = update(self.template, [pr(1, isDraft=True), pr(2, state="CLOSED")])
        visible, more = result.split("<details>")
        self.assertNotIn("|", visible)
        self.assertIn("Draft", more)
        self.assertIn("Closed", more)

    def test_titles_cannot_add_rows_html_or_markers(self):
        result = update(self.template, [pr(1, title=f"Fix | x\n{END} ![image](https://example.org)")])
        self.assertEqual(result.count(END), 1)
        self.assertNotIn("![image]", result)
        self.assertEqual(next(s for s in result.splitlines() if "Fix" in s).count("|"), 4)

    def test_bad_pages_or_markers_stop_the_update(self):
        for pages in ([], [page([])], [page([pr(1)], 2)], [page([pr(1)], more=True)],
                      [{"errors": ["partial results"]}]):
            with self.assertRaises(ValueError):
                external_prs(pages)
        for text in ("Intro", self.template + START, END + START):
            with self.assertRaises(ValueError):
                update(text, [pr(1)])
