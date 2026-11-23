# CSCE 412 Project 5 — SidhuTech Multi-Agent Cloud Website

A five-page static website deployed on AWS, supported by a custom Python multi-agent system that analyzes requirements, reviews and edits website content, deploys approved changes, verifies security and availability, and assists with failure recovery.

**Live website:** https://csce412jaidenssidhu.me/

## Architecture

**Website delivery:** Browser → Route 53 DNS → CloudFront (HTTPS / ACM TLS certificate) → private S3 bucket (Origin Access Control).

- **S3:** `csce412-jaidenssidhu-site` (`us-east-2`), with Block Public Access enabled and no public S3 website endpoint.
- **CloudFront:** distribution `E2523MYAKFGP7F`, with an S3 REST origin, Origin Access Control (OAC), HTTP-to-HTTPS redirects, and `index.html` as the default root object.
- **ACM:** public certificate for `csce412jaidenssidhu.me` in `us-east-1` (required for CloudFront).
- **Route 53:** DNS records for the custom domain, registered through Namecheap.

The website includes `index.html`, `about.html`, `services.html`, `projects.html`, `contact.html`, `404.html`, shared CSS/JS, and a client-side interaction. No continuously running backend is required.

## Specialized AI agents

| Agent | Responsibility | Main result |
| --- | --- | --- |
| Requirements | Interprets the requested change and decomposes it into tasks and risks | `outputs/requirements.json` |
| Developer | Inspects local HTML/CSS/JS, proposes minimal changes, requests approval, applies validated edits, and reinspects | `outputs/developer.json` |
| Deployment | Inspects real AWS resources with `boto3`, analyzes configuration, and uploads website files to S3 after human approval | `outputs/deployment.json` |
| Verification | Performs real HTTP, TLS, S3, ACM, and CloudFront checks and asks the LLM to diagnose observations | `outputs/verification.json` |
| Pipeline Engineering | Validates the CodePipeline/CodeBuild stages and required automation files | pipeline stage report |
| Automated Testing | Runs the deterministic pre-deployment test gate and reports machine-readable results | `outputs/test-results.xml` |
| Failure Diagnosis | Consumes recorded test or production evidence and identifies the affected stage and corrective action | diagnosis result |
| Recovery Coordination | Identifies the bounded rollback operation and requires approval before recovery | rollback result |

`main.py` coordinates the agents. They exchange structured Python/JSON results rather than manually copied chatbot responses. Approved tools are located in `tools/`. Agent events and approvals are recorded in `logs/events.jsonl`.

Project 6 adds [`buildspec.yml`](buildspec.yml), [`scripts/ci_build.py`](scripts/ci_build.py),
and [`scripts/rollback.py`](scripts/rollback.py). CodePipeline invokes CodeBuild on
pushes to the deployment branch. Tests run before any deployment; successful commits
are stored under a release prefix, promoted atomically at the S3 object level, marked
in `release.json`, and followed by a CloudFront invalidation and public verification.
See [`ci/pipeline-config.md`](ci/pipeline-config.md) for the setup and least-privilege
permissions.

**Safety:** LLM suggestions are not proof of successful execution. Tool results and deterministic checks are authoritative. File edits and infrastructure changes require human approval. The system uses an allowlist of tools, not arbitrary LLM-generated shell commands.

## Requirements

- Python 3.10 or later
- AWS CLI v2 and an AWS account/profile permitted to inspect and update the relevant S3 and CloudFront resources
- An OpenAI API key with access to the selected model (API billing is separate from ChatGPT)
- Internet access
- Windows PowerShell for the example commands (equivalent shell commands work elsewhere)

## Local setup

