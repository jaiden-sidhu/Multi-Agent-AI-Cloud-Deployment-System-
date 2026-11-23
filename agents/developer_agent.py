from pathlib import Path

from tools.common import ask_llm, approve, save_result, ROOT
from tools.site import inspect_website

REQUIRED_BRAND = "SidhuSolutions"
FORBIDDEN_BRANDS = ("YourCompanyName", "SimpleTech")
REQUIRED_HOMEPAGE_TEXT = (
    "About SidhuSolutions",
    "SidhuSolutions is a technology organization focused on helping small businesses build a strong online presence.",
    "Our mission is to make reliable digital tools approachable, affordable, and easy to maintain.",
)

SYSTEM = """
You are a website development and quality assurance agent.

Your job is to inspect a static website and recommend
improvements when necessary.

Responsibilities:
- Inspect HTML, CSS, and JavaScript files.
- Identify missing functionality or broken navigation.
- Recommend appropriate website improvements.
- Propose specific, minimal code modifications.
- Evaluate local verification results.
- Treat the user's exact brand name and homepage content as hard requirements.
- Do not substitute a placeholder, generic company name, or proposed tagline
  for a required content change.

IMPORTANT RULES:
- Do not assume AWS infrastructure is correctly configured.
- Do not make unnecessary changes.
- Only propose modifications to existing website files.
- Preserve existing website functionality.
- Never modify files outside the website directory.
- Return valid JSON.

Your response must contain:

assessment: string
needs_change: boolean
proposed_edits: array

Each edit must contain:
file: string
old_text: string
new_text: string
reason: string

If no changes are needed:
needs_change = false
proposed_edits = []
"""

# Files the agent is allowed to modify
ALLOWED_FILES = {
    "index.html",
    "about.html",
    "services.html",
    "projects.html",
    "contact.html",
    "404.html",
    "styles.css",
    "script.js"
}


def normalize_allowed_filename(filename):
    """Accept the full website-relative path returned by the LLM."""
    if not isinstance(filename, str):
        return None
    parts = filename.replace("\\", "/").split("/")
    if len(parts) == 2 and parts[0] == "website":
        parts = parts[1:]
    if len(parts) != 1:
        return None
    return parts[0] if parts[0] in ALLOWED_FILES else None


def read_website_files():
    """Read approved website files for the LLM."""

    website = ROOT / "website"
    files = {}

    for filename in ALLOWED_FILES:
        path = website / filename

        if path.exists():
            files[filename] = path.read_text(
                encoding="utf-8"
            )

    return files


def apply_edit(edit):
    """Apply an approved text replacement to a website file."""

    filename = normalize_allowed_filename(edit["file"])
    old_text = edit["old_text"]
    new_text = edit["new_text"]

    if filename not in ALLOWED_FILES:
        return {
            "file": filename,
            "status": "rejected",
            "reason": "File is not approved"
        }

    if not isinstance(old_text, str) or not old_text:
        return {
            "file": filename,
            "status": "rejected",
            "reason": "Old text must be nonempty"
        }

    if not isinstance(new_text, str):
        return {
            "file": filename,
            "status": "rejected",
            "reason": "New text must be a string"
        }

    path = ROOT / "website" / filename

    if not path.is_file():
        return {
            "file": filename,
            "status": "rejected",
            "reason": "File does not exist"
        }

    content = path.read_text(encoding="utf-8")

    occurrences = content.count(old_text)

    if occurrences == 0:
        return {
            "file": filename,
            "status": "skipped",
            "reason": "Original text not found"
        }

    # Replace every occurrence of the approved text
    updated_content = content.replace(
        old_text,
        new_text
    )

    path.write_text(
        updated_content,
        encoding="utf-8"
    )

    return {
        "file": filename,
        "status": "updated",
        "replacements": occurrences,
        "reason": edit["reason"]
    }


def content_requirements():
    """Return missing required branding and homepage content."""
    missing = []
    website = ROOT / "website"

    for path in sorted(website.glob("*.html")):
        content = path.read_text(encoding="utf-8")
        if REQUIRED_BRAND not in content:
            missing.append(f"{path.name} must contain {REQUIRED_BRAND}")
        for forbidden in FORBIDDEN_BRANDS:
            if forbidden in content:
                missing.append(f"{path.name} must not contain {forbidden}")

    homepage = (website / "index.html").read_text(encoding="utf-8")
    for required in REQUIRED_HOMEPAGE_TEXT:
        if required not in homepage:
            missing.append(f"index.html must contain: {required}")
    return missing


