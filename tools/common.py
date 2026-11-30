import json
import os
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
ROOT = Path(__file__).resolve().parents[1]

def log_event(agent, action, details):
    path = ROOT / 'logs' / 'events.jsonl'
    entry = {'time': datetime.now(timezone.utc).isoformat(),
             'agent': agent, 'action': action, 'details': details}
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(entry, default=str) + '\n')


def save_result(filename, data):
    path = ROOT / 'outputs' / filename
    path.write_text(json.dumps(data, indent=2, default=str), encoding='utf-8')
    return str(path)


def ask_llm(agent, system, payload, required):
    model = os.getenv('OPENAI_MODEL')
    if not model:
        raise RuntimeError('Set OPENAI_MODEL in .env first')
    if not os.getenv('OPENAI_API_KEY'):
        raise RuntimeError('Set OPENAI_API_KEY in .env first')
    from openai import OpenAI

    messages = [
        {'role': 'system', 'content': system + '\nReturn only one JSON object.'},
        {'role': 'user', 'content': json.dumps(payload, default=str)}
    ]
    for attempt in range(2):
        response = OpenAI().chat.completions.create(
            model=model, messages=messages,
            response_format={'type': 'json_object'})
        try:
            result = json.loads(response.choices[0].message.content)
            if not isinstance(result, dict) or any(k not in result for k in required):
                raise ValueError('Missing required JSON keys')
            log_event(agent, 'llm_decision', result)
            return result
        except (ValueError, TypeError) as exc:
            log_event(agent, 'invalid_llm_output', {'attempt': attempt + 1, 'error': str(exc)})
    raise RuntimeError(f'{agent}: invalid LLM response after two attempts')


def approve(message):
    answer = input(f'\n{message}\nType YES to approve: ').strip()
    approved = answer == 'YES'
    log_event('orchestrator', 'human_approval', {'operation': message, 'approved': approved})
    return approved
