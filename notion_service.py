from notion_client import Client
from config import NOTION_API_KEY
import logging
import re

logger = logging.getLogger(__name__)

# Initialize Notion Client if the API key is present
notion = Client(auth=NOTION_API_KEY) if NOTION_API_KEY else None

def extract_page_mappings(identity_text: str) -> dict:
    """
    identity.md içindeki sayfa ID eşleştirmelerini dinamik olarak çıkarır.
    Beklenen format: '- Takma Ad: <32_karakterli_notion_id>'
    """
    mappings = {}
    pattern = r"-\s*\**([a-zA-Z0-9_ öçşığüÖÇŞİĞÜ.]+)\**\s*:\s*([a-zA-Z0-9\-]{32,36})"
    for match in re.finditer(pattern, identity_text):
        alias = match.group(1).strip().lower()
        page_id = match.group(2).strip()
        mappings[alias] = page_id
    return mappings

def get_page_content(block_id: str, depth: int = 0, max_depth: int = 4) -> str:
    """
    Notion sayfasını veya bloğunu (children bloklarıyla birlikte) özyinelemeli (recursive) 
    olarak çeker ve temiz bir Markdown metnine çevirir. Tipi ne olursa olsun has_children=True 
    olan tüm blokların alt elemanlarını gezer (Universal recursive).
    """
    if not notion:
        return "[Uyarı: Notion API anahtarı yapılandırılmamış.]"
    
    if depth > max_depth:
        return ""
        
    try:
        blocks = notion.blocks.children.list(block_id=block_id)
        content = []
        indent = "  " * depth
        
        for block in blocks.get("results", []):
            block_type = block.get("type")
            if not block_type:
                continue
                
            block_data = block.get(block_type, {})
            
            # Rich text çıkarma
            rich_text = block_data.get("rich_text", []) if isinstance(block_data, dict) else []
            text = "".join([rt.get("plain_text", "") for rt in rich_text])
            
            md_line = ""
            if block_type == "paragraph":
                md_line = f"{indent}{text}"
            elif block_type.startswith("heading_"):
                level = int(block_type.split("_")[1])
                is_toggleable = block_data.get("is_toggleable", False)
                prefix = "> " if is_toggleable else ""
                md_line = f"\n{indent}{'#' * level} {prefix}{text}"
            elif block_type == "bulleted_list_item":
                md_line = f"{indent}* {text}"
            elif block_type == "numbered_list_item":
                md_line = f"{indent}1. {text}"
            elif block_type == "to_do":
                checked = block_data.get("checked", False)
                md_line = f"{indent}- [{'x' if checked else ' '}] {text}"
            elif block_type == "toggle":
                md_line = f"{indent}> {text}"
            elif block_type == "code":
                language = block_data.get("language", "")
                md_line = f"\n{indent}```{language}\n{text}\n{indent}```\n"
            elif block_type == "quote":
                md_line = f"{indent}> {text}"
            elif block_type == "callout":
                icon = block_data.get("icon", {}).get("emoji", "")
                if not isinstance(icon, str): icon = "" # Notion API'de emoji doğrudan string olarak döner ama bazen dict olabilir
                md_line = f"{indent}> {icon} {text}"
            else:
                if text:
                    md_line = f"{indent}{text}"
            
            if md_line.strip():
                content.append(md_line)
                
            # UNIVERSAL RECURSIVE CHECK: Tipi ne olursa olsun (column_list, column vs.) 
            # alt bloğu (children) varsa HER ZAMAN recursive olarak getir.
            if block.get("has_children", False):
                child_content = get_page_content(block.get("id"), depth + 1, max_depth)
                if child_content.strip():
                    content.append(child_content)
                    
        return "\n".join(content)
    except Exception as e:
        logger.error(f"Notion sayfası {block_id} (derinlik {depth}) getirilirken hata: {e}")
        return f"[Hata: Notion blokları okunamadı - {e}]"

def search_notion(query: str) -> str:
    """Genel arama için fallback (Eğer ID direkt bulunamazsa kullanılır)."""
    if not notion:
        return "[Uyarı: Notion API anahtarı yapılandırılmamış.]"
    
    try:
        response = notion.search(query=query, filter={"property": "object", "value": "page"})
        results = response.get("results", [])
        if not results:
            return "Eşleşen Notion sayfası bulunamadı."
        
        search_results = []
        for page in results[:2]: # Bağlamı şişirmemek için ilk 2 sonuç
            title = "İsimsiz"
            properties = page.get("properties", {})
            for prop in properties.values():
                if prop.get("id") == "title" and prop.get("title"):
                    title = "".join([rt.get("plain_text", "") for rt in prop.get("title", [])])
                    break
            
            search_results.append(f"Sayfa Başlığı: {title} (ID: {page.get('id')})")
            
            page_id = page.get("id")
            # Arama sonuçlarında derinliği 1 ile sınırla
            content = get_page_content(page_id, max_depth=1)
            if content:
                search_results.append(f"İçerik özeti:\n{content[:800]}...\n")
            search_results.append("---")
            
        return "\n".join(search_results)
    except Exception as e:
        logger.error(f"Notion aramasında hata oluştu: {e}")
        return f"[Hata: Notion aramasında bir sorun oluştu - {e}]"
