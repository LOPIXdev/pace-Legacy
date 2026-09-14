from notion_client import Client
from config import NOTION_API_KEY
import logging
import re

logger = logging.getLogger(__name__)

# Initialize Notion Client if the API key is present
notion = Client(auth=NOTION_API_KEY) if NOTION_API_KEY else None

def extract_page_mappings(identity_text: str) -> dict:
    mappings = {}
    pattern = r"-\s*\**([a-zA-Z0-9_ öçşığüÖÇŞİĞÜ.]+)\**\s*:\s*([a-zA-Z0-9\-]{32,36})"
    for match in re.finditer(pattern, identity_text):
        alias = match.group(1).strip().lower()
        page_id = match.group(2).strip()
        mappings[alias] = page_id
    return mappings

def fetch_blocks_paginated(block_id: str) -> list:
    if not notion:
        return []
    blocks = []
    cursor = None
    while True:
        try:
            kwargs = {"block_id": block_id, "page_size": 100}
            if cursor:
                kwargs["start_cursor"] = cursor
            response = notion.blocks.children.list(**kwargs)
            blocks.extend(response.get("results", []))
            if response.get("has_more"):
                cursor = response.get("next_cursor")
            else:
                break
        except Exception as e:
            logger.error(f"Sayfalama ile bloklar getirilirken hata: {e}")
            break
    return blocks

def get_block_text(block: dict) -> str:
    block_type = block.get("type")
    if not block_type:
        return ""
    block_data = block.get(block_type, {})
    rich_text = block_data.get("rich_text", []) if isinstance(block_data, dict) else []
    return "".join([rt.get("plain_text", "") for rt in rich_text])

def flexible_match(keywords: list, text: str) -> bool:
    """
    Rakamlı sorguları (Örn: '3. hafta', '3 hafta', '3.') Notion'daki 
    liste/madde formatlarıyla (3 -, 3., 3), 3:, Hafta 3) esnek eşleştirir.
    """
    text_lower = text.lower()
    for kw in keywords:
        kw_lower = kw.lower().strip()
        # 1. Birebir düz eşleşme
        if kw_lower in text_lower:
            return True
            
        # 2. Rakam içeren ('hafta' vb) esnek regex eşleşmesi
        match = re.search(r'\b(\d+)\b', kw_lower)
        if match:
            num = match.group(1)
            # Rakamın yanında " -", ".", ")", ":" veya "hafta" kelimesi aranır
            pattern = rf"\b{num}\s*([.\-):]|hafta|bölüm|bolum)\b|\b(hafta|bölüm|bolum)\s*{num}\b"
            if re.search(pattern, text_lower):
                return True
                
    return False

def get_page_content(block_id: str, depth: int = 0, max_depth: int = 4) -> str:
    if not notion or depth > max_depth:
        return ""
        
    try:
        blocks = fetch_blocks_paginated(block_id)
        content = []
        indent = "  " * depth
        
        for block in blocks:
            block_type = block.get("type")
            if not block_type:
                continue
                
            block_data = block.get(block_type, {})
            text = get_block_text(block)
            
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
                if not isinstance(icon, str): icon = ""
                md_line = f"{indent}> {icon} {text}"
            else:
                if text:
                    md_line = f"{indent}{text}"
            
            if md_line.strip():
                content.append(md_line)
                
            if block.get("has_children", False):
                child_content = get_page_content(block.get("id"), depth + 1, max_depth)
                if child_content.strip():
                    content.append(child_content)
                    
        return "\n".join(content)
    except Exception as e:
        logger.error(f"Notion sayfası {block_id} (derinlik {depth}) getirilirken hata: {e}")
        return f"[Hata: Notion blokları okunamadı - {e}]"

def search_hierarchy_and_fetch_target(page_id: str, query_keywords: list, depth: int = 1) -> str:
    if not query_keywords:
        return get_page_content(page_id)
        
    keywords = [k.lower() for k in query_keywords if k.strip()]
    if not keywords:
        return get_page_content(page_id)
        
    blocks = fetch_blocks_paginated(page_id)
    matching_content = []
    
    CONTAINER_KEYWORDS = ["içerik", "izlence", "plan", "müfredat", "haftalık", "konular", "dersler", "notlar", "haftalar", "syllabus"]
    
    for block in blocks:
        block_text = get_block_text(block).lower()
        has_children = block.get("has_children", False)
        block_type = block.get("type", "")
        
        # Regex tabanlı esnek eşleştirme fonksiyonunu kullanıyoruz
        matches_exact = flexible_match(keywords, block_text)
        
        is_container = any(cw in block_text for cw in CONTAINER_KEYWORDS)
        is_main_node = (depth <= 2) and block_type in ["toggle", "heading_1", "heading_2", "heading_3", "column_list", "column"]
        
        should_explore = matches_exact or is_container or is_main_node
        
        if should_explore and has_children:
            deeper_content = search_hierarchy_and_fetch_target(block.get("id"), query_keywords, depth + 1)
            
            if deeper_content:
                matching_content.append(f"### {get_block_text(block)}\n{deeper_content}")
            elif matches_exact:
                # Alt dallarda hedef YOK ama BU BLOK tam olarak kullanıcının aradığı terimi içeriyor
                full_content = get_page_content(block.get("id"), depth=0, max_depth=10)
                matching_content.append(f"### {get_block_text(block)}\n{full_content}")
                
        elif matches_exact and not has_children:
            matching_content.append(get_block_text(block))
            
    return "\n".join(matching_content)

def search_notion(query: str) -> str:
    if not notion:
        return "[Uyarı: Notion API anahtarı yapılandırılmamış.]"
    
    try:
        response = notion.search(query=query, filter={"property": "object", "value": "page"})
        results = response.get("results", [])
        if not results:
            return "Eşleşen Notion sayfası bulunamadı."
        
        search_results = []
        for page in results[:2]: 
            title = "İsimsiz"
            properties = page.get("properties", {})
            for prop in properties.values():
                if prop.get("id") == "title" and prop.get("title"):
                    title = "".join([rt.get("plain_text", "") for rt in prop.get("title", [])])
                    break
            
            search_results.append(f"Sayfa Başlığı: {title} (ID: {page.get('id')})")
            
            content = get_page_content(page.get("id"), max_depth=1)
            if content:
                search_results.append(f"İçerik özeti:\n{content[:800]}...\n")
            search_results.append("---")
            
        return "\n".join(search_results)
    except Exception as e:
        logger.error(f"Notion aramasında hata oluştu: {e}")
        return f"[Hata: Notion aramasında bir sorun oluştu - {e}]"