From the project root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install "botocore[crt]" pytest
Copy-Item .env.example .env
New-Item -ItemType Directory -Force outputs, logs, evidence
```

`botocore[crt]` supports the newer AWS CLI login credential provider in Python. If `pytest` and `botocore[crt]` are needed on every setup, add them to `requirements.txt`.

Edit `.env` (do not commit it):

```ini
OPENAI_API_KEY=your_api_key_here
OPENAI_MODEL=gpt-4.1-mini
AWS_PROFILE=default
AWS_REGION=us-east-2
S3_BUCKET=csce412-jaidenssidhu-site
CLOUDFRONT_DISTRIBUTION_ID=E2523MYAKFGP7F
WEBSITE_DOMAIN=csce412jaidenssidhu.me
```

Select a model actually available to your API account.

## AWS authentication

Set up an AWS profile using the authentication method allowed by your account. For a personal account with a supported AWS CLI and IAM identity, the browser login flow can be used:

```powershell
aws login --profile default
aws sts get-caller-identity
```

Check Python access:

```powershell
python -c "import boto3; print(boto3.Session(profile_name='default').client('sts').get_caller_identity()['Arn'])"
```

Do **not** commit credentials, paste secrets into logs, or use an unrestricted root account for agent operations. Keep permissions scoped to the required resources.

## Run the agents

All commands are run from the project root with `.venv` activated.

| Command | Operation |
| --- | --- |
| `python main.py --mode local` | Run requirements and developer analysis; request approval for proposed local edits |
| `python main.py --mode inspect` | Run local agents, then read S3/CloudFront configuration without uploading |
| `python main.py --mode deploy` | Run local agents, inspect AWS, request approval, and upload the website to S3 |
| `python main.py --mode verify` | Test website responses, HTTPS, S3 privacy, ACM, bucket policy, and CloudFront OAC |
| `python main.py --mode repair` | Request approval before restoring CloudFront's default root object to `index.html` |

The high-level request is defined in `main.py` (the `REQUEST` string); update it to describe a task before running `local` or `deploy`.

The Developer Agent can propose edits to allowed website files. Review each proposed old/new text replacement before approving it. The Deployment Agent uploads the local `website/` directory; it does not automatically create all AWS infrastructure from scratch.

After a content update, CloudFront may serve cached files. To refresh its cache:

```powershell
aws cloudfront create-invalidation --distribution-id E2523MYAKFGP7F --paths "/*"
```

## Verification

```powershell
python main.py --mode verify
```

The verification report records:

1. HTTPS homepage reachability and all five main pages (expected HTTP 200).
2. HTTP-to-HTTPS redirect (expected 301/302 with an HTTPS destination).
3. Custom missing-page response (expected 404).
4. Anonymous direct S3 object access (expected 403 or another denial).
5. Live TLS certificate trust, hostname, validity interval, and TLS version.
6. ACM certificate status and domain coverage.
7. S3 Block Public Access and the bucket policy's distribution-scoped CloudFront read grant.
8. CloudFront OAC signing configuration and response headers.

The S3 policy checker accepts an exact `AWS:SourceArn` match under `StringEquals`, `ArnEquals`, or `ArnLike`. A policy with `ArnLike` and the exact CloudFront distribution ARN is not automatically insecure. Review the recorded evidence rather than relying on the LLM summary alone.

The output includes `status` and per-check pass/fail fields. A successful HTTP response alone does not prove every security property.

Run local tests if present:

```powershell
python -m pytest tests/ -v
```

## Controlled failure and recovery demonstration

**Only test on your own resources, after saving a healthy baseline.** Changing the distribution can briefly interrupt the website.

1. Run `python main.py --mode verify`; save the passing JSON report.
2. In CloudFront, change the default root object from `index.html` to a nonexistent file such as `missing-homepage.html`.
3. Wait for the distribution to deploy: `aws cloudfront wait distribution-deployed --id E2523MYAKFGP7F`.
4. Run `python main.py --mode verify` again. The root URL should fail while `/index.html` can still work; the agent should diagnose the mismatched default root object.
5. Save the failing report and agent logs.
6. Run `python main.py --mode repair`, inspect the proposed change, and approve restoring `index.html`.
7. Wait for CloudFront to deploy and rerun verification. Save the recovery report showing the site working again.

Do not claim recovery succeeded based only on an `update_submitted_wait_for_deployment` response; record a **post-repair passing verification**.

## Reproducibility and current limitations

Website deployment, resource inspection, verification, and the specific default-root-object repair can be repeated with the supplied commands. Initial cloud infrastructure was configured using the AWS console and the documented settings below; **a fully automatic infrastructure-from-scratch provisioning tool has not yet been implemented**.

To recreate the environment manually in a separate, authorized AWS account:

1. Register a domain with Namecheap and create a public Route 53 hosted zone. Delegate the registrar nameservers to Route 53.
2. Create a private S3 bucket (Block Public Access enabled; static website hosting disabled); upload website files to its root.
3. Request an ACM public certificate in `us-east-1`, validate it with the ACM-provided Route 53 CNAME, and retain that record for renewals.
4. Create a CloudFront distribution with the S3 REST origin, OAC with `sigv4`/`always` signing, `index.html` default root, redirect HTTP to HTTPS, custom domain, and the ACM certificate.
5. Apply a bucket policy granting `s3:GetObject` to `cloudfront.amazonaws.com` scoped to **that specific distribution ARN**. Do not enable public S3 access.
6. Configure CloudFront custom error responses for missing pages and create the Route 53 alias record pointing the domain to CloudFront.
7. Populate `.env`, then run inspection, deployment, and verification modes.

`config/infrastructure.example.json` documents intended settings if present. `scripts/export_infrastructure.py` can capture a read-only snapshot in `evidence/infrastructure_snapshot.json`; this snapshot **documents** a configuration but does not recreate it. The Namecheap domain purchase/delegation and changes requiring approval remain human actions.

Avoid running any new infrastructure-creation script against the working distribution without a reviewed dry run; duplicate resources may incur charges.

## Project layout

```text
Project5/
├── agents/                 # Requirements, developer, deployment, verification
├── tools/                  # Approved website, AWS, HTTP, and security functions
├── website/                # HTML, CSS, JS and images
├── tests/                  # Local tests, including test_website.py
├── scripts/                # Agent-run wrappers and AWS inspection/export tools
├── config/                 # Intended infrastructure settings (if present)
├── evidence/               # Sanitized reports selected for submission
├── outputs/                # Generated results (gitignored)
├── logs/                   # Agent actions and approvals (gitignored)
├── main.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Evidence and submission

For the course submission, preserve **real, sanitized** evidence of task assignment, agent communication, tool execution, approvals, successful security checks, a controlled failure, diagnosis, correction, and recovery. Representative files can be copied from `outputs/` and `logs/` into `evidence/` after removing sensitive details.

The project deliverables also include a **private GitHub repository** (add instructors/TAs as collaborators), a technical PDF report with cloud and agent architecture diagrams, a three-minute demonstration/live demo as directed by the course, and the HTTPS website URL. Keep the website available until grading is complete.

## AI use and limitations

OpenAI's API is used for task analysis, website improvement suggestions, infrastructure interpretation, and failure diagnosis. Python functions execute approved file and AWS operations. Agent output must be checked against actual evidence; an LLM can make incorrect claims, and not all potential infrastructure problems are automatically recoverable. The project does not train or fine-tune a model.

Do not commit `.env`, AWS credentials, API keys, or unsanitized logs.
