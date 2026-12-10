from pace_runtime import require_safe_runtime

require_safe_runtime()

import httpx
from config import NOTION_API_KEY, NOTION_DAILY_PAGE_ID
from security import normalize_notion_id, MAX_APPEND_BLOCKS
import logging
import asyncio
import time
import re
import difflib

logger = logging.getLogger(__name__)

NOTION_VERSION = "2022-06-28"
BASE_URL = "https://api.notion.com/v1"

page_cache = {}
CACHE_TTL = 900 
discovered_subpages = {}

def clear_cache():
    page_cache.clear()
    logger.info("Notion in-memory önbelleği temizlendi.")

def get_headers():
    return {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json"
    }

_page_mappings_cache = None
_page_mappings_timestamp = 0
MAPPINGS_CACHE_TTL = 3600

def validated_write_target(page_id):
    """Write boundary: a well-formed ID that is a known catalog, discovered or daily page."""
    target = normalize_notion_id(page_id)
    if not target:
        return None
    known = set()
    for pid in list((_page_mappings_cache or {}).values()) + list(discovered_subpages.values()) + [NOTION_DAILY_PAGE_ID]:
        norm = normalize_notion_id(pid)
        if norm:
            known.add(norm)
    return target if target in known else None

async def extract_page_mappings(identity_text: str = "") -> dict:
    """
    Workspace'teki sayfaları asenkron olarak tarar ve normalize edilmiş isimleri/ID'leri döndürür.
    Performans için 1 saat (3600 sn) cache kullanır.
    """
    global _page_mappings_cache, _page_mappings_timestamp
    import time
    
    current_time = time.time()
    if _page_mappings_cache is not None and (current_time - _page_mappings_timestamp < MAPPINGS_CACHE_TTL):
        return _page_mappings_cache

    mappings = {}
    if not NOTION_API_KEY:
        return mappings
        
    url = f"{BASE_URL}/search"
    payload = {"filter": {"property": "object", "value": "page"}}
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await make_request(client, "POST", url, json=payload)
            if response:
                data = response
                for page in data.get("results", []):
                    title = "İsimsiz"
                    props = page.get("properties", {})
                    for prop_val in props.values():
                        if prop_val.get("id") == "title" and prop_val.get("title"):
                            title = "".join([rt.get("plain_text", "") for rt in prop_val.get("title", [])])
                            break
                            
                    if title != "İsimsiz":
                        norm_title = title.lower().strip()
                        mappings[norm_title] = page["id"]
    except Exception as e:
        logger.warning(f"Sayfa haritalaması çekilirken hata: {e}")
        
    # Eski statik markdown (identity.md) eşleşmelerini fallback olarak ekle
    if identity_text:
        import re
        pattern = r"-\s*\**([a-zA-Z0-9_ öçşığüÖÇŞİĞÜ.&()-]+?)\**\s*:\s*\**\s*([a-zA-Z0-9\-]{32,36})"
        for match in re.finditer(pattern, identity_text):
            alias = match.group(1).strip().lower()
            page_id = match.group(2).strip()
            if alias not in mappings:
                mappings[alias] = page_id
                
    if mappings:
        _page_mappings_cache = mappings
        _page_mappings_timestamp = current_time
        
    return mappings

_notion_semaphore = None

def get_semaphore():
    global _notion_semaphore
    if _notion_semaphore is None:
        _notion_semaphore = asyncio.Semaphore(3)
    return _notion_semaphore

async def make_request(client, method, url, **kwargs):
    """Güvenli, hata tolere eden genel HTTP istek fonksiyonu."""
    if not NOTION_API_KEY:
        return None
        
    semaphore = get_semaphore()
    async with semaphore:
        try:
            response = await client.request(method, url, headers=get_headers(), timeout=30.0, **kwargs)
            if response.status_code == 429:
                # Rate limit - basit fallback
                await asyncio.sleep(1.5)
                response = await client.request(method, url, headers=get_headers(), timeout=30.0, **kwargs)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"HTTP Hatası ({method} {url}): {e}")
            return None
        except Exception as e:
            logger.error(f"Bilinmeyen Hata ({method} {url}): {e}")
            return None

def normalize_text(text: str) -> str:
    # Küçük harf, TR karakter koruma ve alfasayısal olmayanları silme
    text = text.lower()
    text = re.sub(r'[^a-z0-9ğüşıöç ]', ' ', text)
    return " ".join(text.split())

