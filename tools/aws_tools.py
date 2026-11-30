import os
import uuid
from pathlib import Path
import boto3
from botocore.exceptions import ClientError
from .common import ROOT, log_event
from .content_types import content_type_for


def aws_client(service):
    profile = os.getenv('AWS_PROFILE', 'default')
    region = os.getenv('AWS_REGION', 'us-east-1')
    return boto3.Session(profile_name=profile, region_name=region).client(service)


def inspect_aws():
    bucket = os.getenv('S3_BUCKET', '').strip()
    distribution = os.getenv('CLOUDFRONT_DISTRIBUTION_ID', '').strip()
    if not bucket or not distribution:
        raise ValueError('Set S3_BUCKET and CLOUDFRONT_DISTRIBUTION_ID in .env')
    s3 = aws_client('s3')
    cf = aws_client('cloudfront')
    public_access = s3.get_public_access_block(Bucket=bucket)['PublicAccessBlockConfiguration']
    details = cf.get_distribution(Id=distribution)['Distribution']
    cfg = details['DistributionConfig']
    result = {
        'bucket': bucket,
        'public_access_block': public_access,
        'distribution_id': distribution,
        'distribution_status': details['Status'],
        'cloudfront_domain': details['DomainName'],
        'default_root_object': cfg.get('DefaultRootObject', ''),
        'custom_error_responses': [
            {
                'error_code': item['ErrorCode'],
                'response_page_path': item.get('ResponsePagePath', ''),
                'response_code': item.get('ResponseCode', ''),
            }
            for item in cfg.get('CustomErrorResponses', {}).get('Items', [])
        ],
        'aliases': cfg.get('Aliases', {}).get('Items', []),
        'origins': [
            {'id': o['Id'], 'domain': o['DomainName'],
             'origin_access_control_id': o.get('OriginAccessControlId', '')}
            for o in cfg['Origins']['Items']
        ],
        'viewer_certificate': {
            'acm_certificate_arn': cfg['ViewerCertificate'].get('ACMCertificateArn'),
            'cloudfront_default': cfg['ViewerCertificate'].get('CloudFrontDefaultCertificate', False)
        },
        'viewer_protocol_policies': [b['ViewerProtocolPolicy'] for b in [
            cfg['DefaultCacheBehavior'],
            *cfg.get('CacheBehaviors', {}).get('Items', [])]],
    }
    log_event('deployment', 'tool:inspect_aws', result)
    return result


def upload_website():
    bucket = os.getenv('S3_BUCKET', '').strip()
    if not bucket:
        raise ValueError('Set S3_BUCKET in .env')
    s3 = aws_client('s3')
    uploaded = []
    for file in sorted((ROOT / 'website').rglob('*')):
        if not file.is_file(): continue
        key = file.relative_to(ROOT / 'website').as_posix()
        s3.upload_file(
            str(file),
            bucket,
            key,
            ExtraArgs={'ContentType': content_type_for(key)},
        )
        uploaded.append(key)
    result = {'bucket': bucket, 'objects': uploaded, 'count': len(uploaded)}
    log_event('deployment', 'tool:upload_website', result)
    return result


def invalidate_cloudfront():
    """Invalidate all cached objects after a successful content upload."""
    distribution = os.getenv('CLOUDFRONT_DISTRIBUTION_ID', '').strip()
    if not distribution:
        raise ValueError('Set CLOUDFRONT_DISTRIBUTION_ID in .env')
    cf = aws_client('cloudfront')
    response = cf.create_invalidation(
        DistributionId=distribution,
        InvalidationBatch={
            'Paths': {'Quantity': 1, 'Items': ['/*']},
            'CallerReference': f'website-{uuid.uuid4().hex}',
        },
    )
    result = {
        'distribution_id': distribution,
        'invalidation_id': response['Invalidation']['Id'],
        'status': response['Invalidation']['Status'],
        'paths': ['/*'],
    }
    log_event('deployment', 'tool:invalidate_cloudfront', result)
    return result


def configure_cloudfront_error_page():
    """Route missing resources to the site's custom 404 page."""
    distribution = os.getenv('CLOUDFRONT_DISTRIBUTION_ID', '').strip()
    if not distribution:
        raise ValueError('Set CLOUDFRONT_DISTRIBUTION_ID in .env')

    cf = aws_client('cloudfront')
    current = cf.get_distribution_config(Id=distribution)
    cfg = current['DistributionConfig']
    existing = {
        item['ErrorCode']: item
        for item in cfg.get('CustomErrorResponses', {}).get('Items', [])
    }

    for error_code in (403, 404):
        existing[error_code] = {
            'ErrorCode': error_code,
            'ResponsePagePath': '/404.html',
            'ResponseCode': '404',
            'ErrorCachingMinTTL': 0,
        }

    items = list(existing.values())
    cfg['CustomErrorResponses'] = {
        'Quantity': len(items),
        'Items': items,
    }
    cf.update_distribution(
        Id=distribution,
        IfMatch=current['ETag'],
        DistributionConfig=cfg,
    )
    result = {
        'distribution_id': distribution,
        'response_page_path': '/404.html',
        'error_codes': [403, 404],
        'status': 'update_submitted_wait_for_deployment',
    }
    log_event('deployment', 'tool:configure_cloudfront_error_page', result)
    return result


def restore_default_root_object():
    # Only changes the default root object. Must be called after human approval.
    dist = os.getenv('CLOUDFRONT_DISTRIBUTION_ID', '').strip()
    if not dist:
        raise ValueError('Set CLOUDFRONT_DISTRIBUTION_ID')
    cf = aws_client('cloudfront')
    current = cf.get_distribution_config(Id=dist)
    cfg = current['DistributionConfig']
    previous = cfg.get('DefaultRootObject', '')
    cfg['DefaultRootObject'] = 'index.html'
    cf.update_distribution(Id=dist, IfMatch=current['ETag'], DistributionConfig=cfg)
    result = {'distribution_id': dist, 'previous': previous,
              'new': 'index.html', 'status': 'update_submitted_wait_for_deployment'}
    log_event('deployment', 'tool:restore_default_root_object', result)
    return result
