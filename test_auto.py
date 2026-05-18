from auto_import import auto_import_all
from recommend_engine import RecommendEngine

auto_import_all()

engine = RecommendEngine()
recs = engine.generate_recommendations(top_n=10)
engine.save_recommendations(recs)

print('\nTop 5 recommendations:')
for i, r in enumerate(recs[:5], 1):
    print(f"{i}. [{r['match_score']}] {r['customer_name']}")
    print(f"   Industry: {r['industry']} | Benchmark: {r['source_deal_customer']}")
    reasons = r['match_reasons']
    if reasons:
        print(f"   Reason: {reasons[0]}")
    print()
