from notion_client import AsyncClient
from config import NOTION_API_KEY
import logging
import re
import asyncio
import time

logger = logging.getLogger(__name__)

notion = AsyncClient(auth=NOTION_API_KEY) if NOTION_API_KEY else None

page_cache = {}
CACHE_TTL = 900 

page_cache.clear()

def extract_page_mappings(identity_text: str) -> dict:
    mappings = {}
    pattern = r"-\s*\**([a-zA-Z0-9_ öçşığüÖÇŞİĞÜ.]+)\**\s*:\s*([a-zA-Z0-9\-]{32,36})"
    for match in re.finditer(pattern, identity_text):
        alias = match.group(1).strip().lower()
        page_id = match.group(2).strip()
        mappings[alias] = page_id
    return mappings

async def fetch_blocks_paginated(block_id: str) -> list:
    if not notion:
        return []
    blocks = []
    cursor = None
    while True:
        try:
            kwargs = {"block_id": block_id, "page_size": 100}
            if cursor:
                kwargs["start_cursor"] = cursor
            response = await notion.blocks.children.list(**kwargs)
            blocks.extend(response.get("results", []))
            if response.get("has_more"):
                cursor = response.get("next_cursor")
            else:
                break
        except Exception as e:
            logger.error(f"Sayfalama hatası ({block_id}): {e}")
            break
    return blocks

async def get_page_content(block_id: str, depth: int = 0, max_depth: int = 10) -> str:
    """Evrensel özyinelemeli (recursive) blok çekici. has_children olan her bloka girer."""
    if not notion or depth > max_depth:
        return ""
        
    try:
        blocks = await fetch_blocks_paginated(block_id)
        
        children_tasks = {}
        for block in blocks:
            # TİP AYRIMI YAPMAKSIZIN has_children == True ise task oluşturulur
            if block.get("has_children", False):
                children_tasks[block["id"]] = asyncio.create_task(
                    get_page_content(block["id"], depth + 1, max_depth)
                )
                
        if children_tasks:
            # return_exceptions=True ile bir hatanın tüm ağacı durdurması engellenir
            await asyncio.gather(*children_tasks.values(), return_exceptions=True)
            
        content = []
        indent = "  " * depth
        
        is_first_table_row = True
        
        for block in blocks:
            block_type = block.get("type")
            if not block_type: continue
            
            block_data = block.get(block_type, {})
            rich_text = block_data.get("rich_text", []) if isinstance(block_data, dict) else []
            text = "".join([rt.get("plain_text", "") for rt in rich_text])
            
            md_line = ""
            if block_type == "paragraph": 
                md_line = f"{indent}{text}"
            elif block_type.startswith("heading_"):
                level = int(block_type.split("_")[1])
                prefix = "> " if block_data.get("is_toggleable", False) else ""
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
                lang = block_data.get("language", "")
                md_line = f"\n{indent}```{lang}\n{text}\n{indent}```\n"
            elif block_type == "quote": 
                md_line = f"{indent}> {text}"
            elif block_type == "callout":
                icon = block_data.get("icon", {}).get("emoji", "")
                if not isinstance(icon, str): icon = ""
                md_line = f"{indent}> {icon} {text}"
            elif block_type == "table":
                pass 
            elif block_type == "table_row":
                cells = block_data.get("cells", [])
                row_texts = []
                for cell in cells:
                    cell_text = "".join([rt.get("plain_text", "") for rt in cell])
                    row_texts.append(cell_text.strip().replace("\n", " "))
                    
                md_line = f"{indent}| " + " | ".join(row_texts) + " |"
                
                if is_first_table_row:
                    separator = f"{indent}|" + "|".join(["---"] * len(cells)) + "|"
                    md_line += f"\n{separator}"
                    is_first_table_row = False
                    
            elif block_type in ["column_list", "column", "divider", "bookmark", "breadcrumb"]:
                pass
            else:
                if text: md_line = f"{indent}{text}"
                
            if md_line.strip():
                content.append(md_line)
                
            # HER HALÜKARDA ÇOCUK BLOKLAR EKLENİR
            if block.get("has_children", False):
                task = children_tasks[block["id"]]
                if task.exception():
                    child_content = f"{indent}[Hata: Alt blok okunamadı - {task.exception()}]"
                else:
                    child_content = task.result()
                    
                if child_content.strip():
                    content.append(child_content)
                    
        return "\n".join(content)
    except Exception as e:
        logger.error(f"Blok {block_id} getirilirken hata: {e}")
        return f"[Hata: {e}]"

async def get_page_title(page_id: str) -> str:
    """Terminal logu için sayfa adını hızlıca çeker."""
    if not notion: return page_id
    try:
        response = await notion.pages.retrieve(page_id=page_id)
        properties = response.get("properties", {})
        for prop in properties.values():
            if prop.get("id") == "title" and prop.get("title"):
                return "".join([rt.get("plain_text", "") for rt in prop.get("title", [])])
    except:
        pass
    return page_id

async def get_cached_page_content(page_id: str, max_depth: int = 10) -> str:
    current_time = time.time()
    if page_id in page_cache:
        content, timestamp = page_cache[page_id]
        if current_time - timestamp < CACHE_TTL:
            logger.info(f"Cache HIT: {page_id}")
            return content
            
    logger.info(f"Cache MISS: {page_id}, Notion'dan indiriliyor (Paralel)...")
    content = await get_page_content(page_id, depth=0, max_depth=max_depth)
    page_cache[page_id] = (content, current_time)
    
    # Terminal Debug Logu
    title = await get_page_title(page_id)
    print(f"[Notion Engine] '{title}' sayfası toplam {len(content)} karakter olarak çekildi.")
    
    return content

async def search_notion(query: str) -> str:
    if not notion:
        return "[Uyarı: Notion API anahtarı yapılandırılmamış.]"
    try:
        response = await notion.search(query=query, filter={"property": "object", "value": "page"})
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
            content = await get_cached_page_content(page.get("id"), max_depth=1)
            if content:
                search_results.append(f"İçerik özeti:\n{content[:800]}...\n")
            search_results.append("---")
            
        return "\n".join(search_results)
    except Exception as e:
        logger.error(f"Notion aramasında hata oluştu: {e}")
        return f"[Hata: Notion araması başarısız - {e}]"
