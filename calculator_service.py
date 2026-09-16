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
        
        # 1. Status ve Difficulty Band
        if required_term_gpa > 4.00:
            status = "IMPOSSIBLE"
            difficulty_band = "MATEMATİKSEL OLARAK İMKANSIZ"
        elif required_term_gpa >= 3.50:
            status = "CHALLENGING"
            difficulty_band = "ZOR (AA/BA Ağırlıklı)"
        else:
            status = "FEASIBLE"
            difficulty_band = "ORTA (Rahat Ulaşılabilir)"

        # 2. Leverage Impact Factor (Kaldıraç Çarpanı)
        leverage_impact_factor = round(akts_retaken / akts_term_total, 2) if akts_term_total > 0 else 0

        # 3. Verified Distribution Scenario (Örnek Kanıtlı Senaryo)
        if status == "FEASIBLE":
            scenario = {"Agir_Dersler": "CC/CB", "Orta_Dersler": "BB", "Kaldirac_Dersler": "AA"}
        elif status == "CHALLENGING":
            scenario = {"Agir_Dersler": "CB/BB", "Orta_Dersler": "BA", "Kaldirac_Dersler": "AA"}
        else:
            scenario = {"Tumu": "Mümkün Değil"}
        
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
            "is_possible": is_possible,
            "status": status,
            "difficulty_band": difficulty_band,
            "leverage_impact_factor": leverage_impact_factor,
            "verified_distribution_scenario": scenario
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
    
    # Simülasyon için de status ve zorluk bandı belirleyelim
    status = "FEASIBLE"
    difficulty_band = "SİMÜLASYON SONUCU"
    leverage_impact_factor = round(akts_retaken / akts_term_total, 2) if akts_term_total > 0 else 0
    
    return {
        "success": True,
        "akts_past": akts_past,
        "gno_current": gno_current,
        "akts_term_total": akts_term_total,
        "akts_retaken": akts_retaken,
        "new_total_akts": new_total_akts,
        "term_gpa_simulated": term_gpa_simulated,
        "total_points": round(total_points, 2),
        "resulting_gno": round(resulting_gno, 2),
        "status": status,
        "difficulty_band": difficulty_band,
        "leverage_impact_factor": leverage_impact_factor,
        "verified_distribution_scenario": {"Mesaj": "Bu bir simülasyondur, özel senaryo verilmemiştir."}
    }