def match_score(query: str, title: str) -> float:
    # Akıllı & Esnek (Fuzzy) eşleşme puanlaması
    norm_query = normalize_text(query)
    norm_title = normalize_text(title)
    
    if not norm_query or not norm_title:
        return 0.0
        
    if norm_query == norm_title:
        return 100.0
        
    if norm_query in norm_title:
        return 80.0
        
    # Akronim kontrolü (Örn: W.T -> Web Tasarımı)
    query_words = norm_query.split()
    title_words = norm_title.split()
    
    if len(title_words) > 1:
        title_acronym = "".join([w[0] for w in title_words if len(w) > 0])
        query_acronym = "".join([w[0] for w in query_words if len(w) > 0])
        
        if query_acronym and title_acronym and (query_acronym == title_acronym or query_acronym in title_acronym):
            return 75.0
            
    # Esnek kelime/token eşleşmesi (Fuzzy Matching)
    return difflib.SequenceMatcher(None, norm_query, norm_title).ratio() * 100.0

async def query_database(client, db_id: str, indent: str) -> str:
    """Veritabanı satırlarını (child_database) çekip tablo/liste formatında döner."""
    url = f"{BASE_URL}/databases/{db_id}/query"
    data = await make_request(client, "POST", url, json={"page_size": 100})
    if not data or not data.get("results"):
        return f"{indent}[Veritabanı Boş veya Okunamadı]"
        
    results = data["results"]
    lines = []
    
    for page in results:
        props = page.get("properties", {})
        row_data = []
        for p_name, p_val in props.items():
            p_type = p_val.get("type")
            text_val = ""
            if p_type == "title":
                text_val = "".join([rt.get("plain_text", "") for rt in p_val.get("title", [])])
            elif p_type == "rich_text":
                text_val = "".join([rt.get("plain_text", "") for rt in p_val.get("rich_text", [])])
            elif p_type == "select" and p_val.get("select"):
                text_val = p_val["select"].get("name", "")
            elif p_type == "multi_select":
                text_val = ", ".join([s.get("name", "") for s in p_val.get("multi_select", [])])
            elif p_type == "date" and p_val.get("date"):
                text_val = p_val["date"].get("start", "")
            elif p_type == "checkbox":
                text_val = "Evet" if p_val.get("checkbox") else "Hayır"
            elif p_type == "number":
                text_val = str(p_val.get("number", ""))
            
            if text_val:
                row_data.append(f"{p_name}: {text_val}")
                
        if row_data:
            lines.append(f"{indent}- " + " | ".join(row_data))
            
    return "\n".join(lines)

