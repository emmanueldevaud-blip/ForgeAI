import asyncio
import httpx

async def test():
    async with httpx.AsyncClient() as client:
        # Test create roadbook
        r = await client.post(
            'http://127.0.0.1:8000/sport/roadbooks/',
            json={'nom_course': 'Test Race', 'athlete_id': 1},
            headers={'Authorization': 'Bearer test'}
        )
        print(f'Create roadbook: {r.status_code}')
        if r.status_code == 200:
            data = r.json()
            print(f'  Created ID: {data.get("id")}')
            roadbook_id = data.get('id')
            
            # Test get roadbook
            r = await client.get(
                f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}',
                headers={'Authorization': 'Bearer test'}
            )
            print(f'Get roadbook: {r.status_code}')
            
            # Test update roadbook
            r = await client.patch(
                f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}',
                json={'objectif_chrono': '3h45'},
                headers={'Authorization': 'Bearer test'}
            )
            print(f'Update roadbook: {r.status_code}')
            
            # Test delete roadbook
            r = await client.delete(
                f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}',
                headers={'Authorization': 'Bearer test'}
            )
            print(f'Delete roadbook: {r.status_code}')
        
        # Test checkpoints (re-create roadbook)
        r = await client.post(
            'http://127.0.0.1:8000/sport/roadbooks/',
            json={'nom_course': 'Test Checkpoints', 'athlete_id': 1},
            headers={'Authorization': 'Bearer test'}
        )
        if r.status_code == 200:
            roadbook_id = r.json().get('id')
            r = await client.post(
                f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}/checkpoints',
                json={'nom': 'Ravitaillement 1', 'km': 5.0},
                headers={'Authorization': 'Bearer test'}
            )
            print(f'Create checkpoint: {r.status_code}')
            if r.status_code == 200:
                cp_id = r.json().get('id')
                r = await client.get(
                    f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}/checkpoints',
                    headers={'Authorization': 'Bearer test'}
                )
                print(f'List checkpoints: {r.status_code}')
                if r.status_code == 200:
                    print(f'  Checkpoints count: {len(r.json())}')
        
        # Test segments
        r = await client.post(
            'http://127.0.0.1:8000/sport/roadbooks/',
            json={'nom_course': 'Test Segments', 'athlete_id': 1},
            headers={'Authorization': 'Bearer test'}
        )
        if r.status_code == 200:
            roadbook_id = r.json().get('id')
            r = await client.post(
                f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}/segments',
                json={'checkpoint_amont_id': 1, 'checkpoint_aval_id': 2},
                headers={'Authorization': 'Bearer test'}
            )
            print(f'Create segment: {r.status_code}')
            if r.status_code == 200:
                segment_id = r.json().get('id')
                r = await client.get(
                    f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}/segments',
                    headers={'Authorization': 'Bearer test'}
                )
                print(f'List segments: {r.status_code}')
                if r.status_code == 200:
                    print(f'  Segments count: {len(r.json())}')
        
        # Test nutrition products
        r = await client.post(
            'http://127.0.0.1:8000/sport/roadbooks/',
            json={'nom_course': 'Test Nutrition', 'athlete_id': 1},
            headers={'Authorization': 'Bearer test'}
        )
        if r.status_code == 200:
            roadbook_id = r.json().get('id')
            r = await client.post(
                f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}/nutrition-products',
                json={'nom': 'Boisson Isotonique', 'athlete_id': 1, 'glucides_g': 30.0},
                headers={'Authorization': 'Bearer test'}
            )
            print(f'Create nutrition product: {r.status_code}')
        
        # Test race strategies
        r = await client.post(
            'http://127.0.0.1:8000/sport/roadbooks/',
            json={'nom_course': 'Test Strategies', 'athlete_id': 1},
            headers={'Authorization': 'Bearer test'}
        )
        if r.status_code == 200:
            roadbook_id = r.json().get('id')
            r = await client.post(
                f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}/strategies',
                json={'nom': 'Prudente', 'allure_cible_min_per_km': 5.0},
                headers={'Authorization': 'Bearer test'}
            )
            print(f'Create strategy: {r.status_code}')
        
        # Test goals
        r = await client.post(
            'http://127.0.0.1:8000/sport/roadbooks/',
            json={'nom_course': 'Test Goals', 'athlete_id': 1},
            headers={'Authorization': 'Bearer test'}
        )
        if r.status_code == 200:
            roadbook_id = r.json().get('id')
            r = await client.post(
                f'http://127.0.0.1:8000/sport/roadbooks/{roadbook_id}/goals',
                json={'nom': 'Finish under 4h'},
                headers={'Authorization': 'Bearer test'}
            )
            print(f'Create goal: {r.status_code}')

asyncio.run(test())
