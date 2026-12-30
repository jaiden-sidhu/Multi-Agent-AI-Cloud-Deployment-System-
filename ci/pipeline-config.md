# Reusable CI/CD setup

This guide describes one way to connect the repository to a managed pipeline.
It contains placeholders only. Replace them with resources from an account and
domain you control before creating or changing anything.

The sample pipeline uses separate test and deployment build projects:

```text
Git push
  -> Source connection
  -> Test (buildspec-test.yml; no website-write permissions)
  -> Manual approval
  -> Deploy and verify (buildspec.yml)
```

The deployment build runs `scripts/ci_build.py`, which tests the site, saves a
versioned release, promotes its files to the active bucket, updates
`release.json`, invalidates the delivery cache, and verifies the configured
hostname. Do not add a separate upload action that bypasses this release flow.

## Before setup

Choose and record your own:

- Cloud account and region
- Source repository and branch
- Private website bucket
- Delivery distribution and hostname
- Pipeline artifact bucket

Use a local credential profile or role for manual setup. Never place access
keys, secret keys, Git tokens, account numbers, or resource-specific values in
source files. For a managed build, use its service role instead of local
credentials.

## Source connection

Create a source connection for the repository you control and grant it access
only to that repository. Select the branch you want to publish, typically
`main`. Do not put a personal access token in a buildspec or repository.

## Artifact storage and build projects

Create a dedicated, private artifact bucket in the pipeline's region. Keep
public access blocked, enable encryption and versioning, and do not use this
bucket as the website origin.

Create two build projects with pipeline-provided source and artifact settings:

| Project | Buildspec | Permissions |
| --- | --- | --- |
| `website-test` | `buildspec-test.yml` | Logs and pipeline artifacts only |
| `website-deploy` | `buildspec.yml` | Logs, artifacts, website release writes, cache invalidations |

Use a managed Linux image with the Python version required by
`requirements-ci.txt`. The test role must not be able to write to the website
bucket or change the delivery distribution.

Set these non-secret environment variables on the projects that need them:

| Name | Value |
| --- | --- |
| `S3_BUCKET` | `<website-bucket>` |
| `CLOUDFRONT_DISTRIBUTION_ID` | `<distribution-id>` |
| `WEBSITE_DOMAIN` | `<site-hostname>` |

Do not set `AWS_PROFILE` in a managed build; its service role provides
credentials. Configure the build region through the project environment.

## Least-privilege deployment permissions

Grant the deployment role only the permissions needed for its artifact bucket,
website bucket, and delivery distribution. For example, replace the placeholders
below with your own resource identifiers and review the actions before use:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadReleaseSnapshots",
      "Effect": "Allow",
      "Action": ["s3:GetObject"],
      "Resource": [
        "arn:aws:s3:::<website-bucket>/release.json",
        "arn:aws:s3:::<website-bucket>/releases/*"
      ]
    },
    {
      "Sid": "WriteWebsiteFiles",
      "Effect": "Allow",
      "Action": ["s3:PutObject"],
      "Resource": "arn:aws:s3:::<website-bucket>/*"
    },
    {
      "Sid": "InvalidateDeliveryCache",
      "Effect": "Allow",
      "Action": [
        "cloudfront:CreateInvalidation",
        "cloudfront:GetInvalidation"
      ],
      "Resource": "arn:aws:cloudfront::<account-id>:distribution/<distribution-id>"
    }
  ]
}
```

The build roles also need narrowly scoped permissions for their own log groups
and the artifact bucket. Avoid broad administrator policies.

## Pipeline stages

Create a pipeline with these stages:

1. **Source:** select your source connection, repository, and branch.
2. **Test:** run `website-test` and publish its test report.
3. **Approval:** review the source revision and passing test result.
4. **Deploy and verify:** run `website-deploy`; it runs tests again before
   writing website files.

The pipeline role should be able to use only the selected source connection,
read/write pipeline artifacts, and start the two build projects. It should not
have direct website-write permissions.

## Verify and publish

Confirm the source revision and test report before approving deployment.
Review the release evidence and verify that the live site passes the configured
checks. Do not treat a failed deployment step as proof that the previous site
was restored; inspect the report and use the bounded rollback flow when needed.

The local publish agent can also push a reviewed change:

```powershell
python main.py --mode publish --commit-message "Describe the change"
```

Set `EXPECTED_REPOSITORY` to your repository's `owner/name`, and set
`GIT_REMOTE` and `GIT_BRANCH` to the intended push target. The agent checks the
remote, runs tests, lists the files, and asks for approval before committing
and pushing.
