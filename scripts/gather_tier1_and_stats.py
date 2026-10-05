#!/usr/bin/env python3
import json
import time
import traceback
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

BASE = 'http://localhost:5000'

import requests

out = {'timestamp': time.time(), 'tier1': None, 'metrics': None, 'llm_status': None, 'models_status': None, 'packages': {}}

# Tier1 POST
try:
    payload = {'message': 'What is 2+2?'}
    r = requests.post(BASE + '/api/chat', json=payload, timeout=60)
    out['tier1'] = {'status_code': r.status_code, 'body': r.json()}
except Exception as e:
    out['tier1'] = {'error': str(e), 'trace': traceback.format_exc()}

# Metrics
try:
    r = requests.get(BASE + '/api/metrics', timeout=10)
    out['metrics'] = r.json()
except Exception as e:
    out['metrics'] = {'error': str(e)}

# LLM status
try:
    r = requests.get(BASE + '/api/llm-status', timeout=10)
    out['llm_status'] = r.json()
except Exception as e:
    out['llm_status'] = {'error': str(e)}

# Models status
try:
    r = requests.get(BASE + '/api/models/status', timeout=10)
    out['models_status'] = r.json()
except Exception as e:
    out['models_status'] = {'error': str(e)}

# Key package versions
pkgs = [
    ('python', None),
    ('psutil', 'psutil'),
    ('torch', 'torch'),
    ('transformers', 'transformers'),
    ('sentence-transformers', 'sentence_transformers'),
    ('faiss', 'faiss'),
    ('requests', 'requests'),
]
for label, mod in pkgs:
    if mod is None:
        import sys
        out['packages']['python'] = {'version': sys.version}
        continue
    try:
        m = __import__(mod)
        ver = getattr(m, '__version__', None)
        out['packages'][label] = {'imported': True, 'version': ver}
    except Exception as e:
        out['packages'][label] = {'imported': False, 'error': str(e)}

print(json.dumps(out, indent=2))
