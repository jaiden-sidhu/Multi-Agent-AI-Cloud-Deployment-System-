import os
from tools.common import ask_llm, save_result
from tools.web_checks import verify_domain
from tools.aws_tools import inspect_aws
from tools.security_checks import verify_security

SYSTEM = """You are a cloud verification and failure diagnosis agent.
Analyze only recorded HTTP, TLS, and AWS observations.
Never claim an unperformed test passed.
When failures exist, diagnose likely causes and recommend safe next steps.
Return JSON containing status (pass/fail/inconclusive), diagnosis,
and recommended_action.

IMPORTANT:
The deterministic verification results are authoritative.

If deterministic_pass is false, your analysis status
must not be "pass".

Identify every failed security check explicitly.
Do not dismiss failed checks because the website
appears functional.

Distinguish:
- Confirmed failures
- Missing evidence
- Possible false negatives in verification tools

Never claim all checks passed if one failed.
"""


def run():
    domain = os.getenv('WEBSITE_DOMAIN', '').strip()
    if not domain:
        return {'status': 'not_configured', 'message': 'Set WEBSITE_DOMAIN in .env'}

    checks = verify_domain(domain)
    aws = inspect_aws()  # Requires S3_BUCKET and CLOUDFRONT_DISTRIBUTION_ID
    security = verify_security(domain, aws)
    overall_pass = checks['basic_pass'] and security['passed']

    decision = ask_llm(
        'verification', SYSTEM,
        {'http_evidence': checks, 'aws_inspection': aws,
         'security_evidence': security, 'deterministic_pass': overall_pass},
        ['status', 'diagnosis', 'recommended_action']
    )
    result = {
        'status': 'passed' if overall_pass else 'failed',
        'evidence': checks,
        'security': security,
        'aws': aws,
        'llm_analysis': decision,
    }
    save_result('verification.json', result)
    return result
