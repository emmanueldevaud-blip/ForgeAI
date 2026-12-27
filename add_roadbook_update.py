#!/usr/bin/env python3
with open('D:/ForgeAI/app/schemas/sport.py', 'r') as f:
    content = f.read()

# Add RoadbookUpdate after RoadbookCreate
new_class = '''

class RoadbookUpdate(BaseModel):
    nom_course: Optional[str] = Field(None, max_length=200)
    distance_totale_km: Optional[float] = Field(None, ge=0)
    dplus_totaux_m: Optional[float] = Field(None, ge=0)
    dminus_totaux_m: Optional[float] = Field(None, ge=0)
    date_heure_depart: Optional[datetime] = None
    objectif_chrono: Optional[str] = Field(None, max_length=100)
    strategie_principale: Optional[str] = Field(None, max_length=50)
    strategie_secondaire: Optional[str] = Field(None, max_length=50)


'''

# Insert after RoadbookCreate
# Find "class RoadbookCreate" and insert after it
idx = content.find('class RoadbookCreate')
if idx >= 0:
    # Find the end of RoadbookCreate class
    idx_end = content.find('\\n\\nclass ', idx)
    if idx_end >= 0:
        new_content = content[:idx_end] + new_class + content[idx_end:]
        with open('D:/ForgeAI/app/schemas/sport.py', 'w') as f:
            f.write(new_content)
        print('Added RoadbookUpdate')
    else:
        # Append at the end after RoadbookCreate
        new_content = content + new_class
        with open('D:/ForgeAI/app/schemas/sport.py', 'w') as f:
            f.write(new_content)
        print('Appended RoadbookUpdate at end')
else:
    print('RoadbookCreate not found')