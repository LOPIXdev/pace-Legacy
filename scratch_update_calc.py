import codecs

code = '''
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
'''

with codecs.open('c:/BERK/PACE/calculator_service.py', 'r', encoding='utf-8') as f:
    content = f.read()
    
with codecs.open('c:/BERK/PACE/calculator_service.py', 'w', encoding='utf-8') as f:
    f.write(content + '\n' + code)
print('SUCCESS')

