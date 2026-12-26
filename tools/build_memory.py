# /// script
# requires-python = ">=3.10"
# dependencies = ["model2vec==0.13.0", "scipy"]
# ///
"""Give index.html its memory: one 256-number row for every element with a data-m id.

Run it after adding or rewording a project, talk, article or course:

    uv run tools/build_memory.py

It rewrites the block between the memory:start and memory:end comments in index.html, and the
word table in assets/memory/ that lets the page embed a visitor's question in the browser.
"""
import base64
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
from model2vec import StaticModel
from scipy.cluster.hierarchy import leaves_list, linkage, optimal_leaf_ordering

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "index.html"
MODEL = "minishlab/potion-base-8M"
VOID = {"img", "br", "source", "input", "meta", "link"}


class Memories(HTMLParser):
    """Collects what every [data-m] element is about: title, paragraphs, data-about, and where it was."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found, self.questions = {}, []
        self.open, self.depth, self.trying, self.reading = None, 0, False, False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-m" in attrs:
            self.open, self.depth = attrs["data-m"], 0
            assert self.open not in self.found, f"two elements share data-m={self.open!r}"
            where = re.sub(r"([A-Z][a-z]{2} )?20\d\d", "", attrs["data-meta"])
            self.found[self.open] = [attrs["data-title"].replace("-", " ") + ".", attrs.get("data-about", ""), where]
            self.whole = "data-about" not in attrs
        if self.open and tag not in VOID:
            self.depth += 1
        if tag == "p":
            self.reading = attrs.get("class") != "small"
        self.trying = tag == "button" and "data-try" in attrs

    def handle_endtag(self, tag):
        if tag == "p":
            self.reading = False
        if self.open and tag not in VOID:
            self.depth -= 1
            if not self.depth:
                self.open = None

    def handle_data(self, data):
        if self.trying:
            self.questions.append(data.strip())
            self.trying = False
        elif self.open and self.whole and self.reading and data.strip():
            self.found[self.open].append(data.strip())


def main():
    page = PAGE.read_text(encoding="utf-8")
    parser = Memories()
    parser.feed(page)
    model = StaticModel.from_pretrained(MODEL)
    words = model.embedding

    def embed(text):
        row = words[model.tokenizer.encode(text, add_special_tokens=False).ids].mean(0)
        return row / np.linalg.norm(row)

    rows = np.stack([embed(" ".join(filter(None, parts))) for parts in parser.found.values()])
    # Put columns that rise and fall together next to each other. It changes the picture, not the ranking.
    columns = (rows - rows.mean(0)).T
    tree = optimal_leaf_ordering(linkage(columns, "average", metric="correlation"), columns, metric="correlation")
    order = leaves_list(tree)

    def pack(vectors):
        whole = np.round(vectors[..., order] / np.abs(vectors).max() * 127).astype(np.int8)
        return base64.b64encode(whole.tobytes()).decode()

    memory = {
        "first": parser.questions[0],
        "ids": list(parser.found),
        "rows": pack(rows),
        "asked": {q: pack(embed(q)) for q in parser.questions},
    }
    block = f'<script type="application/json" id="memory">{json.dumps(memory, ensure_ascii=False)}</script>'
    page, n = re.subn(
        r"(<!-- memory:start.*?-->\n).*?(\n<!-- memory:end -->)", lambda m: m[1] + block + m[2], page, flags=re.S
    )
    assert n == 1, "index.html needs exactly one memory:start / memory:end pair"
    PAGE.write_text(page, encoding="utf-8")

    # The word table: Latin word pieces only, 4 bits a number, low half of each byte first.
    vocab = model.tokenizer.get_vocab()
    keep = sorted((i, t) for t, i in vocab.items() if re.fullmatch(r"(##)?[!-~]+", t) and not t.startswith("[unused"))
    table = words[[i for i, _ in keep]][:, order]
    scale = np.quantile(np.abs(table), 0.999, axis=0).astype(np.float32) / 7
    cells = (np.clip(np.round(table / scale), -7, 7) + 8).astype(np.uint8)
    out = ROOT / "assets" / "memory"
    out.mkdir(parents=True, exist_ok=True)
    (out / "vocab.txt").write_text("\n".join(t for _, t in keep), encoding="utf-8")
    (out / "table.bin").write_bytes(scale.tobytes() + (cells[:, 0::2] | cells[:, 1::2] << 4).tobytes())
    print(f"{len(rows)} memories, {len(keep)} word pieces, {(out / 'table.bin').stat().st_size / 1e6:.1f} MB table")


if __name__ == "__main__":
    main()
