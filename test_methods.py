import asyncio
import httpx

async def test():
    async with httpx.AsyncClient() as client:
        # Test list roadbooks
        r = await client.get('http://127.0.0.1:8000/sport/roadbooks/')
        print(f'List roadbooks status: {r.status_code}')
        
        # Test OPTIONS to see allowed methods
        r = await client.options('http://127.0.0.1:8000/sport/roadbooks/')
        print(f'OPTIONS status: {r.status_code}')
        allow = r.headers.get('allow', 'N/A')
        print(f'OPTIONS allow: {allow}')

asyncio.run(test())
