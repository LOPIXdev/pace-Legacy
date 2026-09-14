import asyncio
import sys
import codecs
import httpx
from config import NOTION_API_KEY
import json

if sys.stdout.encoding != 'utf-8':
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')

NOTION_VERSION = "2022-06-28"
headers = {
    "Authorization": f"Bearer {NOTION_API_KEY}",
    "Notion-Version": NOTION_VERSION,
    "Content-Type": "application/json"
}

async def main():
    if not NOTION_API_KEY:
        print("HATA: NOTION_API_KEY ortam değişkeni bulunamadı. Lütfen .env dosyanızı kontrol edin.")
        return
        
    print("=== NOTION WORKSPACE ARAMASI (SEARCH) ===")
    
    try:
        url = "https://api.notion.com/v1/search"
        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=headers, json={})
            response.raise_for_status()
            results = response.json().get("results", [])
    except Exception as e:
        print(f"Notion arama hatası: {e}")
        return
        
    print(f"Toplam {len(results)} eleman bulundu:\n")
    
    target_page_id = None
    target_page_title = None
    
    for item in results:
        item_type = item.get("object")
        item_id = item.get("id")
        
        title = "İsimsiz"
        properties = item.get("properties", {})
        
        if item_type == "page":
            for prop in properties.values():
                if prop.get("id") == "title" and prop.get("title"):
                    title = "".join([rt.get("plain_text", "") for rt in prop.get("title", [])])
                    break
        elif item_type == "database":
            title_prop = item.get("title", [])
            if title_prop:
                title = "".join([rt.get("plain_text", "") for rt in title_prop])
                
        print(f"[{item_type.upper()}] {title} \n    ID: {item_id}\n")
        
        if item_type == "page" and target_page_id is None:
            if "w.t" in title.lower() or "web" in title.lower():
                target_page_id = item_id
                target_page_title = title

    print("========================================\n")
    
    if target_page_id:
        print(f">>> HEDEF SAYFA İNCELENİYOR: '{target_page_title}' (ID: {target_page_id})\n")
        
        try:
            url_blocks = f"https://api.notion.com/v1/blocks/{target_page_id}/children?page_size=100"
            async with httpx.AsyncClient() as client:
                blocks_res = await client.get(url_blocks, headers=headers)
                blocks_res.raise_for_status()
                blocks = blocks_res.json().get("results", [])
                
                for i, block in enumerate(blocks, 1):
                    b_type = block.get("type", "Bilinmiyor")
                    has_children = block.get("has_children", False)
                    print(f"{i}. Blok Tipi: {b_type} | Alt Bloğu (Children) Var Mı: {has_children}")
                    
                    if has_children:
                        print(f"   └─ Alt bloklar (children) analiz ediliyor...")
                        url_child = f"https://api.notion.com/v1/blocks/{block['id']}/children?page_size=5"
                        child_res = await client.get(url_child, headers=headers)
                        if child_res.status_code == 200:
                            child_blocks = child_res.json().get("results", [])
                            for j, c_block in enumerate(child_blocks, 1):
                                c_type = c_block.get("type")
                                print(f"      {i}.{j} Alt Blok Tipi: {c_type}")
                            if len(child_blocks) == 5:
                                print("      ... (devamı var)")
        except Exception as e:
            print(f"Blok çekme hatası: {e}")
    else:
        print("İsminde 'W.T' veya 'Web' geçen bir hedef sayfa bulunamadı.")

if __name__ == "__main__":
    asyncio.run(main())
