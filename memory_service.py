import os
import re
import logging

logger = logging.getLogger(__name__)

MEMORY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory")
COURSES_DIR = os.path.join(MEMORY_DIR, "courses")

os.makedirs(COURSES_DIR, exist_ok=True)

def sanitize_filename(name: str) -> str:
    name = name.lower()
    name = re.sub(r'[^a-z0-9ğüşıöç_]', '_', name)
    name = re.sub(r'_+', '_', name).strip('_')
    return f"{name}.md"

def clean_garbage_text(content: str) -> str:
    # Remove "about:blank"
    content = re.sub(r'about:blank', '', content)
    # Remove timestamps like "9/13/26, 8:24 PM"
    content = re.sub(r'\d{1,2}/\d{1,2}/\d{2,4},\s*\d{1,2}:\d{2}\s*(?:AM|PM)', '', content)
    # Remove page numbers like "1/3", "2/3"
    content = re.sub(r'^\s*\d+/\d+\s*$', '', content, flags=re.MULTILINE)
    # Remove multiple empty lines
    content = re.sub(r'\n{3,}', '\n\n', content)
    return content.strip()

def get_course_memory(alias: str) -> str:
    filename = sanitize_filename(alias)
    filepath = os.path.join(COURSES_DIR, filename)
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    return None

def save_course_memory(alias: str, content: str) -> str:
    filename = sanitize_filename(alias)
    filepath = os.path.join(COURSES_DIR, filename)
    clean_content = clean_garbage_text(content)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(clean_content)
    logger.info(f"[MEMORY SAKLANDI] {filename} yerel belleğe yazıldı.")
    return clean_content

def get_user_memory() -> str:
    filepath = os.path.join(MEMORY_DIR, "user_memory.md")
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    
    # Fallback to older identity.md and memory.md if user_memory.md doesn't exist
    base_dir = os.path.dirname(os.path.abspath(__file__))
    identity_path = os.path.join(base_dir, "identity.md")
    memory_path = os.path.join(base_dir, "memory.md")
    content = ""
    if os.path.exists(identity_path):
        with open(identity_path, 'r', encoding='utf-8') as f:
            content += f.read() + "\n\n"
    if os.path.exists(memory_path):
        with open(memory_path, 'r', encoding='utf-8') as f:
            content += f.read()
    
    # Save it to new location
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
        
    return content


