import tempfile
import unittest
from pathlib import Path

from validate_site import PageParser, check_links, compare_legacy


def parse(html):
    parser = PageParser()
    parser.feed(html)
    return parser


class ValidateSiteTests(unittest.TestCase):
    def test_comparison_checks_content_links_and_images(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "legacy"
            site = root / "site"
            legacy.mkdir()
            site.mkdir()
            (legacy / "photo.jpg").write_bytes(b"original")
            (site / "photo.jpg").write_bytes(b"original")
            source = parse('<p field="descr">Original wording</p><span>Extra label</span><a href="/about_admin">Team</a><img src="photo.jpg">')
            target = parse('<p>Original wording</p><span>Extra label</span><a href="/preview/about-admin/">Team</a><img src="/preview/photo.jpg">')
            errors = []
            compare_legacy(source, target, "page116294316.html", legacy, site, "/preview", errors)
            self.assertEqual(errors, [])

            (site / "photo.jpg").write_bytes(b"different")
            target = parse('<p>Changed wording</p><img src="/preview/photo.jpg">')
            compare_legacy(source, target, "page116294316.html", legacy, site, "/preview", errors)
            self.assertTrue(any("changed descr" in error for error in errors))
            self.assertTrue(any("missing visible text: Extra label" in error for error in errors))
            self.assertTrue(any("missing link" in error for error in errors))
            self.assertTrue(any("raster image" in error for error in errors))

    def test_price_value_changes_are_detected(self):
        source_rows = ['<p field="text">Original terms</p>']
        target_rows = []
        for index in range(16):
            source_rows.append(f'<div field="li_title__{index}">Course {index}<br>Author</div>')
            source_rows.append(f'<div field="li_descr__{index}">7 days - €1.00<br>30 days - €2.00<br>90 days - €3.00<br>180 days - €4.00<br>365 days - €5.00</div>')
            value = "€9.00" if index == 4 else "€3.00"
            target_rows.append(f"<tr><th>Course {index}</th><td>Author</td><td>€1.00</td><td>€2.00</td><td>{value}</td><td>€4.00</td><td>€5.00</td></tr>")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            errors = []
            compare_legacy(parse("".join(source_rows)), parse("<p>Changed terms</p><table>" + "".join(target_rows) + "</table>"), "page110634726.html", root, root, "", errors)
            self.assertEqual(len([error for error in errors if "price row differs" in error]), 1)
            self.assertTrue(any("pricing terms" in error for error in errors))

    def test_missing_and_out_of_base_links_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            errors = []
            page = parse('<a href="/preview/missing/">Missing</a><a href="/outside/">Outside</a><a href="#missing">Anchor</a>')
            check_links(root, Path("index.html"), page, "/preview", errors)
            self.assertTrue(any("missing local target" in error for error in errors))
            self.assertTrue(any("outside base URL" in error for error in errors))
            self.assertTrue(any("missing local anchor" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
