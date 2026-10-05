import requests

def fetch(path, method='GET'):
    url = f'http://127.0.0.1:5000{path}'
    try:
        if method == 'GET':
            r = requests.get(url, timeout=5)
        else:
            r = requests.post(url, timeout=10)
        print(f"{path} -> {r.status_code}")
        text = r.text
        print(text[:2000])
    except Exception as e:
        print(f"{path} -> ERROR: {e}")

if __name__ == '__main__':
    fetch('/api/health')
    fetch('/metrics')
    fetch('/api/system/unload_models', method='POST')
