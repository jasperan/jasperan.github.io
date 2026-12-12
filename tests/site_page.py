"""Parsing helpers shared by the static-page tests. Stdlib only."""
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_NUMBER_WORDS = {
    word: n
    for n, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen twenty".split()
    )
}


def number_from_word(text):
    """'Eleven' -> 11, '11' -> 11."""
    text = text.strip().lower()
    if text.isdigit():
        return int(text)
    if text in _NUMBER_WORDS:
        return _NUMBER_WORDS[text]
    raise ValueError(f"not a number: {text!r}")


def classes(attrs):
    return attrs.get("class", "").split()


def strip_css_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


class Page(HTMLParser):
    """Every element, inline script and inline style of one HTML file, in document order."""

    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = Path(path)
        self.text = self.path.read_text(encoding="utf-8")
        self.elements = []  # (tag, attrs, line)
        self.head = []  # (tag, attrs, line) of the elements that start before </head>
        self.scripts = []  # (attrs, source)
        self.styles = []  # source
        self._raw = None
        self._in_head = True
        self.feed(self.text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = {name: value or "" for name, value in attrs}
        element = (tag, attrs, self.getpos()[0])
        self.elements.append(element)
        if self._in_head:
            self.head.append(element)
        if tag in ("script", "style"):
            self._raw = (tag, attrs, [])

    def handle_data(self, data):
        if self._raw:
            self._raw[2].append(data)

    def handle_endtag(self, tag):
        if tag == "head":
            self._in_head = False
        if self._raw and self._raw[0] == tag:
            kind, attrs, chunks = self._raw
            source = "".join(chunks)
            if kind == "script":
                self.scripts.append((attrs, source))
            else:
                self.styles.append(source)
            self._raw = None

    def find(self, tag, **wanted):
        """Attribute dicts of every <tag> whose attributes include all of `wanted`."""
        return [
            attrs
            for name, attrs, _ in self.elements
            if name == tag and all(attrs.get(k) == v for k, v in wanted.items())
        ]

    def with_class(self, tag, token):
        return [attrs for name, attrs, _ in self.elements if name == tag and token in classes(attrs)]
