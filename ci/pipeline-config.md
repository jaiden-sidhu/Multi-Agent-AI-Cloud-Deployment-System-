# AWS CodePipeline setup

This repository is prepared for a GitHub-triggered CodePipeline in
`us-east-2`. The pipeline deploys the `website-changes` branch of
`jaiden-sidhu/csce-412-project-6` to the existing private S3 website bucket.

The pipeline uses separate test and production-deployment CodeBuild projects:

```text
GitHub push
  -> Source (CodeConnections)
  -> Test (buildspec-test.yml; no production write permissions)
  -> Manual approval
  -> Deploy and verify (buildspec.yml; pytest runs again before any S3 write)
```

The production CodeBuild action calls `scripts/ci_build.py`. That script
creates the versioned S3 release, promotes its files to the bucket root,
updates `release.json`, invalidates CloudFront, waits for invalidation
completion, and verifies the public website. Do not add a separate S3 deploy
action: it would bypass the release manifest and verification logic.

## 1. Confirm the AWS account and region

In PowerShell, confirm the active credentials before changing AWS resources:

```powershell
aws sts get-caller-identity --profile default
aws configure get region --profile default
```

Use the intended account and **US East (Ohio), `us-east-2`**, for the
CodeConnections connection, CodePipeline, CodeBuild projects, and artifact
bucket. The existing website bucket is `csce412-jaidenssidhu-site`. The
CloudFront distribution is `E2523MYAKFGP7F`, and the public hostname is
`csce412jaidenssidhu.me`.

## 2. Connect the private GitHub repository

1. In the AWS Console, switch to `us-east-2`.
2. Open **Developer Tools > Settings > Connections** (the menu may appear as
   **Settings > Connections**).
3. Choose **Create connection**, select **GitHub**, and name it
   `project6-github`.
4. Choose **Connect to GitHub** and complete the AWS GitHub App installation.
   Grant the app access to the private `jaiden-sidhu/csce-412-project-6`
   repository.
5. Return to AWS and finish creating the connection.
6. Confirm the connection status is **Available**. A connection left in
   **Pending** cannot retrieve source; the GitHub authorization must be
   completed in the console.

Do not put a GitHub personal access token in the buildspec, repository, or
CodeBuild environment.

## 3. Create a separate artifact bucket

CodePipeline needs an artifact bucket distinct from the website bucket.

1. Open **Amazon S3** in `us-east-2` and create a globally unique bucket, for
   example `csce412-project6-pipeline-artifacts-<unique-suffix>`.
2. Keep **Block all public access** enabled.
3. Keep default encryption enabled (SSE-S3 is sufficient for a same-account
   pipeline) and enable bucket versioning.
4. Do not configure this bucket as a website or use it as the CloudFront
   origin.

The pipeline service role and both CodeBuild roles will need limited access to
this artifact bucket. The CodeBuild roles need the permissions required to
read the input artifact and publish their output artifacts.

## 4. Create two CodeBuild projects

Create both projects in `us-east-2`. For each project:

1. Open **CodeBuild > Build projects > Create build project**.
2. Set **Source provider** to **CodePipeline** and **Artifacts** to
   **CodePipeline**.
3. Select a managed Linux image that supports Python 3.11 (for example,
   `aws/codebuild/standard:7.0`), with **Privileged** disabled.
4. Set the buildspec to the file indicated below.
5. Use a CodeBuild service role. Do not give the test role permissions to
   write to the website bucket or create CloudFront invalidations.

Create these projects:

| Project name | Buildspec | Permissions |
| --- | --- | --- |
| `project6-website-test` | `buildspec-test.yml` | Logs and pipeline artifacts only |
| `project6-website-deploy` | `buildspec.yml` | Logs, pipeline artifacts, website release writes, CloudFront invalidations |

Set these non-secret environment variables on **both** projects:

| Name | Value |
| --- | --- |
| `S3_BUCKET` | `csce412-jaidenssidhu-site` |
| `CLOUDFRONT_DISTRIBUTION_ID` | `E2523MYAKFGP7F` |
| `WEBSITE_DOMAIN` | `csce412jaidenssidhu.me` |

The projects run in `us-east-2`, so CodeBuild supplies the AWS region to the
AWS SDK. Do not set `AWS_PROFILE` in CodeBuild; the project service role is the
credential source. No OpenAI key is needed for deterministic build, test, or
deployment commands.

### Limit the deployment project's AWS permissions

The deployment CodeBuild role requires CloudWatch Logs and artifact-bucket
permissions in addition to the website permissions below. Scope the artifact
permissions to the dedicated artifact bucket; do not grant account-wide S3 or
CloudFront access.

