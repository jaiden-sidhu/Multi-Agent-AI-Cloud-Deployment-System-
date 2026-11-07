
from pathlib import Path

# Locate website directory
ROOT = Path(__file__).resolve().parents[1]
WEBSITE = ROOT / "website"

PAGES = [
    "index.html",
    "about.html",
    "services.html",
    "projects.html",
    "contact.html",
]


def test_required_pages_exist():
    """All five required pages must exist."""
    for page in PAGES:
        assert (WEBSITE / page).is_file()


def test_navigation_links():
    """Every main page should link to the others."""
    for page in PAGES:
        html = (WEBSITE / page).read_text(
            encoding="utf-8"
        )

        for required_page in PAGES:
            assert required_page in html, (
                f"{page} is missing a link to "
                f"{required_page}"
            )


def test_required_assets():
    """Check CSS, JavaScript, and error page."""
    for filename in [
        "styles.css",
        "script.js",
        "404.html",
    ]:
        assert (WEBSITE / filename).is_file()


def test_responsive_viewport():
    """Pages should include a mobile viewport."""
    for page in PAGES:
        html = (WEBSITE / page).read_text(
            encoding="utf-8"
        )

        assert 'name="viewport"' in html, (
            f"{page} is missing a viewport tag"
        )
