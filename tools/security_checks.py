"""Read-only security checks for the configured website infrastructure."""
import json
import os
import socket
import ssl
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError
from .aws_tools import aws_client
from .common import log_event


def check_live_tls(domain):
    """Python's default SSL context verifies CA trust and hostname."""
    try:
        context = ssl.create_default_context()
        with socket.create_connection((domain, 443), timeout=15) as raw:
            with context.wrap_socket(raw, server_hostname=domain) as conn:
                cert = conn.getpeercert()
                names = [value for typ, value in cert.get('subjectAltName', []) if typ == 'DNS']
                result = {
                    'passed': True,
                    'hostname_verified': True,
                    'trusted_chain': True,
                    'subject_alt_names': names,
                    'not_before': cert.get('notBefore'),
                    'not_after': cert.get('notAfter'),
                    'tls_version': conn.version(),
                }
    except (OSError, ssl.SSLError) as exc:
        result = {'passed': False, 'error': str(exc)}
    log_event('verification', 'tool:check_live_tls', result)
    return result


def _covers_domain(name, domain):
    if name == domain:
        return True
    if name.startswith('*.'):
        suffix = name[2:]
        return domain.endswith('.' + suffix) and domain.count('.') == suffix.count('.') + 1
    return False


def check_acm_certificate(domain, cert_arn):
    """ACM CloudFront certificates must be from us-east-1."""
    if not cert_arn:
        return {'passed': False, 'error': 'CloudFront has no ACM certificate ARN'}
    try:
        profile = os.getenv('AWS_PROFILE', 'default')
        client = boto3.Session(profile_name=profile, region_name='us-east-1').client('acm')
        cert = client.describe_certificate(CertificateArn=cert_arn)['Certificate']
        names = cert.get('SubjectAlternativeNames', [])
        expiration = cert.get('NotAfter')
        now = datetime.now(timezone.utc)
        passed = (
            cert_arn.split(':')[3] == 'us-east-1'
            and cert.get('Status') == 'ISSUED'
            and any(_covers_domain(name, domain) for name in names)
            and expiration is not None
            and expiration > now
        )
        result = {
            'passed': passed,
            'arn': cert_arn,
            'status': cert.get('Status'),
            'names': names,
            'expires_at': expiration.isoformat() if expiration else None,
        }
    except (ClientError, ValueError, KeyError) as exc:
        result = {'passed': False, 'error': str(exc)}
    log_event('verification', 'tool:check_acm_certificate', result)
    return result


def _action_allows_get(action):
    actions = action if isinstance(action, list) else [action]
    return any(a in ('*', 's3:*', 's3:GetObject') for a in actions)


def _principal_is_service(principal):
    if not isinstance(principal, dict):
        return False
    service = principal.get('Service', [])
    services = service if isinstance(service, list) else [service]
    return 'cloudfront.amazonaws.com' in services


def check_s3_policy(bucket, distribution_id):
    """Verify a scoped CloudFront read grant and bucket public-policy status."""
    s3 = aws_client('s3')
    expected_arn = f'arn:aws:cloudfront::{aws_client("sts").get_caller_identity()["Account"]}:distribution/{distribution_id}'
    try:
        block = s3.get_public_access_block(Bucket=bucket)['PublicAccessBlockConfiguration']
        all_blocked = all(block.get(k) is True for k in (
            'BlockPublicAcls', 'IgnorePublicAcls',
            'BlockPublicPolicy', 'RestrictPublicBuckets'))
        status = s3.get_bucket_policy_status(Bucket=bucket)['PolicyStatus']
        policy = json.loads(s3.get_bucket_policy(Bucket=bucket)['Policy'])
        statements = policy.get('Statement', [])
        if isinstance(statements, dict):
            statements = [statements]
        matching_grant = False
        for statement in statements:
            condition = statement.get('Condition', {})

            source_arn = None

            for operator in ('StringEquals', 'ArnEquals', 'ArnLike'):
                value = condition.get(operator, {}).get('AWS:SourceArn')

                if value == expected_arn:
                    source_arn = value
                    break

            if (statement.get('Effect') == 'Allow'
                and _principal_is_service(statement.get('Principal'))
                and _action_allows_get(statement.get('Action'))
                and source_arn == expected_arn):

                resources = statement.get('Resource', [])

                if isinstance(resources, str):
                    resources = [resources]

                if f'arn:aws:s3:::{bucket}/*' in resources:
                    matching_grant = True
                result = {
                    'passed': all_blocked and status.get('IsPublic') is False and matching_grant,
                    'all_public_access_blocks_enabled': all_blocked,
                    'bucket_policy_public': status.get('IsPublic'),
                    'scoped_cloudfront_read_grant': matching_grant,
                    'expected_source_arn': expected_arn,
                }
    except (ClientError, ValueError, KeyError) as exc:
        result = {'passed': False, 'error': str(exc)}
    log_event('verification', 'tool:check_s3_policy', result)
    return result


def check_oac(bucket, distribution_id):
    """Confirm that the bucket's CloudFront origin uses a signing OAC."""
    try:
        cf = aws_client('cloudfront')
        distribution = cf.get_distribution(Id=distribution_id)['Distribution']
        origins = distribution['DistributionConfig']['Origins']['Items']
        candidates = [o for o in origins if o.get('DomainName', '').startswith(bucket + '.s3.')]
        origin_results = []
        for origin in candidates:
            oac_id = origin.get('OriginAccessControlId')
            if not oac_id:
                continue
            cfg = cf.get_origin_access_control(Id=oac_id)['OriginAccessControl']['OriginAccessControlConfig']
            origin_results.append({
                'origin_domain': origin['DomainName'],
                'oac_id': oac_id,
                'origin_type': cfg.get('OriginAccessControlOriginType'),
                'signing_behavior': cfg.get('SigningBehavior'),
                'signing_protocol': cfg.get('SigningProtocol'),
                'passed': (cfg.get('OriginAccessControlOriginType') == 's3'
                           and cfg.get('SigningBehavior') == 'always'
                           and cfg.get('SigningProtocol') == 'sigv4'),
            })
        result = {'passed': bool(origin_results) and all(o['passed'] for o in origin_results),
                  'origins': origin_results,
                  'distribution_status': distribution['Status']}
    except (ClientError, KeyError) as exc:
        result = {'passed': False, 'error': str(exc)}
    log_event('verification', 'tool:check_oac', result)
    return result


def verify_security(domain, aws):
    if not aws:
        return {'passed': False, 'error': 'AWS inspection evidence is missing'}
    results = {
        'live_tls': check_live_tls(domain),
        'acm_certificate': check_acm_certificate(domain, aws['viewer_certificate'].get('acm_certificate_arn')),
        's3_policy': check_s3_policy(aws['bucket'], aws['distribution_id']),
        'cloudfront_oac': check_oac(aws['bucket'], aws['distribution_id']),
    }
    results['passed'] = all(value.get('passed') is True for value in results.values())
    return results
