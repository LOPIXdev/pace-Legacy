import re

text = '- **Transkript & Not Durumu Page ID:** 88949209072549419a5805829d5e82b7'
pattern = r"-\s*\**([a-zA-Z0-9_ öçşığüÖÇŞİĞÜ.&()-]+)\**\s*:\s*([a-zA-Z0-9\-]{32,36})"

for match in re.finditer(pattern, text):
    alias = match.group(1).strip().lower()
    page_id = match.group(2).strip()
    print("Alias:", alias)
    print("ID:", page_id)

