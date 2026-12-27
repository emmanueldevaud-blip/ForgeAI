#!/usr/bin/env python3
with open('D:/ForgeAI/app/schemas/sport.py', 'r') as f:
    lines = f.readlines()

# Define the new class to insert
new_class = 'class PublicationPreviewRequest(BaseModel):\n    publication_id: int\n    format: str = Field("feed", pattern="^(feed|story|reel)$")\n\n'

# Insert at line 373 (0-indexed: 372)
insert_at = 372
new_lines = lines[:insert_at] + [new_class] + lines[insert_at:]

with open('D:/ForgeAI/app/schemas/sport.py', 'w') as f:
    f.writelines(new_lines)
print('Inserted PublicationPreviewRequest')