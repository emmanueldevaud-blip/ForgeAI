#!/usr/bin/env python3
# Fix the schemas sport.py file - reorder and fix RoadbookDetailResponse

with open('D:/ForgeAI/app/schemas/sport.py', 'r') as f:
    lines = f.readlines()

# Find RoadbookDetailResponse start
start_idx = None
for i, line in enumerate(lines):
    if 'class RoadbookDetailResponse' in line:
        start_idx = i
        break

# Find the end (blank line before next class)
end_idx = None
if start_idx is not None:
    for i in range(start_idx + 1, len(lines)):
        if lines[i].strip() == '' and i + 1 < len(lines) and 'class ' in lines[i + 1]:
            end_idx = i
            break

print(f'RoadbookDetailResponse: start={start_idx}, end={end_idx}')

if start_idx is not None and end_idx is not None:
    # The new properly formatted class
    new_class = '''class RoadbookDetailResponse(RoadbookResponse):
    checkpoints: list[CheckpointResponse] = []
    segments: list[SegmentResponse] = []
    nutrition_segments: list[NutritionSegmentResponse] = []
    strategies: list[RaceStrategyResponse] = []

'''

    # Replace the section
    new_lines = lines[:start_idx] + [new_class] + lines[end_idx + 1:]

    with open('D:/ForgeAI/app/schemas/sport.py', 'w') as f:
        f.writelines(new_lines)
    print('File fixed successfully')
else:
    print('Could not locate RoadbookDetailResponse section')