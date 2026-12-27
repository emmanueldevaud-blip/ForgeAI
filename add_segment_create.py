#!/usr/bin/env python3
# Add SegmentCreate to schemas/sport.py after CheckpointCreate

with open('D:/ForgeAI/app/schemas/sport.py', 'r') as f:
    lines = f.readlines()

# Find the line with 'ord_idx: int = 0' in CheckpointCreate (around line 571)
for i in range(560, 575):
    if 'ord_idx: int = 0' in lines[i]:
        insert_after = i
        break
else:
    print("Could not find ord_idx line")
    exit(1)

# The new SegmentCreate class
new_class = '''\nclass SegmentCreate(BaseModel):\n    nom: str = Field(..., min_length=1, max_length=200)\n    km_cumule: Optional[float] = None\n    km_depuis_precedent: Optional[float] = Field(None, ge=0)\n    dplus_depuis_precedent: Optional[float] = Field(None, ge=0)\n    dminus_depuis_precedent: Optional[float] = Field(None, ge=0)\n    has_ravitaillement: bool = False\n    assistance_personnelle_autorisee: bool = False\n    recuperer_sac_possible: bool = False\n    temps_arret_prevu_min: Optional[int] = Field(None, ge=0)\n    ord_idx: int = 0\n\n'''

# Insert after the found line
new_lines = lines[:insert_after + 1] + [new_class] + lines[insert_after + 1:]

with open('D:/ForgeAI/app/schemas/sport.py', 'w') as f:
    f.writelines(new_lines)
print(f'SegmentCreate added after line {insert_after + 1} (1-based)')