async def get_page_content(client, block_id: str, depth: int = 0, max_depth: int = 15) -> str:
    """Derinlemesine Recursive Block Traversal - Tüm kenar durumlarını çözer."""
    if depth > max_depth:
        return ""
        
    url = f"{BASE_URL}/blocks/{block_id}/children"
    cursor = None
    blocks = []
    
    # Tüm sayfaları (pagination) çek
    while True:
        params = {"page_size": 100}
        if cursor:
            params["start_cursor"] = cursor
        
        data = await make_request(client, "GET", url, params=params)
        if not data:
            break
            
        blocks.extend(data.get("results", []))
        if data.get("has_more"):
            cursor = data.get("next_cursor")
        else:
            break
            
    if not blocks:
        return ""
        
    indent = "  " * depth
    is_first_table_row = True
    
    parsed_blocks = []
    
    for block in blocks:
        b_type = block.get("type", "")
        # KRİTİK: API'ye sorgu atılacak çocuk bloğun kendi ID'si
        b_id = block["id"] 
        has_children = block.get("has_children", False)
        
        b_data = block.get(b_type, {})
        
        md_line = ""
        rich_text_key = "rich_text"
        
        # Standart text extract (çoğu blok tipi için geçerli)
        text = ""
        if isinstance(b_data, dict) and rich_text_key in b_data:
            text = "".join([rt.get("plain_text", "") for rt in b_data[rich_text_key]])
            
        if b_type == "paragraph":
            md_line = f"{indent}{text}" if text else ""
        elif b_type.startswith("heading_"):
            level = int(b_type.split("_")[1])
            prefix = "> " if b_data.get("is_toggleable", False) else ""
            md_line = f"\n{indent}{'#' * level} {prefix}{text}"
        elif b_type == "toggle":
            md_line = f"{indent}> {text}"
        elif b_type == "bulleted_list_item":
            md_line = f"{indent}* {text}"
        elif b_type == "numbered_list_item":
            md_line = f"{indent}1. {text}"
        elif b_type == "to_do":
            checked = b_data.get("checked", False)
            md_line = f"{indent}- [{'x' if checked else ' '}] {text}"
        elif b_type == "code":
            lang = b_data.get("language", "")
            md_line = f"\n{indent}```{lang}\n{text}\n{indent}```"
        elif b_type == "quote":
            md_line = f"{indent}> {text}"
        elif b_type == "callout":
            icon = b_data.get("icon", {}).get("emoji", "")
            md_line = f"{indent}> {icon} {text}"
        elif b_type == "table":
            is_first_table_row = True
            # table root itself has no text, but has_children = True
        elif b_type == "table_row":
            cells = b_data.get("cells", [])
            row_texts = []
            for cell in cells:
                cell_text = "".join([rt.get("plain_text", "") for rt in cell]).strip().replace("\n", " ")
                row_texts.append(cell_text)
            
            row_md = f"{indent}| " + " | ".join(row_texts) + " |"
            if is_first_table_row:
                separator = f"{indent}|" + "|".join(["---"] * len(cells)) + "|"
                md_line = f"{row_md}\n{separator}"
                is_first_table_row = False
            else:
                md_line = row_md
        elif b_type == "child_page":
            page_title = b_data.get("title", "İsimsiz Alt Sayfa")
            discovered_subpages[page_title.lower().strip()] = b_id
            md_line = f"\n{indent}### Alt Sayfa: {page_title}"
            has_children = True # Alt sayfaların içini her zaman çek
        elif b_type == "child_database":
            db_title = b_data.get("title", "İsimsiz Veritabanı")
            md_line = f"\n{indent}### Veritabanı: {db_title}"
            db_content = await query_database(client, b_id, indent + "  ")
            if db_content:
                md_line += f"\n{db_content}"
            has_children = False # Database çocukları zaten sorgu ile çekildi, ekstra recursive gerekmez
        elif b_type == "synced_block":
            synced_from = b_data.get("synced_from")
            if synced_from:
                b_id = synced_from.get("block_id") # Orijinal kaynağa yönlendir
                has_children = True
                
        parsed_blocks.append({"md_line": md_line, "has_children": has_children, "b_id": b_id, "child_text": ""})
            
    # Paralel child fetch işlemi
    tasks = []
    for block_info in parsed_blocks:
        if block_info["has_children"]:
            tasks.append(get_page_content(client, block_info["b_id"], depth + 1, max_depth))
            
    if tasks:
        child_results = await asyncio.gather(*tasks, return_exceptions=True)
        task_idx = 0
        for block_info in parsed_blocks:
            if block_info["has_children"]:
                res = child_results[task_idx]
                if isinstance(res, str):
                    block_info["child_text"] = res
                else:
                    logger.error(f"Child fetch error: {res}")
                task_idx += 1
                
    content = []
    for block_info in parsed_blocks:
        if block_info["md_line"].strip():
            content.append(block_info["md_line"])
        if block_info["child_text"].strip():
            content.append(block_info["child_text"])
            
    return "\n".join(content)

async def get_cached_page_content(page_id: str, max_depth: int = 15, force_refresh: bool = False) -> str:
    page_id = normalize_notion_id(page_id)
    if not page_id:
        logger.warning("Geçersiz Notion ID reddedildi.")
        return ""
    current_time = time.time()
    if not force_refresh and page_id in page_cache:
        content, timestamp = page_cache[page_id]
        if current_time - timestamp < CACHE_TTL:
            logger.info(f"[CACHE HIT] Sayfa ID: {page_id}")
            return content
            
    logger.info(f"[CACHE MISS/FORCE REFRESH] Sayfa ID: {page_id} çekiliyor...")
    
    async with httpx.AsyncClient() as client:
        content = await get_page_content(client, page_id, depth=0, max_depth=max_depth)
        
    if content:
        page_cache[page_id] = (content, current_time)
        
        logger.info(f"[NOTION ÇEKİM] Karakter Sayısı: {len(content)}")
        
    return content

