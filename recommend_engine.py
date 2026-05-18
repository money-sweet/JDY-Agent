"""
客户推荐引擎
基于历史大单，推荐同行业潜力客户
"""
from database import get_db


class RecommendEngine:
    """推荐引擎"""

    # 匹配权重配置
    WEIGHTS = {
        "industry_match": 4.0,      # 行业匹配（最高权重）
        "sub_industry_match": 2.5,  # 细分行业匹配
        "scale_match": 1.5,         # 规模匹配
        "region_match": 1.0,        # 区域匹配
        "cooperation_bonus": 1.5,   # 有合作历史加分
        "jdy_opportunity": 2.0,     # JDY机会明确加分
    }

    def __init__(self):
        self.db = get_db()

    def get_all_deals(self):
        """获取所有历史大单"""
        cursor = self.db.cursor()
        cursor.execute("SELECT * FROM big_deals ORDER BY deal_amount DESC")
        return [dict(row) for row in cursor.fetchall()]

    def get_all_potential_customers(self):
        """获取所有潜力客户"""
        cursor = self.db.cursor()
        cursor.execute("SELECT * FROM potential_customers")
        return [dict(row) for row in cursor.fetchall()]

    def calculate_match_score(self, deal, customer):
        """计算匹配分数"""
        score = 0.0
        reasons = []

        # 1. 行业匹配
        deal_industry = (deal.get("industry") or "").strip()
        cust_industry = (customer.get("industry") or "").strip()
        if deal_industry and cust_industry:
            if deal_industry == cust_industry:
                score += self.WEIGHTS["industry_match"]
                reasons.append(f"同属'{deal_industry}'行业")
            elif deal_industry in cust_industry or cust_industry in deal_industry:
                score += self.WEIGHTS["industry_match"] * 0.7
                reasons.append(f"行业相近（{deal_industry} vs {cust_industry}）")

        # 2. 细分行业匹配
        deal_sub = (deal.get("sub_industry") or "").strip()
        cust_sub = (customer.get("sub_industry") or "").strip()
        if deal_sub and cust_sub and deal_sub == cust_sub:
            score += self.WEIGHTS["sub_industry_match"]
            reasons.append(f"同属'{deal_sub}'细分行业")

        # 3. 规模匹配
        deal_scale = (deal.get("company_scale") or "").strip()
        cust_scale = (customer.get("company_scale") or "").strip()
        if deal_scale and cust_scale:
            if deal_scale == cust_scale:
                score += self.WEIGHTS["scale_match"]
                reasons.append(f"规模相近（{deal_scale}）")
            else:
                # 简单的大小级别匹配
                scale_levels = {"小型": 1, "中型": 2, "大型": 3, "100-500人": 2, "500-1000人": 3,
                               "1000-3000人": 4, "3000-5000人": 5, "5000+人": 6, "10000+人": 7}
                dl = scale_levels.get(deal_scale, 0)
                cl = scale_levels.get(cust_scale, 0)
                if dl > 0 and cl > 0 and abs(dl - cl) <= 1:
                    score += self.WEIGHTS["scale_match"] * 0.5
                    reasons.append(f"规模相近（{deal_scale} vs {cust_scale}）")

        # 4. 区域匹配
        deal_region = (deal.get("region") or "").strip()
        cust_region = (customer.get("region") or "").strip()
        if deal_region and cust_region and deal_region == cust_region:
            score += self.WEIGHTS["region_match"]
            reasons.append(f"同区域（{deal_region}）")

        # 5. 合作历史加分
        coop = (customer.get("cooperation_history") or "").strip()
        if coop and ("已合作" in coop or "老客户" in coop):
            score += self.WEIGHTS["cooperation_bonus"]
            reasons.append("已有帆软产品合作基础")

        # 6. JDY机会明确加分
        jdy_opp = (customer.get("jdy_opportunity") or "").strip()
        if jdy_opp and len(jdy_opp) > 5:
            score += self.WEIGHTS["jdy_opportunity"]
            reasons.append(f"JDY需求明确：{jdy_opp[:30]}...")

        # 7. 商务状态加分
        status = (customer.get("business_status") or "").strip()
        if status:
            if "高意向" in status:
                score += 1.0
                reasons.append("商务状态：高意向")
            elif "重点跟进" in status:
                score += 0.5
                reasons.append("商务状态：重点跟进")

        # 归一化到 1-10 分
        max_possible = sum(self.WEIGHTS.values()) + 1.0
        normalized_score = round(1 + (score / max_possible) * 9, 1)
        normalized_score = min(10.0, max(1.0, normalized_score))

        return normalized_score, reasons

    def generate_recommendations(self, top_n=20):
        """生成推荐列表
        
        三条件筛选（必须全部满足）：
        1. 同行业（强制匹配）
        2. 历史未购买过JDY（auto_import已筛选）
        3. 未创建过JDY机会（auto_import已筛选）
        """
        deals = self.get_all_deals()
        customers = self.get_all_potential_customers()

        if not deals or not customers:
            return []

        recommendations = []

        for customer in customers:
            best_match = None
            best_score = 0
            best_reasons = []

            for deal in deals:
                # 条件1: 强制同行业匹配
                deal_industry = (deal.get("industry") or "").strip()
                cust_industry = (customer.get("industry") or "").strip()
                if not deal_industry or not cust_industry:
                    continue
                if deal_industry != cust_industry:
                    continue  # 不同行业，跳过

                score, reasons = self.calculate_match_score(deal, customer)
                if score > best_score:
                    best_score = score
                    best_match = deal
                    best_reasons = reasons

            if best_match and best_score >= 3.0:
                recommendations.append({
                    "customer_id": customer["id"],
                    "customer_name": customer["customer_name"],
                    "industry": customer.get("industry", ""),
                    "sub_industry": customer.get("sub_industry", ""),
                    "company_type": customer.get("company_type", ""),
                    "company_scale": customer.get("company_scale", ""),
                    "region": customer.get("region", ""),
                    "cooperation_history": customer.get("cooperation_history", ""),
                    "jdy_opportunity": customer.get("jdy_opportunity", ""),
                    "business_status": customer.get("business_status", ""),
                    "contact_person": customer.get("contact_person", ""),
                    "contact_email": customer.get("contact_email", ""),
                    "source_deal_id": best_match["id"],
                    "source_deal_customer": best_match["customer_name"],
                    "source_deal_amount": best_match.get("deal_amount", 0),
                    "source_deal_use_case": best_match.get("use_case", ""),
                    "source_deal_success": best_match.get("success_factors", ""),
                    "match_score": best_score,
                    "match_reasons": best_reasons,
                })

        # 按匹配分数排序
        recommendations.sort(key=lambda x: x["match_score"], reverse=True)
        return recommendations[:top_n]

    def save_recommendations(self, recommendations):
        """保存推荐记录到数据库"""
        cursor = self.db.cursor()
        cursor.execute("DELETE FROM recommendations")  # 清空旧推荐

        for rec in recommendations:
            cursor.execute("""
                INSERT INTO recommendations
                (source_deal_id, target_customer_id, match_score, match_reason, status)
                VALUES (?, ?, ?, ?, ?)
            """, (
                rec["source_deal_id"],
                rec["customer_id"],
                rec["match_score"],
                "; ".join(rec["match_reasons"]),
                "pending"
            ))

        self.db.commit()

    def get_recommendations_from_db(self):
        """从数据库获取已保存的推荐"""
        cursor = self.db.cursor()
        cursor.execute("""
            SELECT r.*, pc.*, bd.customer_name as source_customer, bd.deal_amount, bd.use_case
            FROM recommendations r
            JOIN potential_customers pc ON r.target_customer_id = pc.id
            JOIN big_deals bd ON r.source_deal_id = bd.id
            ORDER BY r.match_score DESC
        """)
        return [dict(row) for row in cursor.fetchall()]
