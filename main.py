import argparse
import json
from agents import requirements_agent, developer_agent, deployment_agent, verification_agent
from tools.common import log_event

REQUEST = """
Update the existing website content, not just its deployment configuration.

Required content changes:
1. Use the exact company name "SidhuSolutions" everywhere in every HTML page,
   including page titles, headers, footers, and the custom 404 page. Do not use
   placeholders such as "YourCompanyName" or legacy names such as "SimpleTech".
2. Add this organization information to website/index.html:
   - Heading: "About SidhuSolutions"
   - Paragraph: "SidhuSolutions is a technology organization focused on helping
     small businesses build a strong online presence."
   - Paragraph: "Our mission is to make reliable digital tools approachable,
     affordable, and easy to maintain."
3. Preserve the existing navigation, styling, and interactive behavior.

Deployment requirements:
- Upload only after the local content checks pass and the deployment decision
  explicitly allows the upload.
- Invalidate CloudFront after a successful S3 upload so the new HTML is served.
- Do not claim deployment or cache invalidation succeeded unless the AWS call
  actually succeeds.
"""

def show(label, result):
    print('\n==== ' + label + ' ====')
    print(json.dumps(result, indent=2, default=str))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['local','inspect','deploy','verify','repair'], default='local')
    args = parser.parse_args()
    if args.mode == 'repair':
        show('Approved CloudFront repair', deployment_agent.repair_default_root())
        return
    if args.mode == 'verify':
        show('Verification agent', verification_agent.run())
        return
    plan = requirements_agent.run(REQUEST)
    show('Requirements agent', plan)
    site = developer_agent.run(plan)
    show('Developer agent', site)
    if site['status'] != 'passed':
        raise RuntimeError('Local website checks failed; stopped.')
    if args.mode in ('inspect','deploy'):
        deployment = deployment_agent.run(site, upload=(args.mode == 'deploy'))
        show('Deployment agent', deployment)
        if args.mode == 'deploy' and deployment.get('upload'):
            print('Upload done. Wait for CloudFront deployment/cache refresh before verification.')
    print('Outputs saved in outputs/, actions recorded in logs/events.jsonl')

if __name__ == '__main__':
    main()
