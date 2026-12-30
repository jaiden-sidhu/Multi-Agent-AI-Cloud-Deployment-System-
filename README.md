# Personal Website Toolkit

A small personal website starter paired with a Python agent workflow for
reviewing site changes, testing, deployment, verification, diagnosis, and
recovery. The website and local checks work without cloud configuration. The
deployment tools are retained, but no live domain or cloud resource is
configured in this repository.

## Features

- Five-page responsive website with theme toggle, FAQ interactions, and a
  contact-form example.
- Requirements and developer agents that inspect the website and propose
  bounded, approval-based edits.
- Deployment and verification agents for a private object-storage bucket and
  content-delivery distribution.
- Pipeline, testing, diagnosis, and bounded rollback workflows.
- Tests for site structure, pipeline publishing safeguards, and deployment
  helpers.

## Project structure

```text
agents/       Requirements, development, deployment, verification, pipeline,
              testing, diagnosis, and recovery agents
tools/        Website, security, HTTP, and cloud helpers
website/      Static site pages, styles, scripts, and artwork
tests/        Automated checks
scripts/      CI, deployment, infrastructure export, verification, and rollback
ci/           Pipeline configuration guide
main.py       Workflow entry point
```

## Local setup

Use Python 3.10 or newer. In PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
New-Item -ItemType Directory -Force outputs, logs, evidence
```

Set `OPENAI_API_KEY` and `OPENAI_MODEL` in `.env` to enable agent analysis.
The static site and deterministic tests do not require an OpenAI key.

Run the local website workflow and tests:

```powershell
python main.py --mode local
python -m pytest tests -v
```

To preview the static files directly, serve the `website` directory with any
local static-file server.

## Configuration

`.env.example` contains blank cloud settings. Set values only for resources
that you own and have configured:

| Setting | Purpose |
| --- | --- |
| `AWS_PROFILE` | Local credential profile; use an AWS role/profile rather than storing access keys |
| `AWS_REGION` | Region for the configured resources |
| `S3_BUCKET` | Private bucket used for website files and release snapshots |
| `CLOUDFRONT_DISTRIBUTION_ID` | Distribution used for delivery and cache invalidation |
| `WEBSITE_DOMAIN` | Hostname used by the live-site verification workflow |
| `RELEASE_PREFIX` | Prefix for versioned website releases |
| `EXPECTED_REPOSITORY` | `owner/repository` that the publish agent is allowed to push to |
| `GIT_REMOTE`, `GIT_BRANCH` | Git remote and branch used by the publish workflow |

Cloud settings are intentionally blank. Do not add access keys, account IDs,
resource identifiers, or private hostnames to source files. For CI, use the
build service's role instead of local profile credentials.

## Workflow commands

| Command | Purpose |
| --- | --- |
| `python main.py --mode local` | Run requirements and website-development agents |
| `python main.py --mode inspect` | Run local checks and inspect configured cloud resources |
| `python main.py --mode deploy` | Request approval before uploading site files |
| `python main.py --mode verify` | Verify the configured live site and cloud settings |
| `python main.py --mode repair` | Request approval before repairing the delivery root object |
| `python main.py --mode pipeline` | Validate pipeline files and run automated checks |
| `python main.py --mode publish --commit-message "Describe the change"` | Test, approve, commit, and push to the configured repository |
| `python main.py --mode diagnose` | Analyze a saved verification report |
| `python main.py --mode rollback` | Review rollback readiness and require approval |

The publish workflow requires `EXPECTED_REPOSITORY` to be set and checks that
the configured Git remote matches it before committing or pushing. It also
blocks credential files and requires passing tests and explicit approval.

See [ci/pipeline-config.md](./ci/pipeline-config.md) for a reusable CI/CD setup
guide. The tests can be run independently:

```powershell
python -m pytest tests -v --junitxml=outputs/test-results.xml
python scripts/ci_build.py --check-only
```

## Personalizing the website

Replace the sample name and copy in `website/`, update the project examples,
and add only contact details you want to publish. The contact form is a
front-end example; connect it to a service only after choosing how submissions
should be handled.
