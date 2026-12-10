#!/usr/bin/env python3
import argparse
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit


PAGES = {
    "page110030456.html": "index.html",
    "page116294316.html": "about/index.html",
    "page116271356.html": "about-admin/index.html",
    "page110632406.html": "about-authors/index.html",
    "page110640926.html": "doska/index.html",
    "page110634726.html": "price/index.html",
    "page110964546.html": "vhod/index.html",
}
LEGACY_ROUTES = {
    "/about_admin": "/about-admin",
    "/about_avtori": "/about-authors",
}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"br", "div", "p", "section", "article", "h1", "h2", "h3", "h4", "li", "tr", "td", "th", "ul", "ol"}
IGNORED = {"head", "script", "style", "noscript"}


def normalize(text):
    return " ".join(text.split())


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.parts = []
        self.fields = []
        self.active_fields = []
        self.links = []
        self.anchors = []
        self.images = []
        self.ids = set()
        self.rows = []
        self.row = None
        self.cell = None

    def append(self, text):
        if any(tag in IGNORED for tag in self.stack):
            return
        self.parts.append(text)
        for field in self.active_fields:
            field["parts"].append(text)
        if self.cell is not None:
            self.cell.append(text)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag == "a" and attrs.get("name"):
            self.ids.add(attrs["name"])
        if tag in BLOCK:
            self.append(" ")
        if tag in {"a", "link", "img", "script"}:
            url = attrs.get("href") if tag in {"a", "link"} else attrs.get("src")
            if url:
                self.links.append(url)
                if tag == "a":
                    self.anchors.append(url)
                if tag == "img":
                    self.images.append(url)
        if attrs.get("data-social-links"):
            self.anchors.extend(url.strip() for url in attrs["data-social-links"].split(",") if url.strip())
        if attrs.get("data-original"):
            self.images.append(attrs["data-original"])
        if tag == "tr":
            self.row = []
        if tag in {"th", "td"} and self.row is not None:
            self.cell = []
        if tag not in VOID:
            self.stack.append(tag)
            if "field" in attrs:
                field = {"name": attrs["field"], "depth": len(self.stack), "parts": []}
                self.fields.append(field)
                self.active_fields.append(field)

    def handle_startendtag(self, tag, attributes):
        self.handle_starttag(tag, attributes)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag in {"th", "td"} and self.cell is not None and self.row is not None:
            self.row.append(normalize("".join(self.cell)))
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        if tag in BLOCK:
            self.append(" ")
        if tag in self.stack:
            depth = len(self.stack) - 1 - self.stack[::-1].index(tag)
            self.active_fields = [field for field in self.active_fields if field["depth"] <= depth]
            del self.stack[depth:]

    def handle_data(self, data):
        self.append(data)


def read_page(path):
    parser = PageParser()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser


def check_links(root, page_path, parser, baseurl, errors):
    page_url = baseurl + "/" + page_path.as_posix()
    for link in parser.links:
        parsed = urlsplit(link)
        if parsed.scheme or parsed.netloc:
            continue
        if not parsed.path:
            if parsed.fragment and unquote(parsed.fragment) not in parser.ids:
                errors.append(f"{page_path}: missing local anchor: {link}")
            continue
        resolved = urlsplit(urljoin(page_url, link)).path
        if baseurl and not (resolved == baseurl or resolved.startswith(baseurl + "/")):
            errors.append(f"{page_path}: link outside base URL: {link}")
            continue
        relative = unquote(resolved[len(baseurl):]).lstrip("/")
        target = root / relative
        if target.is_dir():
            target /= "index.html"
        if not target.is_file() or not target.resolve().is_relative_to(root.resolve()):
            errors.append(f"{page_path}: missing local target: {link}")
        elif parsed.fragment and target.suffix.lower() in {".html", ".htm"} and unquote(parsed.fragment) not in read_page(target).ids:
            errors.append(f"{page_path}: missing local anchor: {link}")


def canonical_link(link, baseurl, legacy):
    parsed = urlsplit(link.strip())
    if parsed.scheme and parsed.scheme not in {"http", "https"}:
        return link.strip()
    if parsed.netloc and parsed.netloc.lower() not in {"pikimoni.ru", "www.pikimoni.ru"}:
        return link.strip()
    if not parsed.path or parsed.path.startswith("#"):
        return None
    path = unquote(parsed.path)
    if not path.startswith("/"):
        return None
    if not legacy and baseurl and (path == baseurl or path.startswith(baseurl + "/")):
        path = path[len(baseurl):] or "/"
    path = path.rstrip("/") or "/"
    return LEGACY_ROUTES.get(path, path) if legacy else path


