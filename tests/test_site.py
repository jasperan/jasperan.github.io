"""Static checks for the live page (index.html) and the files that describe the repo.

Stdlib only: no network, no browser, no build step.
Run: python3 -m unittest discover -s tests
"""
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from site_page import ROOT, Page, number_from_word, strip_css_comments

INDEX = ROOT / "index.html"
NUMBER = r"(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d+)"


class GitHubPagesLike(SimpleHTTPRequestHandler):
    """python3 -m http.server, minus directory listings (GitHub Pages answers 404 for a folder with no index.html)."""

    def log_message(self, *args):
        pass

    def list_directory(self, path):
        self.send_error(404, "no index.html")


class ServedPagesTest(unittest.TestCase):
    def test_live_page_and_archived_v1_are_served_at_the_urls_the_site_links_to(self):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def get(port, url_path):
            try:
                with opener.open(f"http://127.0.0.1:{port}{url_path}", timeout=10) as response:
                    return response.status, response.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as error:
                return error.code, ""

        with ThreadingHTTPServer(("127.0.0.1", 0), partial(GitHubPagesLike, directory=str(ROOT))) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                for url_path in ("/", "/v1/"):
                    with self.subTest(url_path=url_path):
                        status, body = get(server.server_address[1], url_path)
                        self.assertEqual(status, 200)
                        self.assertIn("<title>", body)
            finally:
                server.shutdown()


class LivePageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = Page(INDEX)

    def test_page_depends_on_no_local_files(self):
        """index.html is one self-contained file: inline CSS/JS, remote fonts, scripts and images."""
        local = []
        for tag, attrs, line in self.page.elements:
            if tag == "a":
                continue  # navigation links: test_local_links_resolve_to_files
            for key in ("src", "href", "poster", "data"):
                ref = attrs.get(key, "")
                if ref and not ref.startswith(("https://", "data:", "#")):
                    local.append(f"line {line}: <{tag} {key}={ref!r}>")
        css = strip_css_comments("\n".join(self.page.styles))
        for ref in re.findall(r"url\(\s*[\"']?([^)\"']+)", css):
            if not ref.startswith(("https://", "data:", "#", "%23")):
                local.append(f"css url({ref!r})")
        self.assertEqual(local, [], "inline it, or load it from an https:// URL")

    def test_local_links_resolve_to_files(self):
        broken = []
        for tag, attrs, line in self.page.elements:
            href = attrs.get("href", "")
            if tag != "a" or not href or re.match(r"(#|[a-z][a-z0-9+.-]*:)", href):
                continue
            target = ROOT / href.split("#")[0].split("?")[0].lstrip("/")
            if href.split("#")[0].split("?")[0].endswith("/") or target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                broken.append(f"line {line}: {href} -> {target.relative_to(ROOT)} does not exist")
        self.assertEqual(broken, [])

    def test_in_page_anchors_point_at_existing_unique_ids(self):
        ids = [attrs["id"] for _, attrs, _ in self.page.elements if "id" in attrs]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        missing = sorted(
            {
                attrs["href"]
                for tag, attrs, _ in self.page.elements
                if tag == "a" and len(attrs.get("href", "")) > 1 and attrs["href"].startswith("#")
                and attrs["href"][1:] not in ids
            }
        )
        self.assertEqual({"duplicate ids": duplicates, "anchors without a target": missing},
                         {"duplicate ids": [], "anchors without a target": []})

    def test_icon_sprite_references_resolve(self):
        symbols = {attrs["id"] for tag, attrs, _ in self.page.elements if tag == "symbol" and "id" in attrs}
        unresolved = []
        for tag, attrs, line in self.page.elements:
            if tag == "use":
                ref = attrs.get("href") or attrs.get("xlink:href") or ""
                if not ref.startswith("#") or ref[1:] not in symbols:
                    unresolved.append(f"line {line}: <use href={ref!r}> (sprite has {sorted(symbols)})")
        self.assertEqual(unresolved, [])

    def test_css_variables_in_use_are_defined_under_both_themes(self):
        css = strip_css_comments("\n".join(self.page.styles))
        define = re.compile(r"(--[\w-]+)\s*:")
        per_theme = {name: set(define.findall(body))
                     for name, body in re.findall(r':root\[data-theme="(dark|light)"\]\s*\{([^}]*)\}', css)}
        self.assertEqual(sorted(per_theme), ["dark", "light"], "expected one :root[data-theme=...] block per theme")
        shared = set(define.findall("\n".join(re.findall(r"(?:^|\})\s*(?::root|html)\s*\{([^}]*)\}", css))))
        reference = re.compile(r"var\(\s*(--[\w-]+)\s*\)")  # references with a fallback are always safe
        used = set(reference.findall(css))
        for attrs, source in self.page.scripts:
            if "tailwind.config" in source:  # colour tokens such as ink: 'var(--ink)'
                used |= set(reference.findall(source))
        undefined = {theme: sorted(used - shared - defined) for theme, defined in per_theme.items()
                     if used - shared - defined}
        self.assertEqual(undefined, {}, "a theme that lacks a variable renders that colour as nothing")

    def test_links_that_open_a_new_tab_carry_noopener(self):
        unsafe = [
            f"line {line}: {attrs.get('href')}"
            for tag, attrs, line in self.page.elements
            if tag == "a" and attrs.get("target") == "_blank" and "noopener" not in attrs.get("rel", "").split()
        ]
        self.assertEqual(unsafe, [])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_inline_scripts_are_syntactically_valid(self):
        failures = []
        with tempfile.TemporaryDirectory() as tmp:
            for n, (attrs, source) in enumerate(self.page.scripts):
                kind = attrs.get("type", "")
                if attrs.get("src") or kind not in ("", "text/javascript", "module"):
                    continue
                script = Path(tmp) / f"inline{n}{'.mjs' if kind == 'module' else '.js'}"
                script.write_text(source, encoding="utf-8")
                result = subprocess.run(["node", "--check", str(script)], capture_output=True, text=True)
                if result.returncode:
                    failures.append(f"inline script #{n}: {result.stderr.strip()[:400]}")
        self.assertEqual(failures, [], "one syntax error silently disables every script on the page")

    def test_filter_chips_and_project_rows_agree(self):
        rows = self.page.with_class("a", "proj-row")
        chips = {attrs["data-filter"] for attrs in self.page.with_class("button", "chip") if "data-filter" in attrs}
        categories = {c for attrs in rows for c in attrs.get("data-cat", "").split()}
        self.assertEqual(categories, chips - {"all"}, "every row category needs a chip and every chip needs rows")
        total = re.search(r'data-filter="all"[^>]*>\s*All\s*<span[^>]*>\s*(\d+)\s*</span>', self.page.text)
        if total:
            self.assertEqual(int(total.group(1)), len(rows), "the 'All' chip must show how many rows there are")

    def test_featured_blurb_counts_the_featured_cards(self):
        cards = self.page.with_class("a", "bento")
        blurb = re.search(rf"\b{NUMBER} I'd actually point someone to", self.page.text, re.I)
        self.assertIsNotNone(blurb, "featured blurb not found: update this test if it was reworded")
        self.assertEqual(number_from_word(blurb.group(1)), len(cards))


class ReadmeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_structure_table_lists_paths_that_exist(self):
        paths = []
        for line in self.readme.splitlines():
            if line.startswith("| `"):
                paths += re.findall(r"`([^`]+)`", line.split("|")[1])
        self.assertEqual([p for p in paths if not (ROOT / p).exists()], [])

    def test_readme_images_exist(self):
        images = re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", self.readme)
        local = [i for i in images if not re.match(r"[a-z][a-z0-9+.-]*:", i)]
        self.assertEqual([i for i in local if not (ROOT / i).is_file()], [])


if __name__ == "__main__":
    unittest.main()