async def search_notion(query: str) -> str:
    if not NOTION_API_KEY:
        return "[Uyarı: Notion API anahtarı yapılandırılmamış.]"
        
    url = f"{BASE_URL}/search"
    payload = {
        "query": query,
        "filter": {"property": "object", "value": "page"}
    }
    
    async with httpx.AsyncClient() as client:
        data = await make_request(client, "POST", url, json=payload)
        
    if not data or not data.get("results"):
        return "Eşleşen Notion sayfası bulunamadı."
        
    best_match = None
    best_score = -1.0
    
    for page in data["results"]:
        title = "İsimsiz"
        props = page.get("properties", {})
        for prop_val in props.values():
            if prop_val.get("id") == "title" and prop_val.get("title"):
                title = "".join([rt.get("plain_text", "") for rt in prop_val.get("title", [])])
                break
                
        score = match_score(query, title)
        if score > best_score:
            best_score = score
            best_match = {"id": page["id"], "title": title}
            
    if best_score > 0 and best_match:
        logger.info(f"[Fuzzy Search] Sorgu: '{query}' -> Eşleşen: '{best_match['title']}' (Skor: {best_score})")
        content = await get_cached_page_content(best_match["id"])
        
        return f"Sayfa Başlığı: {best_match['title']} (ID: {best_match['id']})\n\nİçerik:\n{content}"
    else:
        return f"'{query}' için Notion'da uygun bir sayfa bulunamadı."

async def append_markdown_to_page(page_id: str, markdown_text: str) -> bool:
    if not NOTION_API_KEY:
        return False
    page_id = validated_write_target(page_id)
    if not page_id:
        logger.warning("Notion yazma hedefi doğrulanamadı; yazma reddedildi.")
        return False
        
    url = f"{BASE_URL}/blocks/{page_id}/children"
    blocks = []
    
    lines = markdown_text.split("\n")
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        if line.startswith("### "):
            blocks.append({
                "object": "block",
                "type": "heading_3",
                "heading_3": {"rich_text": [{"type": "text", "text": {"content": line[4:]}}]}
            })
        elif line.startswith("## "):
            blocks.append({
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": [{"type": "text", "text": {"content": line[3:]}}]}
            })
        elif line.startswith("# "):
            blocks.append({
                "object": "block",
                "type": "heading_1",
                "heading_1": {"rich_text": [{"type": "text", "text": {"content": line[2:]}}]}
            })
        elif line.startswith("- [ ] ") or line.startswith("- [x] "):
            checked = line.startswith("- [x] ")
            blocks.append({
                "object": "block",
                "type": "to_do",
                "to_do": {"rich_text": [{"type": "text", "text": {"content": line[6:]}}], "checked": checked}
            })
        elif line.startswith("- ") or line.startswith("* "):
            blocks.append({
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": line[2:]}}]}
            })
        elif line.startswith("> "):
            blocks.append({
                "object": "block",
                "type": "callout",
                "callout": {"rich_text": [{"type": "text", "text": {"content": line[2:]}}]}
            })
        else:
            blocks.append({
                "object": "block",
                "type": "paragraph",
                "paragraph": {"rich_text": [{"type": "text", "text": {"content": line}}]}
            })
            
    if len(blocks) > MAX_APPEND_BLOCKS:
        logger.warning("Notion yazma boyutu sınırı aşıldı; yazma reddedildi.")
        return False

    import asyncio
    chunk_size = 100
    for i in range(0, len(blocks), chunk_size):
        chunk = blocks[i:i + chunk_size]
        payload = {"children": chunk}
        success = False
        async with httpx.AsyncClient() as client:
            for attempt in range(3):
                try:
                    res = await make_request(client, "PATCH", url, json=payload)
                    if res:
                        success = True
                        break
                    else:
                        logger.warning(f"Notion append başarısız, deneme {attempt+1}/3")
                except Exception as e:
                    logger.warning(f"Notion append hata: {e}, deneme {attempt+1}/3")
                
                if attempt < 2:
                    await asyncio.sleep(2 ** (attempt + 1))
            
            if not success:
                logger.error("Notion append tüm denemelere rağmen başarısız oldu.")
                return False
    return True

