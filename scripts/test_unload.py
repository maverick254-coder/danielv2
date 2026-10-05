import requests
import sys

def main():
    url = 'http://localhost:5000/api/system/unload_models'
    try:
        r = requests.post(url, timeout=10)
        print('STATUS', r.status_code)
        print(r.json())
    except Exception as e:
        print('ERROR', e)
        sys.exit(2)

if __name__ == '__main__':
    main()
