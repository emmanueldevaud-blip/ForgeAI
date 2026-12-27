cd D:\ForgeAI
python -m pip install alembic --quiet
call alembic upgrade head
docker compose up -d --build