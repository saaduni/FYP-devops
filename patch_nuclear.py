path = r'c:\Users\saadq\OneDrive\Documents\code\AI\devops-ai-agent\backend\nuclear_cleanup.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

old = '''    regions = args.regions or list_regions(session)
    if not regions:
        regions = ["us-east-1"]'''

new = '''    regions = args.regions or ["us-east-1"]'''

count = text.count(old)
print(f'Found {count} occurrences')

text = text.replace(old, new)

with open(path, 'w', encoding='utf-8') as f:
    f.write(text)

print('Patched nuclear_cleanup.py')