def required_edits():
    """Build deterministic edits for hard requirements the model missed."""
    edits = []
    website = ROOT / "website"

    for path in sorted(website.glob("*.html")):
        content = path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_BRANDS:
            if forbidden in content:
                edits.append({
                    "file": path.name,
                    "old_text": forbidden,
                    "new_text": REQUIRED_BRAND,
                    "reason": f"Enforce the required brand {REQUIRED_BRAND}.",
                })

    homepage = website / "index.html"
    content = homepage.read_text(encoding="utf-8")
    if any(required not in content for required in REQUIRED_HOMEPAGE_TEXT):
        marker = "<h2>What we do</h2>"
        addition = (
            f'{marker}\n'
            f'<h2>{REQUIRED_HOMEPAGE_TEXT[0].removeprefix("About ")}</h2>\n'
            f'<p>{REQUIRED_HOMEPAGE_TEXT[1]}</p>\n'
            f'<p>{REQUIRED_HOMEPAGE_TEXT[2]}</p>'
        )
        if marker in content:
            edits.append({
                "file": "index.html",
                "old_text": marker,
                "new_text": addition,
                "reason": "Add the required organization information to the homepage.",
            })
    return edits


def run(requirements):

    # Step 1: Inspect website
    checks_before = inspect_website()

    # Step 2: Read actual website source
    website_files = read_website_files()

    # Step 3: Ask LLM to analyze files
    result = ask_llm(
        "developer",
        SYSTEM,
        {
            "request": requirements.get("request", requirements.get("summary", "")),
            "requirements": requirements["requirements"],
            "hard_requirements": {
                "brand": REQUIRED_BRAND,
                "homepage_text": REQUIRED_HOMEPAGE_TEXT,
                "forbidden_brands": FORBIDDEN_BRANDS,
            },
            "local_checks": checks_before,
            "website_files": website_files
        },
        [
            "assessment",
            "needs_change",
            "proposed_edits"
        ]
    )

    edits = []

    # Step 4: Validate proposed edits
    if result.get("needs_change") is True:

        proposed = result.get("proposed_edits", [])

        if isinstance(proposed, list):

            for edit in proposed:

                if not isinstance(edit, dict):
                    continue

                required = {
                    "file",
                    "old_text",
                    "new_text",
                    "reason"
                }

                if not required.issubset(edit):
                    continue

                print("\nDeveloper proposes a change:")
                print("File:", edit["file"])
                print("Reason:", edit["reason"])
                print("Old:", edit["old_text"])
                print("New:", edit["new_text"])

                # Step 5: Human approval
                if approve("Apply this change?"):

                    outcome = apply_edit(edit)
                    edits.append(outcome)

    # Apply deterministic corrections when the model did not satisfy hard requirements.
    missing_content = content_requirements()
    if missing_content:
        for edit in required_edits():
            print("\nDeveloper proposes a required correction:")
            print("File:", edit["file"])
            print("Reason:", edit["reason"])
            if approve("Apply this required correction?"):
                edits.append(apply_edit(edit))

    # Step 6: Reinspect structure and enforce content acceptance criteria.
    checks_after = inspect_website()
    missing_content = content_requirements()

    passed = all(
        value.get("exists", False)
        and value.get("all_navigation_links", False)
        for name, value in checks_after.items()
        if name.endswith(".html")
        and name != "404.html"
    )

    passed = passed and all(
        checks_after[name]["exists"]
        for name in (
            "404.html",
            "script.js",
            "styles.css"
        )
    )
    passed = passed and not missing_content

    # Step 7: Save outputs
    failed_edits = [
        edit for edit in edits
        if edit["status"] != "updated"
    ]

    if not passed:
        status = "failed"
    elif failed_edits:
        status = "partial_failure"
    else:
        status = "passed"

    output = {
        "status": status,
        "decision": result,
        "changes": edits,
        "checks_before": checks_before,
        "checks_after": checks_after
    }

    save_result("developer.json", output)

    return output