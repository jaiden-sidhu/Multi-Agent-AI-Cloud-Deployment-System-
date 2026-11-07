"""Print how existing S3 bucket policy statements authorize CloudFront. Read-only."""
import json
import os
from dotenv import load_dotenv
from pathlib import Path
import boto3

load_dotenv(Path(__file__).resolve().parents[1] / '.env')
s = boto3.Session(profile_name=os.getenv('AWS_PROFILE','default'), region_name=os.getenv('AWS_REGION','us-east-2'))
s3 = s.client('s3')
bucket = os.environ['S3_BUCKET']
policy = json.loads(s3.get_bucket_policy(Bucket=bucket)['Policy'])
statements = policy.get('Statement', [])
if isinstance(statements, dict):
    statements = [statements]

expected = f"arn:aws:cloudfront::{s.client('sts').get_caller_identity()['Account']}:distribution/{os.environ['CLOUDFRONT_DISTRIBUTION_ID']}"
print('Expected CloudFront SourceArn:', expected)
for index, st in enumerate(statements, 1):
    principal = st.get('Principal')
    condition = st.get('Condition', {})
    print('\nStatement', index)
    print(' Effect:', st.get('Effect'))
    print(' Principal:', json.dumps(principal))
    print(' Action:', json.dumps(st.get('Action')))
    print(' Resource:', json.dumps(st.get('Resource')))
    print(' Condition:', json.dumps(condition))
    for operator, vals in condition.items():
        for key, val in vals.items():
            if key.lower() == 'aws:sourcearn':
                actual = val if isinstance(val, list) else [val]
                print(' SourceArn exact match:', expected in actual, '; operator:', operator)
print('\nThis script does not change the bucket policy.')