def image_hashes(parser, root, baseurl, errors):
    hashes = set()
    for image in parser.images:
        url = urlsplit(image)
        if url.scheme or url.netloc or not re.search(r"\.(?:png|jpe?g|gif|webp)$", url.path, re.IGNORECASE):
            continue
        path = unquote(url.path)
        if baseurl and path.startswith(baseurl + "/"):
            path = path[len(baseurl):]
        file = root / path.lstrip("/")
        if not file.resolve().is_relative_to(root.resolve()) or not file.is_file():
            errors.append(f"Missing local image: {file}")
        else:
            hashes.add(hashlib.sha256(file.read_bytes()).digest())
    return hashes


def compare_legacy(source, target, legacy_file, legacy_root, site_root, baseurl, errors):
    page_text = normalize("".join(target.parts))
    for text in dict.fromkeys(normalize(part) for part in source.parts):
        if not text or text in page_text:
            continue
        if legacy_file == "page110634726.html" and re.fullmatch(r"\d+ days - €\d+\.\d+", text):
            continue
        errors.append(f"{legacy_file}: missing visible text: {text[:120]}")
    for field in source.fields:
        name = field["name"]
        text = normalize("".join(field["parts"]))
        if name == "text" and legacy_file == "page110634726.html" and not text.startswith("PIKIMONI DI "):
            if text and text not in page_text:
                errors.append(f"{legacy_file}: missing or changed pricing terms: {text[:120]}")
            continue
        if not re.match(r"^(title|subtitle|descr|btitle|bdescr|li_title|li_title2|li_descr|li_text|li_text2|li_persname|li_persdescr)(?:__\d+)?$", name):
            continue
        if legacy_file == "page110634726.html" and name.startswith(("li_title__", "li_descr__")):
            continue
        if text and text not in page_text:
            errors.append(f"{legacy_file}: missing or changed {name}: {text[:120]}")

    legacy_links = {canonical_link(link, "", True) for link in source.anchors}
    target_links = {canonical_link(link, baseurl, False) for link in target.anchors}
    for link in sorted((legacy_links - target_links) - {None}):
        errors.append(f"{legacy_file}: missing link: {link}")
    missing_images = image_hashes(source, legacy_root, "", errors) - image_hashes(target, site_root, baseurl, errors)
    if missing_images:
        errors.append(f"{legacy_file}: {len(missing_images)} legacy raster image(s) missing or changed")

    if legacy_file == "page110634726.html":
        names = [normalize("".join(field["parts"])) for field in source.fields if field["name"].startswith("li_title__")]
        amounts = [re.findall(r"€\s*\d+\.\d+", normalize("".join(field["parts"]))) for field in source.fields if field["name"].startswith("li_descr__")]
        rows = [row for row in target.rows if len(row) == 7 and row[0] != "Программа"]
        if len(names) != 16 or len(amounts) != 16 or len(rows) != 16:
            errors.append(f"{legacy_file}: expected 16 price rows in both sites")
        else:
            for name, prices, row in zip(names, amounts, rows):
                if name != normalize(" ".join(row[:2])) or prices != row[2:]:
                    errors.append(f"{legacy_file}: price row differs: {name}")


def main():
    parser = argparse.ArgumentParser(description="Check generated PIKIMONI pages and optionally compare the uploaded legacy export.")
    parser.add_argument("site", type=Path, help="Jekyll output directory")
    parser.add_argument("--baseurl", default="", help="Jekyll baseurl used for the build")
    parser.add_argument("--legacy", type=Path, help="Local legacy/pikimoni.ru export")
    args = parser.parse_args()
    root = args.site.resolve()
    baseurl = "/" + args.baseurl.strip("/") if args.baseurl.strip("/") else ""
    errors = []
    for legacy_name, page_name in PAGES.items():
        path = root / page_name
        if not path.is_file():
            errors.append(f"Missing generated page: {page_name}")
            continue
        page = read_page(path)
        check_links(root, Path(page_name), page, baseurl, errors)
        if legacy_name == "page110634726.html":
            rows = [row for row in page.rows if len(row) == 7 and row[0] != "Программа"]
            if len(rows) != 16:
                errors.append(f"{page_name}: expected 16 price rows, found {len(rows)}")
        if args.legacy:
            legacy_path = args.legacy / legacy_name
            if not legacy_path.is_file():
                errors.append(f"Missing legacy page: {legacy_path}")
            else:
                compare_legacy(read_page(legacy_path), page, legacy_name, args.legacy.resolve(), root, baseurl, errors)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"Checked {len(PAGES)} pages and local links" + (" against the legacy export" if args.legacy else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
