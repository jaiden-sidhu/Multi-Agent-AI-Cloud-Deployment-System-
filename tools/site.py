from pathlib import Path
from html.parser import HTMLParser
from .common import ROOT, log_event

PAGES = ('index.html', 'about.html', 'services.html', 'projects.html', 'contact.html')

class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            url = dict(attrs).get('href')
            if url: self.links.append(url)


def inspect_website():
    base = ROOT / 'website'
    checks = {}
    for page in PAGES:
        file = base / page
        if not file.is_file():
            checks[page] = {'exists': False, 'all_navigation_links': False}
            continue
        html = file.read_text(encoding='utf-8')
        parser = LinkParser()
        parser.feed(html)
        checks[page] = {'exists': True, 'all_navigation_links':
                        all('/' + p in parser.links for p in PAGES)}
    checks['404.html'] = {'exists': (base / '404.html').exists()}
    checks['script.js'] = {'exists': (base / 'script.js').exists()}
    checks['styles.css'] = {'exists': (base / 'styles.css').exists()}
    log_event('developer', 'tool:inspect_website', checks)
    return checks


def update_homepage_tagline(old, new):
    # This tool is intentionally narrowly scoped, not an arbitrary file writer.
    if not isinstance(old, str) or not isinstance(new, str) or not (1 <= len(new) <= 160):
        raise ValueError('Invalid tagline')
    if '<' in new or '>' in new or '&' in new:
        raise ValueError('Tagline must be plain text')
    file = ROOT / 'website' / 'index.html'
    current = file.read_text(encoding='utf-8')
    if current.count(old) != 1 or not old.startswith('<p>') or not old.endswith('</p>'):
        raise ValueError('Expected exact original <p> element once')
    updated = current.replace(old, '<p>' + new + '</p>', 1)
    file.write_text(updated, encoding='utf-8')
    result = {'file': 'website/index.html', 'before': old, 'after': '<p>' + new + '</p>'}
    log_event('developer', 'tool:update_homepage_tagline', result)
    return result
