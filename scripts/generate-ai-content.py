#!/usr/bin/env python3
"""Generate the public AI-readable companion documents from allowlisted HTML.

Run python scripts/generate-ai-content.py after changing a public page.
Run with --check in CI; fails if a generated file is missing or out of date.
Only canonical pages in the XML sitemap are projected, never legacy/private routes.
"""
from __future__ import annotations
import argparse
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://www.lambertgroup.net"
# Exact public page allowlist; a newly published page needs a conscious review here.
PAGES = {
    "index.html": ("Home", "Services, positioning and delivery approach"),
    "services.html": ("Services", "Fractional IT project management, transformation and AI implementation"),
    "about.html": ("About Randy Lambert", "Professional identity, credentials and working principles"),
    "experience.html": ("Experience", "Public professional experience and delivery capabilities"),
    "cv/index.html": ("Professional CV", "Public qualifications and selected experience"),
    "insights.html": ("Insights", "Original project delivery perspectives"),
    "insight-project-health.html": ("Project health beyond the green dashboard", "Practical project health questions"),
    "insight-ai-pilot.html": ("From AI pilot to operational capability", "AI implementation and delivery discipline"),
    "contact.html": ("Contact", "Business inquiry channels and engagement information"),
}
GROUPS = [
    ("Consulting and identity", ["index.html", "services.html", "about.html", "experience.html", "cv/index.html"]),
    ("Insights", ["insights.html", "insight-project-health.html", "insight-ai-pilot.html"]),
    ("Contact", ["contact.html"]),
]
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
BLOCK = set("main section article div figure figcaption p h1 h2 h3 h4 h5 h6 ul ol li blockquote hr pre table dl dt dd".split())
OMIT = set("script style nav header footer noscript template form button input select textarea output".split())

@dataclass
class Node:
    tag: str
    attrs: dict[str, str | None] = field(default_factory=dict)
    children: list[Node | str] = field(default_factory=list)

class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.stack = [self.root]
    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break
    def handle_data(self, data):
        self.stack[-1].children.append(data)

def walk(node):
    yield node
    for child in node.children:
        if isinstance(child, Node):
            yield from walk(child)

def hidden(node):
    return node.tag in OMIT or "hidden" in node.attrs or node.attrs.get("aria-hidden") == "true"

def normalize(text):
    return re.sub(r"\s+", " ", text).strip()

def escape(text):
    # Preserve literal punctuation without creating unintended Markdown syntax.
    return text.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]").replace("*", "\\*").replace("_", "\\_").replace("<", "&lt;").replace(">", "&gt;")

def absolute(href, page):
    target = urlsplit(urljoin(ORIGIN + "/" + page, href))
    if target.scheme not in {"https", "http", "mailto", "tel"}:
        raise ValueError(f"Unsupported link scheme on {page}: {href}")
    if target.netloc.lower() == urlsplit(ORIGIN).netloc:
        clean_path = {"/index.html": "/", "/cv/index.html": "/cv/"}.get(target.path, target.path)
        target = target._replace(path=clean_path)
    return urlunsplit(target)

def inline(node, page):
    if isinstance(node, str):
        return escape(re.sub(r"\s+", " ", node))
    if hidden(node):
        return ""
    if node.tag == "br":
        return " "
    if node.tag == "img":
        return escape(node.attrs.get("alt") or "")
    content = "".join(inline(c, page) for c in node.children)
    if node.tag == "a" and node.attrs.get("href") and content.strip():
        label = normalize(content).strip("↗→← ")
        target = absolute(node.attrs["href"], page).replace("(", "%28").replace(")", "%29").replace(" ", "%20")
        return f"[{label}]({target})"
    if node.tag in {"strong", "b", "em", "i"} and content.strip():
        delimiter = "**" if node.tag in {"strong", "b"} else "*"
        # Preserve whitespace around emphasis for natural word boundaries.
        prefix = " " if content.startswith(" ") else ""
        suffix = " " if content.endswith(" ") else ""
        return prefix + delimiter + content.strip() + delimiter + suffix
    return content

