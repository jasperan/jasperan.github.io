"""The homepage must agree with itself about its talk count and declare its browser toolbar colour."""
import re
import unittest

from site_page import ROOT, Page, number_from_word, strip_css_comments

INDEX = ROOT / "index.html"
NUMBER = r"(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|\d+)"


class TalkCountTest(unittest.TestCase):
    def test_every_mention_of_the_talk_count_matches_the_talk_rows(self):
        page = Page(INDEX)
        rows = len(page.with_class("div", "talk-row"))
        text = page.text
        found = {
            "meta description": re.search(r'<meta name="description" content="[^"]*?\b(\d+) international talks', text),
            "hero stat": re.search(r">\s*(\d+)\s*</span>\s*<span[^>]*>\s*intl\. talks", text),
            "speaking intro": re.search(rf"\b{NUMBER} international stages", text, re.I),
            "sidebar figure": re.search(r"Past 24 months</div>\s*<div[^>]*>\s*(\d+)\s*</div>", text),
        }
        missing = [name for name, match in found.items() if match is None]
        self.assertEqual(missing, [], "talk count not found: update this test if the copy was reworded")
        counts = {name: number_from_word(match.group(1)) for name, match in found.items()}
        self.assertEqual(counts, {name: rows for name in found}, f"the page lists {rows} talk rows")


class ToolbarColourTest(unittest.TestCase):
    def test_theme_color_is_declared_once_in_the_head_and_matches_the_default_dark_background(self):
        page = Page(INDEX)
        in_head = [attrs for tag, attrs, _ in page.head if tag == "meta" and attrs.get("name") == "theme-color"]
        in_page = page.find("meta", name="theme-color")
        self.assertEqual((len(in_head), len(in_page)), (1, 1), "exactly one <meta name=theme-color>, in <head>")
        css = strip_css_comments("\n".join(page.styles))
        dark = re.search(r':root\[data-theme="dark"\]\s*\{([^}]*)\}', css).group(1)
        background = re.search(r"--bg\s*:\s*(#[0-9a-fA-F]{6})", dark).group(1)
        self.assertTrue(page.find("html", **{"data-theme": "dark"}), "dark must be the static default theme")
        self.assertEqual(in_head[0].get("content", "").lower(), background.lower())


if __name__ == "__main__":
    unittest.main()
