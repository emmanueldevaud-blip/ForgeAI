#!/usr/bin/env python3
import sys

with open('D:/ForgeAI/app/schemas/sport.py', 'rb') as f:
    content = f.read()

# Find RoadbookDetailResponse
idx = content.find(b'RoadbookDetailResponse')
if idx >= 0:
    print('Found at index', idx)
    # Print 200 bytes around it
    chunk = content[idx:idx+200]
    print('Chunk:', repr(chunk))
    # Count CRLF and LF
    crlf_count = chunk.count(b'\r\n')
    lf_count = chunk.count(b'\n')
    print(f'CRLF count: {crlf_count}, LF count: {lf_count}')
else:
    print('Not found')