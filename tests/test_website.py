
from pathlib import Path
from html.parser import HTMLParser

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


def test_developer_accepts_full_website_relative_paths():
    from agents.developer_agent import normalize_allowed_filename

    assert normalize_allowed_filename("website/index.html") == "index.html"
    assert normalize_allowed_filename("index.html") == "index.html"
    assert normalize_allowed_filename("../main.py") is None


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

        parser = HTMLParser()
        for required_page in PAGES:
            assert f"/{required_page}" in html, f"{page} is missing {required_page}"


def test_internal_navigation_targets_exist():
    for page in PAGES:
        html = (WEBSITE / page).read_text(encoding="utf-8")
        for required_page in PAGES:
            assert (WEBSITE / required_page).is_file()
            assert f'href="/{required_page}"' in html


def test_pages_have_release_marker_and_structure():
    for page in PAGES:
        html = (WEBSITE / page).read_text(encoding="utf-8")
        assert "<title>" in html and "<main" in html
        assert 'name="release-id"' in html if page == "index.html" else True


def test_required_assets():
    """Check CSS, JavaScript, and error page."""
    for filename in [
        "styles.css",
        "script.js",
        "404.html",
    ]:
        assert (WEBSITE / filename).is_file()


def test_services_faq_is_wired():
    html = (WEBSITE / "services.html").read_text(encoding="utf-8")
    assert 'aria-controls="faq-answer-2"' in html
    assert 'id="faq-answer-2"' in html
    assert "faq-toggle-2" in (WEBSITE / "script.js").read_text(encoding="utf-8")


def test_responsive_viewport():
    """Pages should include a mobile viewport."""
    for page in PAGES:
        html = (WEBSITE / page).read_text(
            encoding="utf-8"
        )

        assert 'name="viewport"' in html, (
            f"{page} is missing a viewport tag"
        )


def test_homepage_introduction():
    html = (WEBSITE / "index.html").read_text(encoding="utf-8")
    assert "<p>Practical Technology Solutions for Growing Businesses</p>" in html
    assert "Your Trusted Partner for Innovative Digital Solutions" not in html
