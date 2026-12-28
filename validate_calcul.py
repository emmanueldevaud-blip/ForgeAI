#!/usr/bin/env python3
import re

with open('D:/ForgeAI/app/schemas/sport.py', 'r') as f:
    content = f.read()

# SlopeCategory
mc = re.search(r'class SlopeCategory.*?(?=class |\Z)', content, re.DOTALL)
if mc:
    print('SlopeCategory found')
    # Extraire les valeurs de la classe
    values = re.findall(r'([A-Z][A-Za-z0-9_]+)\s*=\s*\"', mc.group())
    print(f'  Valeurs ({len(values)}):')
    for v in values:
        print(f'    - {v}')

print()

# ParametresCourse - find all field names with allure
pc = re.search(r'class ParametresCourse.*?(?=class |\Z)', content, re.DOTALL)
if pc:
    print('ParametresCourse found')
    # Chercher les champs allure avec _min_per_km suffix
    pattern = r'(\w+)_allure_min_min_per_km'
    matches = re.findall(pattern, content)
    print(f'  allure_min_min_per_km champs ({len(matches)}):')
    for m in sorted(set(matches)):
        print(f'    - {m}')

    pattern2 = r'(\w+)_allure_max_min_per_km'
    matches2 = re.findall(pattern2, content)
    print(f'  allure_max_min_per_km champs ({len(matches2)}):')
    for m in sorted(set(matches2)):
        print(f'    - {m}')

print()
# Count total allure fields
allure_fields = re.findall(r'(\w+)_allure_\w+_min_per_km', content)
print(f'Total allure champs found: {len(set(allure_fields))}')

# Vérifier les 8 catégories de pente
slope_cat = re.findall(r'(\w+)\s*=\s*\"', mc.group())
print(f'SlopeCategory entries: {len(slope_cat)}')
for entry in slope_cat:
    print(f'  - {entry}')