import logging

logger = logging.getLogger(__name__)

def calculate_gpa_target(akts_past: int, gno_current: float, akts_term_total: int, akts_retaken: int, gno_target: float) -> dict:
    """
    GNO hesaplamasında 'Payda Yanılgısını' önlemek için deterministik matematik motoru.
    
    akts_past: Geçmiş denenmiş toplam AKTS (Örn: 127)
    gno_current: Mevcut GNO (Örn: 1.98)
    akts_term_total: Bu dönem alınan toplam AKTS (Örn: 30)
    akts_retaken: Bu dönem alınan derslerden "alttan/tekrar" olanların toplam AKTS'si (Örn: 19)
    gno_target: Hedeflenen yeni GNO (Örn: 2.50)
    """
    try:
        # Geçmişte biriktirilen kalite puanı
        current_quality_points = akts_past * gno_current
        
        # YENİ PAYDA: Tekrar alınan derslerin AKTS'si geçmişte zaten hesaba katıldığı için, 
        # yeni paydaya eklenirken past_akts + (term_total - retaken) formülü uygulanır.
        new_total_akts = akts_past + (akts_term_total - akts_retaken)
        
        # Hedefe ulaşmak için dönem sonu olması gereken toplam kalite puanı
        target_quality_points = new_total_akts * gno_target
        
        # Bu dönem kazanılması gereken net kalite puanı (eski tekrarların yerine geçecek olanlarla beraber)
        required_term_points = target_quality_points - current_quality_points
        
        # Hedeflenen dönem ortalaması
        # (Bu noktada tekrarlar dahil tüm alınan derslerin kredi ağırlıklı not ortalaması hesaplanır)
        required_term_gpa = required_term_points / akts_term_total if akts_term_total > 0 else 0
        
        is_possible = required_term_gpa <= 4.0
        
        return {
            "success": True,
            "akts_past": akts_past,
            "gno_current": gno_current,
            "akts_term_total": akts_term_total,
            "akts_retaken": akts_retaken,
            "gno_target": gno_target,
            "new_total_akts": new_total_akts,
            "required_term_points": required_term_points,
            "required_term_gpa": round(required_term_gpa, 2),
            "is_possible": is_possible
        }
    except Exception as e:
        logger.error(f"GNO Hesaplama Hatası: {e}")
        return {"success": False, "error": str(e)}



def simulate_forward_gpa(akts_past: float, gno_current: float, akts_term_total: float, akts_retaken: float, term_gpa_simulated: float) -> dict:
    new_total_akts = akts_past + (akts_term_total - akts_retaken)
    past_points = akts_past * gno_current
    term_points = akts_term_total * term_gpa_simulated
    total_points = past_points + term_points
    resulting_gno = total_points / new_total_akts if new_total_akts > 0 else 0.0
    
    return {
        "success": True,
        "akts_past": akts_past,
        "gno_current": gno_current,
        "akts_term_total": akts_term_total,
        "akts_retaken": akts_retaken,
        "new_total_akts": new_total_akts,
        "term_gpa_simulated": term_gpa_simulated,
        "total_points": round(total_points, 2),
        "resulting_gno": round(resulting_gno, 2)
    }
