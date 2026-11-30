"""Bounded rollback to the previous complete release recorded in S3."""

import argparse
import json
import os
import sys

import requests
from dotenv import load_dotenv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.content_types import content_type_for

load_dotenv(ROOT / ".env")


def main():
    import boto3

    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    bucket = os.getenv("S3_BUCKET")
    distribution = os.getenv("CLOUDFRONT_DISTRIBUTION_ID")
    if not bucket or not distribution:
        raise RuntimeError("S3_BUCKET and CLOUDFRONT_DISTRIBUTION_ID are required")
    session = boto3.Session(
        profile_name=os.getenv("AWS_PROFILE") or None,
        region_name=os.getenv("AWS_REGION", "us-east-1"),
    )
    s3 = session.client("s3")
    current = json.loads(
        s3.get_object(Bucket=bucket, Key="release.json")["Body"].read()
    )
    previous = current.get("previous_release")
    if not previous:
        raise RuntimeError("No previous known-good release is recorded")
    result = {"status": "dry_run" if args.dry_run else "rolled_back",
              "from_release": current["release_id"], "release_id": previous}
    if not args.dry_run:
        listing = s3.list_objects_v2(Prefix=f"releases/{previous}/", Bucket=bucket)
        for item in listing.get("Contents", []):
            key = item["Key"][len(f"releases/{previous}/"):]
            s3.copy_object(
                Bucket=bucket,
                CopySource={"Bucket": bucket, "Key": item["Key"]},
                Key=key,
                ContentType=content_type_for(key),
                MetadataDirective="REPLACE",
            )
        release_manifest_key = "release.json"
        s3.put_object(
            Bucket=bucket, Key=release_manifest_key,
            Body=json.dumps({"release_id": previous}).encode(),
            ContentType=content_type_for(release_manifest_key),
        )
        invalidation = session.client("cloudfront").create_invalidation(
            DistributionId=distribution,
            InvalidationBatch={
                "Paths": {"Quantity": 1, "Items": ["/*"]},
                "CallerReference": f"rollback-{previous}",
            },
        )
        result["invalidation_id"] = invalidation["Invalidation"]["Id"]
        domain = os.getenv("WEBSITE_DOMAIN")
        if not domain:
            raise RuntimeError("WEBSITE_DOMAIN is required to verify recovery")
        response = requests.get(f"https://{domain}/", timeout=20)
        marker = f'<meta name="release-id" content="{previous}">'
        result["verification"] = {
            "status_code": response.status_code,
            "release_id_match": marker in response.text,
        }
        if response.status_code != 200 or marker not in response.text:
            result["status"] = "verification_failed"
            raise RuntimeError("Rollback completed but public verification failed")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
