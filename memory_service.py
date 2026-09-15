import os
import re
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

MEMORY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory")
COURSES_DIR = os.path.join(MEMORY_DIR, "courses")

os.makedirs(COURSES_DIR, exist_ok=True)

def clear_local_caches():
    count = 0
    if os.path.exists(COURSES_DIR):
        for filename in os.listdir(COURSES_DIR):
            if filename.endswith(".md"):
                filepath = os.path.join(COURSES_DIR, filename)
                try:
                    os.remove(filepath)
                    count += 1
                except Exception as e:
                    logger.error(f"Yerel önbellek silinemedi ({filename}): {e}")
    logger.info(f"{count} adet yerel önbellek dosyası temizlendi.")
    return count

def clear_all_caches():
    import notion_service
    notion_service.clear_cache()
    clear_local_caches()
    
def sanitize_filename(name: str) -> str:
    name = name.lower()
    name = re.sub(r'[^a-z0-9ğüşıöç_]', '_', name)
    name = re.sub(r'_+', '_', name).strip('_')
    return f"{name}.md"

def clean_garbage_text(content: str) -> str:
    content = re.sub(r'about:blank', '', content)
    content = re.sub(r'\d{1,2}/\d{1,2}/\d{2,4},\s*\d{1,2}:\d{2}\s*(?:AM|PM)', '', content)
    content = re.sub(r'^\s*\d+/\d+\s*$', '', content, flags=re.MULTILINE)
    content = re.sub(r'\n{3,}', '\n\n', content)
    return content.strip()

def get_course_memory(alias: str) -> str:
    filename = sanitize_filename(alias)
    filepath = os.path.join(COURSES_DIR, filename)
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    return None

def create_skeleton_cache(alias: str, page_id: str, outline_map: dict = None) -> str:
    """Belirli bir ders için skeleton dosyasını oluşturur."""
    filename = sanitize_filename(alias)
    filepath = os.path.join(COURSES_DIR, filename)
    
    outline_md = "## Topic Outline\n"
    if outline_map:
        for topic, b_id in outline_map.items():
            outline_md += f"- {topic} (Block ID: {b_id})\n"
    else:
        outline_md += "- [Outline tespit edilemedi, tam sayfa senkronize edilecek]\n"
        
    skeleton_content = f"""# {alias.upper()}

| Ders Kodu | Akademisyen | AKTS | Vize/Final % | Notion Page ID |
| --- | --- | --- | --- | --- |
| {alias} | - | - | - | {page_id} |

{outline_md}

## Synced Cache
<!-- Notion'dan çekilen dinamik notlar buraya delta olarak eklenecek -->
"""
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(skeleton_content)
    logger.info(f"[SKELETON CREATED] {filename}")
    return skeleton_content

def delta_append_cache(alias: str, content: str) -> str:
    """Synced Cache bölümünün altına delta (eklenti) yapar."""
    filename = sanitize_filename(alias)
    filepath = os.path.join(COURSES_DIR, filename)
    
    clean_content = clean_garbage_text(content)
    today = datetime.now().strftime('%Y-%m-%d')
    append_block = f"\n\n### [Auto-Synced: {today}]\n{clean_content}\n"
    
    if not os.path.exists(filepath):
        # Eğer skeleton bile yoksa doğrudan kaydet
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(f"# {alias.upper()}\n## Synced Cache\n{append_block}")
        return append_block
        
    with open(filepath, 'a', encoding='utf-8') as f:
        f.write(append_block)
        
    logger.info(f"[DELTA APPEND] {filename} dosyasına eklendi.")
    
    # Yeni dosya halini döndür
    with open(filepath, 'r', encoding='utf-8') as f:
        return f.read()

def save_course_memory(alias: str, content: str) -> str:
    # Geriye dönük uyumluluk için (tamamen üzerine yazan fonksiyon)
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
            
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    return content
