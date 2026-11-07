from tools.common import ask_llm, save_result

SYSTEM = """
You are the requirements analyst for CSCE 412 Project 5.
Translate the user's request into an executable, testable plan.
Preserve exact quoted values and acceptance criteria; never replace a requested
brand name with a placeholder or invent a different name.
Separate local content work from AWS deployment work.
Allowed AWS services are only S3, CloudFront, Route 53, and ACM.
Do not claim anything was deployed.

Return one JSON object with:
- summary: string
- tasks: a JSON array of objects. Every object must have string fields
  "agent" and "description".
- requirements: a JSON array of strings containing exact, testable requirements
  including every quoted content value.
- risks: a JSON array of strings.

Example shape:
{"summary":"...","tasks":[{"agent":"Content Manager","description":"..."}],
"requirements":["..."],"risks":["..."]}
"""

def run(request):
    result = ask_llm('requirements', SYSTEM, {'request': request},
                     ['summary', 'tasks', 'requirements', 'risks'])
    errors = []
    if not isinstance(result.get('summary'), str):
        errors.append('summary must be a string')
    if not isinstance(result.get('tasks'), list):
        errors.append('tasks must be a JSON array')
    else:
        for index, task in enumerate(result['tasks']):
            if not isinstance(task, dict):
                errors.append(f'tasks[{index}] must be an object')
            elif not isinstance(task.get('agent'), str) or not isinstance(task.get('description'), str):
                errors.append(f'tasks[{index}] must contain string agent and description')
    if not isinstance(result.get('requirements'), list):
        errors.append('requirements must be a JSON array')
    elif any(not isinstance(item, str) for item in result['requirements']):
        errors.append('requirements must contain only strings')
    if not isinstance(result.get('risks'), list) or any(
        not isinstance(item, str) for item in result.get('risks', [])
    ):
        errors.append('risks must be a JSON array of strings')
    if errors:
        details = {'errors': errors, 'types': {
            key: type(result.get(key)).__name__
            for key in ('summary', 'tasks', 'requirements', 'risks')
        }}
        from tools.common import log_event
        log_event('requirements', 'invalid_schema', details)
        raise ValueError('Invalid requirements schema: ' + '; '.join(errors))
    result['request'] = request
    save_result('requirements.json', result)
    return result
