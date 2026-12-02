import argparse
import json
import os
from agents import (
    requirements_agent,
    developer_agent,
    deployment_agent,
    verification_agent,
    pipeline_agent,
    testing_agent,
    diagnosis_agent,
    recovery_agent,
)
from tools.common import log_event, save_result

REQUEST = """
Update the What We Do section of the website to include a new service called "AI Integration", which can help businesses integrate AI solutions into their existing workflows.
"""

def show(label, result):
    print('\n==== ' + label + ' ====')
    print(json.dumps(result, indent=2, default=str))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--mode',
        choices=['local', 'inspect', 'deploy', 'verify', 'repair',
                 'pipeline', 'publish', 'diagnose', 'rollback'],
        default='local',
    )
    parser.add_argument('--commit-message')
    parser.add_argument('--git-remote', default=os.getenv('GIT_REMOTE', 'origin2'))
    parser.add_argument(
        '--git-branch', default=os.getenv('GIT_BRANCH', 'website-changes')
    )
    args = parser.parse_args()
    if args.mode == 'repair':
        show('Approved CloudFront repair', deployment_agent.repair_default_root())
        return
    if args.mode == 'verify':
        show('Verification agent', verification_agent.run())
        return
    if args.mode == 'pipeline':
        pipeline = pipeline_agent.run()
        testing = testing_agent.run()
        recovery = recovery_agent.run()
        report = {
            'status': (
                'passed'
                if pipeline['status'] == 'passed' and testing['status'] == 'passed'
                else 'failed'
            ),
            'agents': {
                'pipeline': pipeline,
                'testing': testing,
                'recovery': recovery,
            },
        }
        save_result('pipeline.json', report)
        log_event('orchestrator', 'pipeline_run', report)
        show('Pipeline Engineering agent', pipeline)
        show('Automated Testing agent', testing)
        show('Recovery Coordination agent', recovery)
        print('\nPipeline evidence saved to outputs/pipeline.json')
        return
    if args.mode == 'publish':
        if not args.commit_message:
            parser.error('--commit-message is required with --mode publish')
        result = pipeline_agent.publish(
            args.commit_message,
            remote=args.git_remote,
            branch=args.git_branch,
        )
        show('Pipeline Engineering publish workflow', result)
        if result['status'] != 'pushed':
            raise SystemExit(1)
        print('GitHub push completed; the configured CodePipeline should start automatically.')
        return
    if args.mode == 'diagnose':
        path = 'outputs/verification.json'
        if not __import__('os').path.isfile(path):
            raise RuntimeError('Run verification first; outputs/verification.json is missing.')
        with open(path, encoding='utf-8') as evidence_file:
            evidence = json.load(evidence_file)
        failures = []
        if evidence.get('status') != 'passed':
            failures.append(evidence.get('llm_analysis', {}).get('diagnosis', 'Verification failed'))
        show('Failure Diagnosis agent', diagnosis_agent.run({
            'failures': failures,
            'stage': 'production verification',
            'evidence': evidence,
        }))
        return
    if args.mode == 'rollback':
        show('Recovery Coordination agent', recovery_agent.run())
        print('Run scripts/rollback.py only after reviewing and approving the bounded rollback.')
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
