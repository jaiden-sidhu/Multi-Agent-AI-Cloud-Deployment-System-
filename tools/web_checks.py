import os
import requests
from .aws_tools import aws_client
from .common import log_event
from .site import PAGES


def http_check(url, follow=False):
    try:
        r = requests.get(url, timeout=15, allow_redirects=follow)
        return {'url': url, 'status': r.status_code,
                'location': r.headers.get('Location'),
                'x_amz_cf_id': r.headers.get('x-amz-cf-id'),
                'x_cache': r.headers.get('x-cache'),
                'final_url': r.url}
    except requests.RequestException as exc:
        return {'url': url, 'error': str(exc)}


def verify_domain(domain):
    domain = domain.strip().lower()
    if not domain or '/' in domain or ':' in domain or ' ' in domain:
        raise ValueError('Provide only a bare hostname (no protocol or path)')
    secure = f'https://{domain}'
    checks = {
        'homepage': http_check(secure + '/', follow=True),
        'http_redirect': http_check(f'http://{domain}/', follow=False),
        'pages': {p: http_check(secure + '/' + p, follow=True) for p in PAGES},
        'missing_page': http_check(secure + '/definitely-missing-412.html', follow=True),
    }
    bucket = os.getenv('S3_BUCKET', '').strip()
    if bucket:
        # Obtain region directly to avoid using a guessed S3 endpoint.
        s3 = aws_client('s3')
        region = s3.get_bucket_location(Bucket=bucket).get('LocationConstraint') or 'us-east-1'
        s3_url = f'https://{bucket}.s3.{region}.amazonaws.com/index.html'
        checks['anonymous_s3'] = http_check(s3_url, follow=False)
    checks['basic_pass'] = (
        checks['homepage'].get('status') == 200 and
        checks['homepage'].get('final_url', '').startswith(secure) and
        checks['http_redirect'].get('status') in (301,302,307,308) and
        checks['http_redirect'].get('location', '').startswith(secure) and
        all(v.get('status') == 200 for v in checks['pages'].values()) and
        checks['missing_page'].get('status') == 404 and
        (not bucket or checks['anonymous_s3'].get('status') in (403,404))
    )
    log_event('verification', 'tool:verify_domain', checks)
    return checks
