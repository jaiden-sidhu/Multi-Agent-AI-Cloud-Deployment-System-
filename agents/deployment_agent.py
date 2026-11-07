import os
from botocore.exceptions import ClientError
from tools.common import ask_llm, approve, save_result
from tools.aws_tools import (
    inspect_aws,
    upload_website,
    invalidate_cloudfront,
    configure_cloudfront_error_page,
    restore_default_root_object,
)

SYSTEM = """
You are a secure cloud deployment advisor.
Interpret only verified AWS inspection data and local website validation.
Only S3, CloudFront, Route 53, and ACM are permitted, and Python performs the
actual AWS calls.

Return one JSON object with assessment, should_upload, risks, and a
post_upload_actions array.
Set should_upload to true only when deployment was explicitly requested,
website_build_status is "passed", and the inspected infrastructure is usable.
Set it to false for failed validation, missing configuration, or inspection
uncertainty. Never claim an upload or invalidation succeeded.
The required post-upload actions are configuring /404.html for missing
resources and invalidating CloudFront for "/*".
"""

def run(website_result, upload=False):
    if not os.getenv('S3_BUCKET') or not os.getenv('CLOUDFRONT_DISTRIBUTION_ID'):
        return {
            'status': 'not_configured',
            'message': 'Configure S3_BUCKET and CLOUDFRONT_DISTRIBUTION_ID.'
        }

    # Step 1: Inspect real AWS infrastructure
    evidence = inspect_aws()

    # Step 2: Ask the LLM to analyze the configuration
    decision = ask_llm(
        'deployment',
        SYSTEM,
        {
            'website_build_status': website_result['status'],
            'missing_content': website_result.get('missing_content', []),
            'aws_inspection': evidence,
            'deployment_requested': upload
        },
        ['assessment', 'should_upload', 'risks', 'post_upload_actions']
    )

    uploaded = None
    status = 'inspected'

    # Step 3: Explicit deployment request
    if upload:
        if website_result['status'] != 'passed':
            status = 'blocked'
            print('Deployment blocked: local website checks failed.')
        elif decision.get('should_upload') is not True:
            status = 'blocked_by_decision'
            print('Deployment blocked: deployment advisor did not approve the upload.')

        else:
            bucket = evidence['bucket']

            print('\nDeployment Agent Assessment:')
            print(decision['assessment'])

            if decision.get('risks'):
                print('\nPotential risks:')
                for risk in decision['risks']:
                    print('-', risk)

            print('\nDeployment requested.')
            print('Destination: s3://' + bucket + '/')

            # Step 4: Require human approval
            if approve('Upload local website files to S3 bucket ' + bucket + '?'):
                try:
                    # Step 5: Execute approved AWS tool
                    uploaded = upload_website()
                    uploaded['cloudfront_error_page'] = configure_cloudfront_error_page()
                    uploaded['cloudfront_invalidation'] = invalidate_cloudfront()
                    status = 'deployed'
                    print('Website upload and CloudFront invalidation completed successfully.')
                except (ClientError, OSError, ValueError) as error:
                    status = 'failed'
                    uploaded = {'error': str(error)}
                    print('Deployment failed:', error)
            else:
                status = 'not_approved'
                print('Deployment canceled.')

    # Step 6: Save execution results
    result = {
        'status': status,
        'aws': evidence,
        'decision': decision,
        'upload': uploaded
    }

    save_result('deployment.json', result)
    return result


def repair_default_root():
    if approve('Change CloudFront default root object to index.html?'):
        return restore_default_root_object()
    return {'status': 'not_approved'}
