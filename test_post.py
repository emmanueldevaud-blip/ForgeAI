import asyncio
import httpx

async def test():
    async with httpx.AsyncClient() as client:
        # Test create roadbook
        r = await client.post(
            'http://127.0.0.1:8000/sport/roadbooks/',
            json={'nom_course': 'Test Race', 'athlete_id': 1}
        )
        print(f'Create roadbook status: {r.status_code}')
        if r.status_code != 200:
            print(f'Response text: {r.text[:200]}')
        
        # Test with auth header
        r = await client.post(
            'http://127.0.0.1:8000/sport/roadbooks/',
            json={'nom_course': 'Test Race 2', 'athlete_id': 1},
            headers={'Authorization': 'Bearer test'}
        )
        print(f'Create roadbook (with auth) status: {r.status_code}')
        if r.status_code != 200:
            print(f'Response text: {r.text[:200]}')

asyncio.run(test())
