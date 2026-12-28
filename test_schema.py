import asyncio
import httpx
import json

async def test():
    async with httpx.AsyncClient() as client:
        # Get OpenAPI schema
        r = await client.get('http://127.0.0.1:8000/openapi.json')
        print(f'OpenAPI status: {r.status_code}')
        if r.status_code == 200:
            schema = r.json()
            # Find roadbook paths
            paths = schema.get('paths', {})
            for path, methods in paths.items():
                if 'roadbook' in path.lower():
                    print(f'Path: {path}')
                    for method, details in methods.items():
                        print(f'  {method.upper()}: {details.get("summary", "N/A")}')

asyncio.run(test())
