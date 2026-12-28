from fastapi.testclient import TestClient
from app.main import app
import json

c = TestClient(app)

# Test roadbooks list
r = c.get('/roadbooks/')
print(f'Roadbooks list: {r.status_code}')
print(f'  Content-Type: {r.headers.get("content-type")}')
body = r.text
print(f'  Body length: {len(body)}')
# Try to find JSON start
if body.strip().startswith('[') or body.strip().startswith('{'):
    try:
        j = json.loads(body)
        print(f'  Parsed type: {type(j).__name__}')
        if isinstance(j, list):
            print(f'  Number of items: {len(j)}')
            if len(j) > 0:
                first = j[0]
                if isinstance(first, dict):
                    print(f'  First item keys: {list(first.keys())}')
                else:
                    print(f'  First item: {first}')
        else:
            print(f'  Keys: {list(j.keys())}')
    except json.JSONDecodeError as e:
        print(f'  JSON parse error: {e}')
        # Show first 200 chars
        print(f'  First 200 chars: {body[:200]}')

# Test docs exists
r = c.get('/docs')
print(f'Docs: {r.status_code}')
print(f'  Content-Type: {r.headers.get("content-type")}')