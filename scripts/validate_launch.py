#!/usr/bin/env python3
import json
import time
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

BASE = 'http://localhost:5000'

def post_chat(msg):
    req = Request(BASE + '/api/chat', data=json.dumps({'message': msg}).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
    with urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))

def get_status(task_id):
    with urlopen(BASE + f'/api/chat/status/{task_id}', timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))

if __name__ == '__main__':
    out = {'smoke': []}
    cases = [
        ('tier0', 'hi'),
        ('tier1', 'what is 2+2'),
        ('tier2', 'can you summarize what we just discussed in short?'),
        ('tier3', 'analyze architecture and provide step-by-step risks and mitigations'),
    ]
    for name, msg in cases:
        try:
            r = post_chat(msg)
        except Exception as e:
            out['smoke'].append({'case': name, 'error': str(e)})
            continue
        entry = {'case': name, 'response': r}
        # If staged, poll until completion or timeout (120s)
        if r.get('status') == 'accepted' and r.get('task_id'):
            tid = r['task_id']
            start = time.time()
            final = None
            for _ in range(0, 240):
                try:
                    poll = get_status(tid)
                except Exception as e:
                    poll = {'error': str(e)}
                if poll.get('status') in ('completed', 'failed'):
                    final = poll
                    break
                time.sleep(1)
            entry['staged_poll'] = final or {'status': 'timeout'}
            entry['staged_elapsed_s'] = time.time() - start
        out['smoke'].append(entry)

    print(json.dumps(out, indent=2))
