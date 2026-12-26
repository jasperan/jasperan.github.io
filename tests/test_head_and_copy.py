"""The homepage must agree with itself about its counts and declare its browser toolbar colour."""
import re
import unittest

from site_page import ROOT, Page, classes, number_from_word, strip_css_comments

INDEX = ROOT / "index.html"
NUMBER = r"(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|\d+)"


class CountTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = Page(INDEX)

    def count(self, pattern):
        match = re.search(pattern, self.page.text, re.I)
        self.assertIsNotNone(match, f"{pattern} not found: update this test if the copy was reworded")
        return number_from_word(match.group(1))

    def test_every_mention_of_the_talk_count_matches_the_talk_rows(self):
        rows = sum("talk-row" in classes(attrs) for _, attrs, _ in self.page.elements)
        self.assertEqual(self.count(r'<meta name="description" content="[^"]*?\b(\d+) conference stages'), rows)
        self.assertEqual(self.count(rf"<h2>{NUMBER} stages in six countries"), rows)

    def test_every_mention_of_the_memory_count_matches_the_page(self):
        memories = sum("data-m" in attrs for _, attrs, _ in self.page.elements)
        self.assertEqual(self.count(r"It holds (\d+) projects"), memories)
        self.assertEqual(self.count(r'og:description" content="(\d+) projects'), memories)


class ToolbarColourTest(unittest.TestCase):
    def test_theme_color_is_declared_once_in_the_head_and_matches_the_default_light_background(self):
        page = Page(INDEX)
        in_head = [attrs for tag, attrs, _ in page.head if tag == "meta" and attrs.get("name") == "theme-color"]
        in_page = page.find("meta", name="theme-color")
        self.assertEqual((len(in_head), len(in_page)), (1, 1), "exactly one <meta name=theme-color>, in <head>")
        css = strip_css_comments("\n".join(page.styles))
        light = re.search(r':root\[data-theme="light"\]\s*\{([^}]*)\}', css).group(1)
        background = re.search(r"--paper\s*:\s*(#[0-9a-fA-F]{6})", light).group(1)
        self.assertTrue(page.find("html", **{"data-theme": "light"}), "light must be the static default theme")
        self.assertEqual(in_head[0].get("content", "").lower(), background.lower())


if __name__ == "__main__":
    unittest.main()
