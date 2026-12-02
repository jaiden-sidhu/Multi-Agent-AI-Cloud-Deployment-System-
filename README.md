# CSCE 412 Project 6 - My CI/CD and Recovery System

This repository contains my CSCE 412 Project 6 implementation. I started with
the five-page SidhuSolutions website and multi-agent system that I built for
Project 5, then extended it with automated testing, deployment, production
verification, failure diagnosis, and a bounded rollback process.

The live Project 5 website is still available at:

**https://csce412jaidenssidhu.me/**

## What I Built

My system is designed to keep the static website on AWS secure while reducing
manual deployment work. A source change is tested before deployment, successful
files are promoted to S3, CloudFront is invalidated, and the public website is
checked after the release. If verification fails, I can identify the affected
release and restore the previous known-good version.

The release flow is:

**GitHub -> CodePipeline -> CodeBuild -> S3 -> CloudFront -> live HTTPS website**

I kept the normal build and deployment operations deterministic. The agents help
analyze evidence and coordinate work, but they do not replace the test suite or
make unrestricted AWS changes.

## My AWS Setup

I have continued using the AWS infrastructure created in Project 5:

- **S3:** `csce412-jaidenssidhu-site` in `us-east-2`
- **CloudFront:** distribution `E2523MYAKFGP7F`
- **Origin:** the private S3 REST endpoint
- **CloudFront access:** Origin Access Control (OAC)
- **Certificate:** ACM certificate for `csce412jaidenssidhu.me`
- **DNS:** Route 53 records pointing the domain to CloudFront
- **Domain registration:** Namecheap

The S3 bucket is not public, static website hosting is not being used, and
direct object URLs should remain inaccessible. Visitors reach the site through
CloudFront and HTTPS.

## My CI/CD Files

I added the following Project 6 files:

| File | What I use it for |
| --- | --- |
| `buildspec.yml` | Defines the CodeBuild build and test entrypoint |
| `scripts/ci_build.py` | Runs tests, creates a release ID, deploys, invalidates CloudFront, and verifies production |
| `scripts/rollback.py` | Restores the previous complete S3 release and verifies recovery |
| `ci/pipeline-config.md` | Documents the CodePipeline setup and IAM permissions |
| `tests/test_website.py` | Executes the local website quality checks |
| `agents/pipeline_agent.py` | Checks pipeline files, runs the test gate, and commits/pushes approved changes to GitHub |
| `agents/testing_agent.py` | Runs and interprets the pre-deployment test gate |
| `agents/diagnosis_agent.py` | Produces evidence-based failure analysis |
| `agents/recovery_agent.py` | Coordinates the bounded rollback operation |

The pipeline test gate has to pass before deployment is allowed. A successful
release is copied under `releases/<commit-or-release-id>/` and its active files
are promoted to the S3 bucket root. I also record the active release and
previous known-good release in `release.json`.

## My Multi-Agent System

I now have more than five specialized roles across the combined Project 5 and
Project 6 system:

| Agent | My implementation |
| --- | --- |
| Requirements | Reads my request and turns it into structured tasks and risks |
| Developer | Inspects the website, proposes approved edits, and reinspects the result |
| Deployment | Checks AWS configuration and uploads only after human approval |
| Verification | Tests live HTTPS, pages, TLS, S3 privacy, ACM, and CloudFront behavior |
| Pipeline Engineering | Verifies the Project 6 pipeline files and stage structure |
| Automated Testing | Runs the website tests and reports machine-readable results |
| Failure Diagnosis | Uses real test and verification evidence to identify likely root causes |
| Recovery Coordination | Identifies recovery work and keeps rollback bounded and approved |

The agents exchange structured JSON results through `main.py`, `outputs/`, and
`logs/events.jsonl`. An LLM can help interpret evidence, but the Python tools
remain responsible for file checks and AWS operations.

## Requirements

I use:

- Python 3.10 or newer
- The project virtual environment
- AWS CLI v2
- An AWS profile with limited access to the website bucket and CloudFront
- An OpenAI API key for agent analysis
- Internet access
- Windows PowerShell for the commands below

