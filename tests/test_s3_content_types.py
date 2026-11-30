import io
import json
from types import SimpleNamespace

import boto3
import pytest

from scripts import ci_build, rollback
from tools import aws_tools
from tools.content_types import content_type_for


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("index.html", "text/html; charset=utf-8"),
        ("site.css", "text/css"),
        ("app.js", "application/javascript"),
        ("release.json", "application/json"),
        ("logo.svg", "image/svg+xml"),
        ("unknown.filetype", "application/octet-stream"),
        ("photo.png", "image/png"),
    ],
)
def test_content_type_for_web_assets(filename, expected):
    assert content_type_for(filename) == expected


def test_deployment_agent_uploads_each_website_file_with_content_type(
    monkeypatch, tmp_path
):
    website = tmp_path / "website"
    expected_types = {
        "index.html": "text/html; charset=utf-8",
        "styles.css": "text/css",
        "script.js": "application/javascript",
        "settings.json": "application/json",
        "logo.svg": "image/svg+xml",
        "unknown.filetype": "application/octet-stream",
    }
    website.mkdir()
    for filename in expected_types:
        (website / filename).write_text("asset", encoding="utf-8")

    class RecordingS3:
        def __init__(self):
            self.uploads = []

        def upload_file(self, filename, bucket, key, ExtraArgs):
            self.uploads.append((key, ExtraArgs))

    s3 = RecordingS3()
    monkeypatch.setattr(aws_tools, "ROOT", tmp_path)
    monkeypatch.setattr(aws_tools, "aws_client", lambda service: s3)
    monkeypatch.setattr(aws_tools, "log_event", lambda *args: None)
    monkeypatch.setenv("S3_BUCKET", "website-bucket")

    aws_tools.upload_website()

    assert {
        key: extra_args["ContentType"] for key, extra_args in s3.uploads
    } == expected_types


def test_ci_release_uploads_and_promotes_with_correct_content_types(
    monkeypatch, tmp_path
):
    website = tmp_path / "website"
    website.mkdir()
    for filename in (
        "index.html",
        "styles.css",
        "script.js",
        "settings.json",
        "logo.svg",
        "unknown.filetype",
    ):
        (website / filename).write_text("__RELEASE_ID__", encoding="utf-8")

    class RecordingS3:
        def __init__(self):
            self.uploads = []
            self.copies = []
            self.puts = []

        def get_object(self, **kwargs):
            return {
                "Body": io.BytesIO(
                    json.dumps({"release_id": "previous-release"}).encode()
                )
            }

        def upload_file(self, filename, bucket, key, ExtraArgs):
            self.uploads.append((key, ExtraArgs))

        def copy_object(self, **kwargs):
            self.copies.append(kwargs)

        def put_object(self, **kwargs):
            self.puts.append(kwargs)

    class RecordingCloudFront:
        def create_invalidation(self, **kwargs):
            return {"Invalidation": {"Id": "invalidation-id"}}

        def get_waiter(self, name):
            return SimpleNamespace(wait=lambda **kwargs: None)

    s3 = RecordingS3()
    cloudfront = RecordingCloudFront()

    class Session:
        def __init__(self, **kwargs):
            pass

        def client(self, service):
            return {"s3": s3, "cloudfront": cloudfront}[service]

    monkeypatch.setattr(boto3, "Session", Session)
    monkeypatch.setattr(ci_build, "WEBSITE", website)
    outputs = tmp_path / "outputs"
    outputs.mkdir()
    monkeypatch.setattr(ci_build, "OUTPUTS", outputs)
    monkeypatch.setenv("S3_BUCKET", "website-bucket")
    monkeypatch.setenv("CLOUDFRONT_DISTRIBUTION_ID", "distribution-id")

    ci_build.deploy("current-release")

    expected_types = {
        "index.html": "text/html; charset=utf-8",
        "styles.css": "text/css",
        "script.js": "application/javascript",
        "settings.json": "application/json",
        "logo.svg": "image/svg+xml",
        "unknown.filetype": "application/octet-stream",
        "release.json": "application/json",
    }
    assert {
        key.removeprefix("releases/current-release/"): args["ContentType"]
        for key, args in s3.uploads
    } == expected_types
    assert {
        call["Key"]: call["ContentType"] for call in s3.copies
    } == expected_types
    assert all(
        call["MetadataDirective"] == "REPLACE" for call in s3.copies
    )
    assert {
        call["Key"]: call["ContentType"] for call in s3.puts
    } == {
        "previous-release.json": "application/json",
        "release.json": "application/json",
    }


def test_rollback_copies_and_writes_with_correct_content_types(
    monkeypatch, tmp_path
):
    class RecordingS3:
        def __init__(self):
            self.copies = []
            self.puts = []

        def get_object(self, **kwargs):
            return {
                "Body": io.BytesIO(
                    json.dumps(
                        {
                            "release_id": "current-release",
                            "previous_release": "previous-release",
                        }
                    ).encode()
                )
            }

        def list_objects_v2(self, **kwargs):
            return {
                "Contents": [
                    {"Key": "releases/previous-release/index.html"},
                    {"Key": "releases/previous-release/styles.css"},
                    {"Key": "releases/previous-release/release.json"},
                ]
            }

        def copy_object(self, **kwargs):
            self.copies.append(kwargs)

        def put_object(self, **kwargs):
            self.puts.append(kwargs)

    class RecordingCloudFront:
        def create_invalidation(self, **kwargs):
            return {"Invalidation": {"Id": "rollback-invalidation"}}

    s3 = RecordingS3()
    cloudfront = RecordingCloudFront()

    class Session:
        def __init__(self, **kwargs):
            pass

        def client(self, service):
            return {"s3": s3, "cloudfront": cloudfront}[service]

    monkeypatch.setattr(boto3, "Session", Session)
    monkeypatch.setattr(
        rollback.requests,
        "get",
        lambda *args, **kwargs: SimpleNamespace(
            status_code=200,
            text='<meta name="release-id" content="previous-release">',
        ),
    )
    monkeypatch.setattr("sys.argv", ["rollback.py"])
    monkeypatch.setenv("S3_BUCKET", "website-bucket")
    monkeypatch.setenv("CLOUDFRONT_DISTRIBUTION_ID", "distribution-id")
    monkeypatch.setenv("WEBSITE_DOMAIN", "example.test")

    rollback.main()

    assert {
        call["Key"]: call["ContentType"] for call in s3.copies
    } == {
        "index.html": "text/html; charset=utf-8",
        "styles.css": "text/css",
        "release.json": "application/json",
    }
    assert all(
        call["MetadataDirective"] == "REPLACE" for call in s3.copies
    )
    assert len(s3.puts) == 1
    assert s3.puts[0]["Key"] == "release.json"
    assert s3.puts[0]["ContentType"] == "application/json"
