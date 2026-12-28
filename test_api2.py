from fastapi.testclient import TestClient
from app.main import app
import json

c = TestClient(app)

# Test roadbooks list
r = c.get('/roadbooks/')
print(f'Roadbooks list: {r.status_code}')
print(f'  Content-Type: {r.headers.get("content-type")}')
print(f'  Body preview: {r.text[:200]}')

# Test docs exists
r = c.get('/docs')
print(f'Docs: {r.status_code}')
print(f'  Content-Type: {r.headers.get("content-type")}')