## Local Setup

I run these commands from the project directory:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install "botocore[crt]" pytest
Copy-Item .env.example .env
New-Item -ItemType Directory -Force outputs, logs, evidence
```

I copy the following values into `.env`, then keep that file out of Git:

```ini
OPENAI_API_KEY=your_api_key_here
OPENAI_MODEL=gpt-4.1-mini
AWS_PROFILE=default
AWS_REGION=us-east-2
S3_BUCKET=bucket_name_here
CLOUDFRONT_DISTRIBUTION_ID=cloudfront_id_here
WEBSITE_DOMAIN=csce412jaidenssidhu.me
DEPLOY_BRANCH=website-changes
RELEASE_PREFIX=releases
GIT_REMOTE=origin2
GIT_BRANCH=website-changes
```

The CloudFront ID above must match the distribution I am actually deploying
to.

I authenticate with AWS separately:

```powershell
aws login --profile default
aws sts get-caller-identity
```

I do not commit credentials or API keys. My agent permissions are limited to
the website bucket, the target CloudFront distribution, and verification
operations.

## How I Run the System

| Command | Purpose |
| --- | --- |
| `python main.py --mode local` | Run requirements and developer analysis for a local website change |
| `python main.py --mode inspect` | Inspect the existing AWS configuration without uploading |
| `python main.py --mode deploy` | Request approval and upload website files to S3 |
| `python main.py --mode verify` | Check the live HTTPS website and AWS security configuration |
| `python main.py --mode repair` | Require approval before restoring the CloudFront root object |
| `python main.py --mode pipeline` | Validate pipeline files and run the local evidence-producing quality gate |
| `python main.py --mode publish --commit-message "Describe the change"` | Test changes, request approval, then commit and push to the configured CodePipeline source branch |
| `python main.py --mode diagnose` | Analyze an existing verification report |
| `python main.py --mode rollback` | Show the bounded rollback operation and require explicit approval before it runs |

For a local change, I update `REQUEST` in `main.py`, run `--mode local`, review
the Developer Agent's proposed replacements, and approve only the edits I want.

To publish reviewed working-tree changes through the Pipeline Engineering
Agent, I run:

```powershell
.venv\Scripts\python.exe main.py --mode publish --commit-message "Describe the change"
```

The agent checks the configured branch and `origin2` repository, runs the
Automated Testing Agent, lists the files it plans to include, and asks for
explicit approval before committing and pushing. It refuses to publish
credential/key files or push if tests fail. A successful push to
`website-changes` triggers the AWS CodePipeline Source stage; the pipeline's
separate production approval gate still applies.

## Automated Testing

I run the website tests with:

```powershell
.venv\Scripts\python.exe -m pytest tests -v --junitxml=outputs/test-results.xml
```

My tests currently verify:

- All five required website pages exist.
- Main navigation links point to valid pages.
- Internal navigation targets exist.
- CSS, JavaScript, 404, and image assets exist.
- Required page structure and mobile viewport metadata are present.
- The services FAQ is wired to its answer and script behavior.
- A homepage release-ID marker is present.

I also run the pipeline quality gate with:

```powershell
.venv\Scripts\python.exe scripts/ci_build.py --check-only
```

This performs the same pytest gate and returns a commit-based release ID. The
JUnit results are written to `outputs/test-results.xml`.

## Deploying a Release

When CodeBuild runs `buildspec.yml`, it executes:

```text
python scripts/ci_build.py
```

The script performs the following sequence:

1. Determines the source commit or configured release ID.
2. Runs the mandatory pytest suite.
3. Stops immediately if the tests fail.
4. Copies the website files to a versioned release prefix.
5. Promotes the release to the active S3 bucket root.
6. Updates `release.json`.
7. Invalidates `/*` in CloudFront.
8. Requests the public HTTPS domain and compares the release ID.

I have kept deployment and cache invalidation tied to actual AWS calls. The
script does not report success merely because it reached a later line.

I can test the release logic without AWS writes:

```powershell
.venv\Scripts\python.exe scripts/ci_build.py --release-id TEST-RELEASE --dry-run
```

## Production Verification

I verify the live deployment with:

```powershell
.venv\Scripts\python.exe main.py --mode verify
```

This produces `outputs/verification.json` and checks:

- The custom domain returns 200 over HTTPS.
- HTTP redirects to HTTPS.
- All required pages return 200.
- Missing pages return 404.
- Direct anonymous S3 access is denied.
- The TLS certificate is trusted and matches the hostname.
- ACM reports an issued certificate.
- S3 public access blocks are enabled.
- The bucket policy is scoped to the expected CloudFront distribution.
- CloudFront uses OAC signing and has the expected viewer policy.

I treat all of these checks as the verification result, not just whether the
homepage happens to load.

## Rollback and Recovery

Before recovery can happen, I keep a known-good release in the versioned S3
release prefix and record it in `release.json`. The first release is the
baseline; later successful deployments record the previous release.

I inspect recovery readiness with:

```powershell
.venv\Scripts\python.exe main.py --mode rollback
```

When I need to perform the actual rollback, I run:

```powershell
.venv\Scripts\python.exe scripts/rollback.py
```

The script:

1. Reads the active and previous release IDs.
2. Copies every file from the previous release prefix back to the S3 root.
3. Updates `release.json`.
4. Invalidates the CloudFront cache.
5. Requests the public domain again.
6. Requires the previous release-ID marker to be visible before reporting success.

I keep this operation bounded to the recorded previous release. It does not
accept arbitrary infrastructure instructions or generate unrestricted AWS
changes.

## My Controlled Failure Test

For my recovery demonstration, I save a known-good verification report and then
create one controlled failure. I have used the existing CloudFront default root
object as a safe example:

1. Run `python main.py --mode verify` and save the passing report.
2. Change the CloudFront default root object to a nonexistent file.
3. Wait for CloudFront deployment.
4. Run verification again.
5. Save the failing evidence and diagnosis.
6. Run the approved repair or rollback flow.
7. Wait for the change and rerun verification.

I only record recovery as successful after the public website passes a
post-repair verification.

## Project 6 Evidence

I keep generated evidence outside Git where possible:

```text
evidence/
outputs/
logs/
```

For Project 6 submission, I plan to preserve sanitized copies of:

- The GitHub push and pipeline execution
- CodeBuild build and test logs
- JUnit test results
- S3 deployment and release manifests
- CloudFront invalidation output
- Live production verification
- The deliberate failed validation
- Agent communication and failure diagnosis
- The rollback and post-recovery verification

I remove credentials and unnecessary AWS account details before using these
files in my report or demonstration.

## What Is and Is Not Yet Automated

The website, agents, tests, verification, release script, and bounded recovery
script are implemented in this repository. I also have the existing Project 5
S3, CloudFront, Route 53, and ACM infrastructure.

At the end of my AWS testing, no CodePipeline or CodeBuild project was
configured in my account yet, and no `release.json` existed in S3. Because of
that, the remaining setup work is to create the GitHub source connection,
CodePipeline, and CodeBuild project, then prove the GitHub push and AWS release
experiments end to end.

## Project Layout

```text
Project5/
├── agents/                 # My requirements, developer, AWS, verification, and Project 6 agents
├── tools/                  # Website, AWS, HTTP, and security helpers
├── website/                # The five-page static website
├── tests/                  # pytest checks
├── scripts/                # Deployment, verification, CI, and rollback tools
├── ci/                     # Pipeline documentation
├── evidence/               # Sanitized submission evidence
├── outputs/                # Generated reports (gitignored)
├── logs/                   # Agent events and approvals (gitignored)
├── buildspec.yml
├── main.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Submission and Demonstration

For the course submission, I will share the private GitHub repository with the
instructors and TAs, submit my technical PDF report, and preserve the working
HTTPS website until grading is complete.

My report and demonstration cover:

- The CI/CD architecture
- The agent architecture
- Automated testing
- Release identification and CloudFront cache handling
- Failure detection and rollback
- The successful release experiment
- The failed pre-deployment experiment
- The post-deployment failure and recovery experiment
- My AI usage and engineering decisions
- Lessons learned
