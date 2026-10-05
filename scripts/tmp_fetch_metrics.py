import requests
try:
    r = requests.get('http://localhost:5000/metrics', timeout=5)
    print('STATUS', r.status_code)
    print(r.text[:2000])
except Exception as e:
    print('ERROR', e)
