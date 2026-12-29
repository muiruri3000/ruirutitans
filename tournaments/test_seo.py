import html as html_lib
import json
import re

from django.test import Client, TestCase


class SEORoutesAndSitemapTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_clean_routes_render_unique_seo_tags_and_json_ld(self):
        expected = {
            "/": ("Ruiru Titans FC", "https://ruirutitans.com/"),
            "/about/": ("About Ruiru Titans FC", "https://ruirutitans.com/about/"),
            "/fixtures/": ("Fixtures | Ruiru Titans FC", "https://ruirutitans.com/fixtures/"),
            "/results/": ("Match Results | Ruiru Titans FC", "https://ruirutitans.com/results/"),
            "/standings/": ("League Standings | Ruiru Titans FC", "https://ruirutitans.com/standings/"),
            "/table/": ("League Standings | Ruiru Titans FC", "https://ruirutitans.com/standings/"),
            "/friendlies/": ("Friendly Fixtures & Results | Ruiru Titans FC", "https://ruirutitans.com/friendlies/"),
        }

        seen_titles = {}
        for path, (title_substr, canonical_url) in expected.items():
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, f"Failed on {path}")
            html = res.content.decode("utf-8")

            # Verify title
            m_title = re.search(r"<title>(.*?)</title>", html)
            self.assertIsNotNone(m_title, f"Missing <title> on {path}")
            title_text = html_lib.unescape(m_title.group(1))
            self.assertIn(title_substr, title_text)
            if path != "/table/":
                seen_titles[path] = title_text

            # Verify canonical
            self.assertIn(f'<link rel="canonical" href="{canonical_url}" />', html)

            # Verify meta description
            self.assertIn('<meta name="description" content="', html)

            # Verify valid Schema.org SportsTeam JSON-LD
            m_ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
            self.assertIsNotNone(m_ld, f"Missing JSON-LD on {path}")
            data = json.loads(m_ld.group(1))
            self.assertEqual(data["@context"], "https://schema.org")
            types = [node.get("@type") for node in data.get("@graph", [])]
            self.assertIn("SportsTeam", types)
            self.assertIn("WebSite", types)
            if path != "/":
                self.assertIn("BreadcrumbList", types)

            team_node = next(n for n in data["@graph"] if n.get("@type") == "SportsTeam")
            self.assertEqual(team_node["name"], "Ruiru Titans FC")
            self.assertEqual(team_node["location"]["address"]["addressLocality"], "Ruiru")

        # All canonical routes must have distinct titles
        self.assertEqual(len(seen_titles), len(set(seen_titles.values())))

    def test_sitemap_xml_and_robots_txt(self):
        res_sm = self.client.get("/sitemap.xml")
        self.assertEqual(res_sm.status_code, 200)
        self.assertIn("xml", res_sm["Content-Type"])
        xml = res_sm.content.decode("utf-8")
        for loc in (
            "https://ruirutitans.com/",
            "https://ruirutitans.com/about/",
            "https://ruirutitans.com/fixtures/",
            "https://ruirutitans.com/results/",
            "https://ruirutitans.com/standings/",
            "https://ruirutitans.com/friendlies/",
        ):
            self.assertIn(f"<loc>{loc}</loc>", xml)

        res_rb = self.client.get("/robots.txt")
        self.assertEqual(res_rb.status_code, 200)
        txt = res_rb.content.decode("utf-8")
        self.assertIn("Sitemap: https://ruirutitans.com/sitemap.xml", txt)