Add a policy to the **deployment project role** and replace the example values
with the actual bucket, account, and distribution identifiers:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadReleaseManifestAndSnapshots",
      "Effect": "Allow",
      "Action": ["s3:GetObject"],
      "Resource": [
        "arn:aws:s3:::csce412-jaidenssidhu-site/release.json",
        "arn:aws:s3:::csce412-jaidenssidhu-site/releases/*"
      ]
    },
    {
      "Sid": "WriteWebsiteAndReleaseManifest",
      "Effect": "Allow",
      "Action": ["s3:PutObject"],
      "Resource": "arn:aws:s3:::csce412-jaidenssidhu-site/*"
    },
    {
      "Sid": "InvalidateAndCheckWebsiteDistribution",
      "Effect": "Allow",
      "Action": [
        "cloudfront:CreateInvalidation",
        "cloudfront:GetInvalidation"
      ],
      "Resource": "arn:aws:cloudfront::<account-id>:distribution/E2523MYAKFGP7F"
    }
  ]
}
```

The test project's role must not receive the policy above. Both roles still
need narrowly scoped permissions for their own CloudWatch log group and the
pipeline artifact bucket. Let the AWS console create service-role trust
policies, then review the resulting role policies rather than attaching
`AdministratorAccess`.

## 5. Create the CodePipeline

1. Open **CodePipeline > Pipelines > Create pipeline** in `us-east-2`.
2. Name it `project6-website-pipeline`.
3. Choose pipeline type **V2** and execution mode **QUEUED** so releases are
   processed in order.
4. Use the dedicated artifact bucket from step 3.
5. Let the wizard create a pipeline service role, then review its permissions.
   It needs to use the one GitHub connection, read/write pipeline artifacts,
   and start the two named CodeBuild projects. Do not grant it permission to
   write to the website bucket or invalidate CloudFront.
6. In the source stage, select **GitHub (via GitHub App / CodeConnections)**,
   choose the `project6-github` connection, repository
   `jaiden-sidhu/csce-412-project-6`, and branch `website-changes`.
7. Configure a **push** trigger for `website-changes`. Do not add a pull-request
   trigger unless pull requests should also run the pipeline.
8. Add a **Test** stage with a CodeBuild action:
   - Project: `project6-website-test`
   - Input artifact: the GitHub source artifact
   - Output artifact: `TestEvidence`
9. Add a **Manual approval** stage after Test. This ensures a passing test
   does not itself mutate production. Approve only after reviewing the source
   commit and test result.
10. Add a **DeployAndVerify** stage with a CodeBuild action:
    - Project: `project6-website-deploy`
    - Input artifact: the same GitHub source artifact
    - Use the project's default `buildspec.yml`
    - Output artifact: `ReleaseEvidence`
11. Review the pipeline and create it.

### Scope the GitHub connection permission

The pipeline service role needs `codeconnections:UseConnection` on the
specific connection ARN. Restrict its use to the required repository and
branch (replace the region, account, and connection UUID):

```json
{
  "Effect": "Allow",
  "Action": "codeconnections:UseConnection",
  "Resource": "arn:aws:codeconnections:us-east-2:<account-id>:connection/<connection-id>",
  "Condition": {
    "StringEquals": {
      "codeconnections:FullRepositoryId": "jaiden-sidhu/csce-412-project-6",
      "codeconnections:ProviderAction": "read",
      "codeconnections:BranchName": "website-changes"
    }
  }
}
```

Use the connection ARN prefix shown by AWS; older connections may use
`codestar-connections` in the ARN. Restrict the resource to that one ARN.

## 6. Run a safe first execution

1. Start with a commit that does not change website content, or use the latest
   existing commit on `newagents`.
2. In CodePipeline, confirm the **Source** stage identifies the expected
   repository, branch, and commit.
3. Confirm **Test** passes and the CodeBuild report publishes JUnit results
   from `outputs/test-results.xml`.
4. Approve the manual approval action only after checking the commit and
   results.
5. Confirm **DeployAndVerify** succeeds. It reruns pytest before writing to
   S3, then deploys, invalidates CloudFront, waits for the invalidation, and
   checks the public release marker.
6. Review the `ReleaseEvidence` artifact and CodeBuild logs. The website S3
   bucket must remain private.

After setup, a push to `newagents` starts the pipeline. A failed Test stage
cannot reach approval or deployment. A failed DeployAndVerify action is not
proof that production was restored: if the deployment already wrote objects,
review the verification evidence, run diagnosis, and perform the separately
approved bounded rollback with `scripts/rollback.py`. Confirm the public
release marker after recovery.

## 7. Verify configuration and trigger behavior

From PowerShell:

```powershell
aws codeconnections list-connections --region us-east-2
aws codepipeline get-pipeline --name project6-website-pipeline --region us-east-2
aws codepipeline list-pipeline-executions --pipeline-name project6-website-pipeline --region us-east-2
```

Make a harmless reviewed commit on `website-changes` and verify that it starts a new
execution. Check the source revision, test report, approval decision,
deployment release ID, CloudFront invalidation completion, and public
verification before describing the integration as demonstrated.

## Publish a reviewed change through the Pipeline Engineering Agent

From the project root on the `website-changes` branch, run:

```powershell
.venv\Scripts\python.exe main.py --mode publish --commit-message "Describe the change"
```

The agent validates the pipeline files, confirms the current branch and
`origin2` points to the expected Project 6 repository, lists changed files,
and runs the Automated Testing Agent. If tests pass, it asks for explicit
approval, stages only the listed changes, commits them, and pushes to
`origin2/website-changes` without force. Protected credential/key files are
rejected. The successful push triggers CodePipeline; its production manual
approval remains a separate step. The result is saved to
`outputs/pipeline-publish.json` and `logs/events.jsonl`.
