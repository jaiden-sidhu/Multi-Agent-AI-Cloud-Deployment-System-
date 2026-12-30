"""Export a read-only snapshot of the configured website infrastructure.

Run from project root with .env values populated. Requires boto3 and python-dotenv.
Does not create, change, or delete any AWS resources.
"""
import json
import os
from datetime import date, datetime
from pathlib import Path
from dotenv import load_dotenv
import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')

bucket = os.environ['S3_BUCKET']
distribution_id = os.environ['CLOUDFRONT_DISTRIBUTION_ID']
domain = os.environ['WEBSITE_DOMAIN'].strip().lower()
profile = os.getenv('AWS_PROFILE', 'default')
region = os.getenv('AWS_REGION') or None
session = boto3.Session(profile_name=profile, region_name=region)
s3 = session.client('s3')
cf = session.client('cloudfront')
r53 = session.client('route53')
account = session.client('sts').get_caller_identity()['Account']

def json_safe(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    return value


def main():
    dist = cf.get_distribution(Id=distribution_id)['Distribution']
    cfg = dist['DistributionConfig']
    bucket_policy = json.loads(s3.get_bucket_policy(Bucket=bucket)['Policy'])
    public_block = s3.get_public_access_block(Bucket=bucket)['PublicAccessBlockConfiguration']
    bucket_region = s3.get_bucket_location(Bucket=bucket).get('LocationConstraint') or 'us-east-1'
    zone = None
    paginator = r53.get_paginator('list_hosted_zones')
    for response in paginator.paginate():
        for item in response['HostedZones']:
            if item['Name'].rstrip('.').lower() == domain and not item['Config'].get('PrivateZone', False):
                zone = item
                break
        if zone:
            break
    dns_records = []
    if zone:
        for response in r53.get_paginator('list_resource_record_sets').paginate(HostedZoneId=zone['Id']):
            for record in response['ResourceRecordSets']:
                if record.get('Type') in ('A', 'AAAA', 'NS', 'SOA', 'CNAME'):
                    dns_records.append(record)
    origin_access_controls = []
    for origin in cfg['Origins'].get('Items', []):
        oid = origin.get('OriginAccessControlId')
        if oid:
            origin_access_controls.append({
                'id': oid,
                'config': cf.get_origin_access_control(Id=oid)['OriginAccessControl']['OriginAccessControlConfig'],
            })
    cert_arn = cfg['ViewerCertificate'].get('ACMCertificateArn')
    certificate = None
    if cert_arn:
        acm = boto3.Session(profile_name=profile, region_name='us-east-1').client('acm')
        cert = acm.describe_certificate(CertificateArn=cert_arn)['Certificate']
        certificate = {
            'arn': cert_arn, 'status': cert.get('Status'),
            'domain': cert.get('DomainName'), 'names': cert.get('SubjectAlternativeNames', []),
            'not_after': cert.get('NotAfter'),
            'validation': [
                {'domain': d.get('DomainName'), 'type': d.get('ValidationMethod'), 'resource_record': d.get('ResourceRecord')}
                for d in cert.get('DomainValidationOptions', [])
            ],
        }
    result = {
        'account_id': account,
        'desired_domain': domain,
        'bucket': {'name': bucket, 'region': bucket_region, 'public_access_block': public_block,
                   'policy': bucket_policy, 'policy_status': s3.get_bucket_policy_status(Bucket=bucket)['PolicyStatus']},
        'cloudfront': {'distribution_id': distribution_id, 'domain': dist['DomainName'],
                       'status': dist['Status'], 'distribution_config': cfg,
                       'origin_access_controls': origin_access_controls},
        'route53': {'hosted_zone': zone, 'records': dns_records},
        'acm': certificate,
    }
    path = ROOT / 'evidence' / 'infrastructure_snapshot.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(json_safe(result), indent=2), encoding='utf-8')
    print('Saved read-only infrastructure snapshot:', path)
    print('REVIEW before committing: snapshot includes AWS account, resource identifiers, and DNS records.')

if __name__ == '__main__':
    main()
