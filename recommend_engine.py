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

    def _sub_industry_match(self, deal_sub, cust_sub):
        """判断二级行业是否匹配（支持组合值如'能源化工,医药制造'）"""
        if not deal_sub or not cust_sub:
            return False
        deal_parts = [s.strip() for s in deal_sub.split(",")]
        cust_parts = [s.strip() for s in cust_sub.split(",")]
        # 只要双方有任一二级行业标签重叠，就算匹配
        for d in deal_parts:
            if d in cust_parts:
                return True
        return False

    def calculate_match_score(self, deal, customer):
        """计算匹配分数

        核心逻辑（二级行业辐射）：
        1. 与大单客户同一级行业（基础门槛）
        2. 与大单客户有二级行业对应关系（核心辐射条件）
        3. 客户分层匹配、历史合作情况（额外加分）
        """
        score = 0.0
        reasons = []

        deal_industry = (deal.get("industry") or "").strip()
        cust_industry = (customer.get("industry") or "").strip()
        if not deal_industry or not cust_industry or deal_industry != cust_industry:
            return 0, []

        # 核心：二级行业辐射关系
        deal_sub = (deal.get("sub_industry") or "").strip()
        cust_sub = (customer.get("sub_industry") or "").strip()
        sub_match = self._sub_industry_match(deal_sub, cust_sub)

        if sub_match:
            # 被大单二级行业辐射到 → 高分
            score = 8.5
            reasons.append(f"与标杆客户'{deal.get('customer_name', '')}'同属'{deal_industry}-{cust_sub}'")
        else:
            # 一级行业相同但二级行业不相关 → 基础分
            score = 5.0
            reasons.append(f"与标杆客户'{deal.get('customer_name', '')}'同属'{deal_industry}'行业")

        # 同区域额外加分
        deal_region = (deal.get("region") or "").strip()
        cust_region = (customer.get("region") or "").strip()
        if deal_region and cust_region and deal_region == cust_region:
            score += 0.5
            reasons.append(f"同区域（{deal_region}）")

        # 客户分层匹配加分（公司发展阶段）
        deal_stage = (deal.get("company_type") or "").strip()
        cust_stage = (customer.get("company_type") or "").strip()
        if deal_stage and cust_stage and deal_stage == cust_stage:
            score += 0.5
            reasons.append(f"同客户分层（{cust_stage}）")

        # 历史合作情况加分（帆软累计合同金额）
        total_contract = customer.get("total_contract") or 0
        try:
            total_contract = float(total_contract)
        except (ValueError, TypeError):
            total_contract = 0

        if total_contract >= 5000000:
            score += 2.0
            reasons.append("深度合作客户（累计合同≥500万）")
        elif total_contract >= 1000000:
            score += 1.5
            reasons.append("中等合作客户（累计合同≥100万）")
        elif total_contract >= 500000:
            score += 1.0
            reasons.append("稳定合作客户（累计合同≥50万）")
        elif total_contract >= 100000:
            score += 0.5
            reasons.append("轻度合作客户（累计合同≥10万）")

        # JDY营销次数加分（有营销历史说明线索被验证过）
        marketing_count = customer.get("jdy_marketing_count") or 0
        try:
            marketing_count = int(marketing_count)
        except (ValueError, TypeError):
            marketing_count = 0

        if marketing_count > 10:
            score += 0.2
            reasons.append(f"JDY高频营销客户（{marketing_count}次触达）")
        elif marketing_count >= 6:
            score += 0.6
            reasons.append(f"多次JDY营销触达（{marketing_count}次）")
        elif marketing_count >= 1:
            score += 0.3
            reasons.append(f"有JDY营销历史（{marketing_count}次）")

        # 归一化到 1-10 分
        normalized_score = round(min(10.0, max(1.0, score)), 1)

        return normalized_score, reasons

    def generate_recommendations(self, top_n=20):
        """生成推荐列表
        
        筛选条件（必须全部满足）：
        1. 被大单二级行业辐射到（score >= 8，即二级行业匹配）
        2. JDY合同额为0或空（auto_import已筛选）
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

            if best_match and best_score >= 8.0:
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
                    "company_type": customer.get("company_type", ""),
                    "jdy_marketing_count": customer.get("jdy_marketing_count", 0),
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
