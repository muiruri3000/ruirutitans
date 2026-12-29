"""SEO metadata, canonical URLs, Schema.org SportsTeam JSON-LD, and sitemap helpers."""

from __future__ import annotations

import json
from typing import Any

SITE_ORIGIN = "https://ruirutitans.com"
SITE_NAME = "Ruiru Titans FC"
CLUB_LOGO_URL = f"{SITE_ORIGIN}/static/images/club-logo.jpg"

ROUTE_SEO: dict[str, dict[str, Any]] = {
    "/": {
        "view_key": "home",
        "title": "Ruiru Titans FC — Official Club Portal, Fixtures, Results & Standings",
        "description": (
            "Official portal of Ruiru Titans FC in Ruiru, Kiambu County, Kenya. "
            "Follow live league standings, upcoming fixtures, completed match results, friendlies, and player stats."
        ),
        "breadcrumb": "Home",
        "changefreq": "daily",
        "priority": "1.0",
        "in_sitemap": True,
    },
    "/about/": {
        "view_key": "about",
        "title": "About Ruiru Titans FC — History, Home Ground & Club Info",
        "description": (
            "Learn about Ruiru Titans FC — our community football club in Ruiru, home ground at Thoome Primary, "
            "league and cup competitions, U13–Wazae pathways, club history, and contact details."
        ),
        "breadcrumb": "About",
        "changefreq": "monthly",
        "priority": "0.8",
        "in_sitemap": True,
    },
    "/fixtures/": {
        "view_key": "fixtures",
        "title": "Fixtures | Ruiru Titans FC",
        "description": (
            "Upcoming Ruiru Titans FC matchdays, kickoff times, venues at Thoome Primary, and full league schedule."
        ),
        "breadcrumb": "Fixtures",
        "changefreq": "daily",
        "priority": "0.9",
        "in_sitemap": True,
    },
    "/results/": {
        "view_key": "results",
        "title": "Match Results | Ruiru Titans FC",
        "description": (
            "Completed match scores, goalscorers, assists, cards, and match reports for Ruiru Titans FC."
        ),
        "breadcrumb": "Results",
        "changefreq": "daily",
        "priority": "0.9",
        "in_sitemap": True,
    },
    "/standings/": {
        "view_key": "table",
        "title": "League Standings | Ruiru Titans FC",
        "description": (
            "Live Ruiru Titans FC league table with points, goal difference, recent form, and qualification spots."
        ),
        "breadcrumb": "Standings",
        "changefreq": "daily",
        "priority": "0.9",
        "in_sitemap": True,
    },
    "/friendlies/": {
        "view_key": "friendlies",
        "title": "Friendly Fixtures & Results | Ruiru Titans FC",
        "description": (
            "External club friendlies and internal Ruiru Titans test matches across senior and youth squads."
        ),
        "breadcrumb": "Friendlies",
        "changefreq": "daily",
        "priority": "0.8",
        "in_sitemap": True,
    },
    "/championship/": {
        "view_key": "championship",
        "title": "Championship Hub | Ruiru Titans FC",
        "description": (
            "Ruiru Titans FC Championship Hub featuring live league leaders, recent results, cup brackets, and upcoming matches."
        ),
        "breadcrumb": "Championship",
        "changefreq": "daily",
        "priority": "0.8",
        "in_sitemap": True,
    },
    "/cup/": {
        "view_key": "cup",
        "title": "Cup Progression & Brackets | Ruiru Titans FC",
        "description": (
            "Follow Ruiru Titans FC knockout cup stages, group standings, and tournament progression."
        ),
        "breadcrumb": "Cup",
        "changefreq": "weekly",
        "priority": "0.7",
        "in_sitemap": True,
    },
    "/stats/": {
        "view_key": "stats",
        "title": "Player Stats & Top Scorers | Ruiru Titans FC",
        "description": (
            "Golden Boot top scorers, assist leaders, clean sheets, and discipline statistics for Ruiru Titans FC."
        ),
        "breadcrumb": "Stats",
        "changefreq": "daily",
        "priority": "0.7",
        "in_sitemap": True,
    },
    "/highlights/": {
        "view_key": "highlights",
        "title": "Match Highlights & Media | Ruiru Titans FC",
        "description": (
            "Watch Ruiru Titans FC match highlights, goals, and club moments from Thoome Primary."
        ),
        "breadcrumb": "Highlights",
        "changefreq": "weekly",
        "priority": "0.6",
        "in_sitemap": True,
    },
    "/archives/": {
        "view_key": "archives",
        "title": "Season Archives & Past Champions | Ruiru Titans FC",
        "description": (
            "Historical seasons, past league winners, cup champions, and archived tables of Ruiru Titans FC."
        ),
        "breadcrumb": "Archives",
        "changefreq": "monthly",
        "priority": "0.6",
        "in_sitemap": True,
    },
    "/transfers/": {
        "view_key": "transfers",
        "title": "Squad Transfers & Free Agents | Ruiru Titans FC",
        "description": (
            "Official Ruiru Titans FC transfer window updates, squad moves, and free agent signings."
        ),
        "breadcrumb": "Transfers",
        "changefreq": "weekly",
        "priority": "0.6",
        "in_sitemap": False,
    },
    "/duty-roster/": {
        "view_key": "duty",
        "title": "Matchday Duty Roster | Ruiru Titans FC",
        "description": (
            "Scheduled matchday pitch setup and clean-up duty roster for Ruiru Titans FC teams."
        ),
        "breadcrumb": "Duty Roster",
        "changefreq": "weekly",
        "priority": "0.5",
        "in_sitemap": False,
    },
    "/predictions/": {
        "view_key": "predictions",
        "title": "Season Predictions | Ruiru Titans FC",
        "description": (
            "Fan and player season predictions and accuracy leaderboard for Ruiru Titans FC."
        ),
        "breadcrumb": "Predictions",
        "changefreq": "weekly",
        "priority": "0.5",
        "in_sitemap": False,
    },
}

