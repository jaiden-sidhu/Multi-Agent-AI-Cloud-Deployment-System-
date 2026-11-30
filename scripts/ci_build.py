"""Deterministic CodeBuild entrypoint for test, release, deploy, and verify."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
WEBSITE = ROOT / "website"
OUTPUTS = ROOT / "outputs"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.content_types import content_type_for

load_dotenv(ROOT / ".env")


def release_id(value=None):
    value = value or os.getenv("CODEBUILD_RESOLVED_SOURCE_VERSION")
    if not value:
        value = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
    return value[:40]


def run_tests():
    OUTPUTS.mkdir(exist_ok=True)
    command = [
        sys.executable, "-m", "pytest", "tests", "-q",
        "--junitxml=outputs/test-results.xml",
    ]
    return subprocess.run(command, cwd=ROOT, check=False).returncode


def copy_release_files(staging, current):
    for source in WEBSITE.rglob("*"):
        if source.is_file():
            target = staging / source.relative_to(WEBSITE)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    marker = staging / "index.html"
    marker.write_text(
        marker.read_text(encoding="utf-8").replace(
            "__RELEASE_ID__", current
        ),
        encoding="utf-8",
    )
    (staging / "release.json").write_text(
        json.dumps({"release_id": current}, indent=2) + "\n",
        encoding="utf-8",
    )


def deploy(current, dry_run=False):
    import boto3
    from botocore.exceptions import ClientError

    if dry_run:
        return {"status": "dry_run", "release_id": current}
    bucket = os.getenv("S3_BUCKET")
    distribution = os.getenv("CLOUDFRONT_DISTRIBUTION_ID")
    if not bucket or not distribution:
        raise RuntimeError("S3_BUCKET and CLOUDFRONT_DISTRIBUTION_ID are required")

    session = boto3.Session(
        profile_name=os.getenv("AWS_PROFILE") or None,
        region_name=os.getenv("AWS_REGION", "us-east-1"),
    )
    s3 = session.client("s3")
    cloudfront = session.client("cloudfront")
    with tempfile.TemporaryDirectory() as directory:
        staging = Path(directory)
        copy_release_files(staging, current)
        previous = None
        try:
            previous = json.loads(
                s3.get_object(Bucket=bucket, Key="release.json")["Body"].read()
            ).get("release_id")
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") not in ("NoSuchKey", "404"):
                raise
            pass

        uploaded = []
        for source in staging.rglob("*"):
            if source.is_file():
                relative = source.relative_to(staging).as_posix()
                s3.upload_file(
                    str(source),
                    bucket,
                    f"releases/{current}/{relative}",
                    ExtraArgs={"ContentType": content_type_for(relative)},
                )
                uploaded.append(relative)
        if previous:
            previous_manifest_key = "previous-release.json"
            s3.put_object(
                Bucket=bucket, Key=previous_manifest_key,
                Body=json.dumps({"release_id": previous}).encode(),
                ContentType=content_type_for(previous_manifest_key),
            )
        for relative in uploaded:
            s3.copy_object(
                Bucket=bucket,
                CopySource={"Bucket": bucket, "Key": f"releases/{current}/{relative}"},
                Key=relative,
                ContentType=content_type_for(relative),
                MetadataDirective="REPLACE",
            )
        release_manifest_key = "release.json"
        s3.put_object(
            Bucket=bucket, Key=release_manifest_key,
            Body=json.dumps({"release_id": current, "previous_release": previous}).encode(),
            ContentType=content_type_for(release_manifest_key),
        )
    invalidation = cloudfront.create_invalidation(
        DistributionId=distribution,
        InvalidationBatch={
            "Paths": {"Quantity": 1, "Items": ["/*"]},
            "CallerReference": f"release-{current}",
        },
    )
    invalidation_id = invalidation["Invalidation"]["Id"]
    cloudfront.get_waiter("invalidation_completed").wait(
        DistributionId=distribution,
        Id=invalidation_id,
        WaiterConfig={"Delay": 5, "MaxAttempts": 60},
    )
    result = {
        "status": "deployed",
        "release_id": current,
        "previous_release": previous,
        "invalidation_id": invalidation_id,
    }
    (OUTPUTS / "release.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def verify(current):
    domain = os.getenv("WEBSITE_DOMAIN")
    if not domain:
        raise RuntimeError("WEBSITE_DOMAIN is required for production verification")
    response = requests.get(f"https://{domain}/", timeout=20)
    expected = f'<meta name="release-id" content="{current}">'
    pages = {}
    for page in ("about.html", "services.html", "projects.html", "contact.html"):
        page_response = requests.get(f"https://{domain}/{page}", timeout=20)
        pages[page] = page_response.status_code
    services = requests.get(f"https://{domain}/services.html", timeout=20).text
    passed = (
        response.status_code == 200
        and response.url.startswith(f"https://{domain}")
        and expected in response.text
        and all(status == 200 for status in pages.values())
        and 'id="faq-answer-2"' in services
    )
    result = {
        "status": "passed" if passed else "failed",
        "release_id": current,
        "status_code": response.status_code,
        "release_id_match": expected in response.text,
        "cloudfront_cache": response.headers.get("x-cache"),
        "pages": pages,
        "critical_function": 'id="faq-answer-2"' in services,
    }
    (OUTPUTS / "production-verification.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    if not passed:
        raise RuntimeError("Production verification failed: " + json.dumps(result))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-id")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    current = release_id(args.release_id)
    if run_tests():
        raise SystemExit("Mandatory website tests failed; deployment was blocked.")
    if args.check_only:
        print(json.dumps({"status": "passed", "release_id": current}))
        return
    result = deploy(current, args.dry_run)
    if not args.dry_run:
        result["verification"] = verify(current)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
