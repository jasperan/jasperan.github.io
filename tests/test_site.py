"""Static checks for the live page (index.html) and the files that describe the repo.

Stdlib only: no network, no browser, no build step.
Run: python3 -m unittest discover -s tests
"""
import base64
import json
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

from site_page import ROOT, Page, strip_css_comments

INDEX = ROOT / "index.html"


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

    def test_images_fonts_and_films_exist(self):
        refs = [attrs[key] for tag, attrs, _ in self.page.elements if tag != "a"
                for key in ("src", "href", "poster") if attrs.get(key)]
        refs += re.findall(r"url\(\s*[\"']?([^)\"']+)", strip_css_comments("\n".join(self.page.styles)))
        refs += [f"assets/memory/{name}" for name in ("vocab.txt", "table.bin")]
        local = [ref for ref in refs if not ref.startswith(("https://", "data:", "#"))]
        self.assertEqual([ref for ref in local if not (ROOT / ref).is_file()], [])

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
        rows = [attrs["data-cat"].split() for attrs in self.page.with_class("a", "proj-row")]
        chips = {name: int(count) for name, count in
                 re.findall(r'data-filter="(\w+)"[^>]*>[^<]*<span>(\d+)</span>', self.page.text)}
        self.assertEqual(chips.pop("all"), len(rows))
        self.assertEqual(chips, {c: sum(c in row for row in rows) for c in {c for row in rows for c in row}})


class MemoryTest(unittest.TestCase):
    """index.html carries its own vectors. When one of these fails: uv run tools/build_memory.py"""

    @classmethod
    def setUpClass(cls):
        cls.page = Page(INDEX)
        cls.memory = json.loads(next(src for attrs, src in cls.page.scripts if attrs.get("id") == "memory"))

    def test_every_item_on_the_page_has_a_row(self):
        items = [attrs["data-m"] for _, attrs, _ in self.page.elements if "data-m" in attrs]
        self.assertEqual(self.memory["ids"], items)
        self.assertEqual(len(base64.b64decode(self.memory["rows"])), len(items) * 256)

    def test_every_suggested_question_is_stored(self):
        tries = re.findall(r"<button[^>]*data-try>([^<]+)<", self.page.text)
        self.assertEqual(list(self.memory["asked"]), tries)
        self.assertIn(self.memory["first"], tries)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_browser_embeds_like_the_model_that_made_the_rows(self):
        result = subprocess.run(["node", str(ROOT / "tests" / "embed.mjs")], capture_output=True, text=True, check=True)
        for question, similarity in json.loads(result.stdout).items():
            self.assertGreater(similarity, 0.97, question)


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
