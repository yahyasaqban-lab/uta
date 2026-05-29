#!/usr/bin/env python3
"""Extract DeepSeek API key from Hermes config"""
import re
with open('/home/y7/.hermes/config.yaml') as f:
    content = f.read()
# Find deepseek api_key — it's on the next line after 'deepseek:' and 'name: deepseek'
lines = content.split('\n')
in_deepseek = False
for line in lines:
    if 'name: deepseek' in line:
        in_deepseek = True
        continue
    if in_deepseek and 'api_key:' in line:
        key = line.split(':', 1)[1].strip()
        print(key)
        break