# Aliases map to canonical paths so duplicate URLs always point to one canonical link
PATH_ALIASES = {
    "/table/": "/standings/",
    "/categories/": "/championship/",
}


def normalize_path(raw_path: str) -> str:
    path = (raw_path or "/").strip()
    if not path.startswith("/"):
        path = "/" + path
    if path != "/" and not path.endswith("/"):
        path = path + "/"
    return PATH_ALIASES.get(path, path)


def build_seo_context(raw_path: str) -> dict[str, Any]:
    """Return title, description, canonical URL, and Schema.org JSON-LD for any route."""
    canonical_path = normalize_path(raw_path)
    meta = ROUTE_SEO.get(canonical_path, ROUTE_SEO["/"])
    canonical_url = f"{SITE_ORIGIN}{canonical_path}"

    sports_team = {
        "@type": "SportsTeam",
        "@id": f"{SITE_ORIGIN}/#team",
        "name": SITE_NAME,
        "alternateName": ["Ruiru Titans", "Ruiru Titans Football Club"],
        "url": f"{SITE_ORIGIN}/",
        "logo": {
            "@type": "ImageObject",
            "url": CLUB_LOGO_URL,
        },
        "image": CLUB_LOGO_URL,
        "sport": "Soccer",
        "description": (
            "Community football club based in Ruiru, Kiambu County, Kenya, organizing competitive leagues, "
            "knockout cups, friendly matches, and youth development across U13, U15, U21, and senior categories."
        ),
        "location": {
            "@type": "Place",
            "name": "Thoome Primary School Ground",
            "address": {
                "@type": "PostalAddress",
                "streetAddress": "Thoome Primary School Ground",
                "addressLocality": "Ruiru",
                "addressRegion": "Kiambu County",
                "addressCountry": "KE",
            },
        },
        "memberOf": {
            "@type": "SportsOrganization",
            "name": "Ruiru Titans Football League",
        },
    }

    website = {
        "@type": "WebSite",
        "@id": f"{SITE_ORIGIN}/#website",
        "name": SITE_NAME,
        "url": f"{SITE_ORIGIN}/",
        "publisher": {"@id": f"{SITE_ORIGIN}/#team"},
    }

    webpage = {
        "@type": "WebPage",
        "@id": f"{canonical_url}#webpage",
        "url": canonical_url,
        "name": meta["title"],
        "description": meta["description"],
        "isPartOf": {"@id": f"{SITE_ORIGIN}/#website"},
        "about": {"@id": f"{SITE_ORIGIN}/#team"},
    }

    graph: list[dict[str, Any]] = [sports_team, website, webpage]

    if canonical_path != "/":
        graph.append(
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Home",
                        "item": f"{SITE_ORIGIN}/",
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": meta["breadcrumb"],
                        "item": canonical_url,
                    },
                ],
            }
        )

    json_ld = json.dumps(
        {"@context": "https://schema.org", "@graph": graph},
        ensure_ascii=False,
    )

    return {
        "title": meta["title"],
        "description": meta["description"],
        "canonical_path": canonical_path,
        "canonical_url": canonical_url,
        "og_image": CLUB_LOGO_URL,
        "site_name": SITE_NAME,
        "view_key": meta["view_key"],
        "json_ld": json_ld,
    }


def render_sitemap_xml() -> str:
    """Build the XML sitemap covering all public crawlable pages."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path, meta in ROUTE_SEO.items():
        if not meta.get("in_sitemap", False):
            continue
        lines.append("  <url>")
        lines.append(f"    <loc>{SITE_ORIGIN}{path}</loc>")
        lines.append(f"    <changefreq>{meta['changefreq']}</changefreq>")
        lines.append(f"    <priority>{meta['priority']}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"
