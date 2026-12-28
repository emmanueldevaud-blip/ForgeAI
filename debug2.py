#!/usr/bin/env python3
with open('D:/ForgeAI/app/schemas/sport.py', 'rb') as f:
    content = f.read()

idx = content.find(b'RoadbookDetailResponse')
chunk = content[idx:idx+150]
print("Raw bytes view:")
for i, b in enumerate(chunk[:80]):
    print(f"  [{i:3d}] 0x{b:02x} {chr(b) if 32 <= b < 127 else repr(chr(b))}")

print()
# Find newlines
for i, b in enumerate(chunk):
    if b == 10:  # \n
        print(f"LF at position {i}")
    elif b == 13:  # \r
        print(f"CR at position {i}")