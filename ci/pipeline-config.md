# CI/CD pipeline configuration

Create a CodePipeline with a private GitHub source connected to the designated
deployment branch (normally `main`), followed by one CodeBuild action using
[`buildspec.yml`](../buildspec.yml). A push starts Source automatically.

CodeBuild runs mandatory pytest checks, publishes JUnit results, creates a
commit-based release ID, uploads the complete release under
`releases/<release-id>/`, promotes the same files to the S3 root, invalidates
CloudFront, and verifies the public HTTPS domain. A failed test exits before
any S3 write. `release.json` records the active and previous known-good release.

Set `AWS_REGION`, `S3_BUCKET`, `CLOUDFRONT_DISTRIBUTION_ID`, and
`WEBSITE_DOMAIN` as protected CodeBuild environment variables. Never store
credentials or API keys in the repository. The CodeBuild role should be
limited to the website bucket prefix, CloudFront invalidations, and read-only
verification. The pipeline role needs only its source, artifact, and
CodeBuild actions.

To roll back, run `python scripts/rollback.py` in an approved operational
session. It restores every object from the recorded previous release, writes a
new manifest, invalidates CloudFront, and emits the release ID for subsequent
verification. The operation is bounded to the two recorded release prefixes.