def render(node, page):
    if hidden(node):
        if node.tag == "form":
            return ["Use the interactive engagement brief on the [public contact page](" + ORIGIN + "/contact.html)."]
        return []
    if node.tag in {"h1","h2","h3","h4","h5","h6","p","li","figcaption","blockquote"}:
        text = normalize(inline(node, page))
        if not text:
            return []
        if re.fullmatch(r"h[1-6]", node.tag):
            return ["#" * int(node.tag[1]) + " " + text]
        if node.tag == "blockquote":
            return ["> " + text]
        return [text]
    if node.tag in {"ul", "ol"}:
        return ["\n".join(f"{i}. {normalize(inline(c, page))}" if node.tag == "ol" else f"- {normalize(inline(c, page))}"
                         for i, c in enumerate((c for c in node.children if isinstance(c, Node) and c.tag == "li"), 1))]
    if node.tag == "img":
        alt = normalize(node.attrs.get("alt") or "")
        return [escape(alt)] if alt else []
    output, buffer = [], []
    def flush():
        value = normalize("".join(buffer))
        if value:
            output.append(value)
        buffer.clear()
    for child in node.children:
        if isinstance(child, Node) and (child.tag in BLOCK or child.tag in OMIT or child.tag == "img"):
            flush()
            output.extend(render(child, page))
        else:
            # Separate sibling cards' spans/links when markup has no whitespace.
            piece = inline(child, page)
            if isinstance(child, Node) and child.tag in {"span", "strong", "a"} and buffer and not "".join(buffer).endswith(" "):
                buffer.append(" ")
            buffer.append(piece)
    flush()
    return output

def canonical(page):
    return ORIGIN + ("/" if page == "index.html" else "/cv/" if page == "cv/index.html" else "/" + page)

def build():
    sitemap_urls = {e.text for e in ET.parse(ROOT / "sitemap.xml").findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")}
    expected = {canonical(p) for p in PAGES}
    if sitemap_urls != expected:
        raise ValueError("Public sitemap changed; review and update the explicit Markdown page allowlist.")
    docs = {}
    for page in PAGES:
        html = (ROOT / page).read_text(encoding="utf-8")
        parser = Parser()
        parser.feed(html)
        nodes = list(walk(parser.root))
        mains = [n for n in nodes if n.tag == "main"]
        titles = [normalize(inline(n, page)) for n in nodes if n.tag == "title"]
        descriptions = [n.attrs.get("content") for n in nodes if n.tag == "meta" and n.attrs.get("name") == "description"]
        canonical_tags = [n.attrs.get("href") for n in nodes if n.tag == "link" and n.attrs.get("rel") == "canonical"]
        if len(mains) != 1 or len(titles) != 1 or len(descriptions) != 1 or not descriptions[0] or canonical_tags != [canonical(page)]:
            raise ValueError(f"Missing or unexpected public page metadata: {page}")
        blocks = render(mains[0], page)
        if not blocks or not any(b.startswith("# ") for b in blocks):
            raise ValueError(f"No visible public heading: {page}")
        # One public H1 appears in the rendered body; metadata is not a second H1.
        text = f"Source: {canonical(page)}\n\n{escape(descriptions[0])}\n\n" + "\n\n".join(b for b in blocks if b.strip()) + "\n"
        if "\ufffd" in text or "PRIVATE PREVIEW" in text.upper():
            raise ValueError(f"Unexpected private or corrupted text: {page}")
        docs[str(Path(page).with_suffix(".md")).replace("\\", "/")] = text
    lines = ["# Lambert Group", "", "> Independent IT project management and technology consulting in Ontario, Canada. Randy Lambert is a Senior IT Project Manager and Senior Delivery Lead at Lambert Group.", "",
             "This directory summarizes the public website. Follow the canonical source links in each Markdown page for the original public content. The CV describes professional experience; the current employer is intentionally confidential.", ""]
    for heading, group in GROUPS:
        lines.extend(["## " + heading, ""])
        for page in group:
            label, desc = PAGES[page]
            md_path = page.removesuffix(".html") + ".md"
            lines.append(f"- [{label}]({ORIGIN}/{md_path}): {desc}")
        lines.append("")
    docs["llms.txt"] = "\n".join(lines).rstrip() + "\n"
    return docs

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="Compare generated output without modifying files.")
    ap.add_argument("--site-dir", type=Path, help="Also verify built Pages artifacts without publishing.")
    args = ap.parse_args()
    docs = build()
    stale = []
    for relative, content in docs.items():
        path = ROOT / relative
        data = content.encode("utf-8")
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    if args.site_dir:
        if not args.check:
            raise SystemExit("--site-dir requires --check")
        for relative, content in docs.items():
            built = args.site_dir / relative
            if not built.is_file() or built.read_bytes() != content.encode("utf-8"):
                stale.append("built:" + relative)
        for page in PAGES:
            built = args.site_dir / page
            # Check exact public HTML bytes; any collision or conversion fails CI.
            if not built.is_file() or built.read_bytes() != (ROOT / page).read_bytes():
                stale.append("built:" + page)
    if stale:
        raise SystemExit("Stale or missing AI companions: " + ", ".join(stale) + ". Run python scripts/generate-ai-content.py.")
    print(f"PASS: {len(docs)-1} public Markdown companions plus llms.txt " + ("are synchronized." if args.check else "generated."))

if __name__ == "__main__":
    main()
