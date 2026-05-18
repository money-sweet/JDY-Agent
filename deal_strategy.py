"""
打单攻略分析器
通过网络搜索获取客户公开信息，生成打单策略分析
"""
from duckduckgo_search import DDGS


class DealStrategyAnalyzer:
    """基于网络搜索的打单攻略分析器"""

    # 简道云主要竞品
    COMPETITORS = [
        {"name": "明道云", "keyword": "明道云"},
        {"name": "氚云", "keyword": "氚云"},
        {"name": "钉钉宜搭", "keyword": "宜搭"},
        {"name": "轻流", "keyword": "轻流"},
        {"name": "伙伴云", "keyword": "伙伴云"},
        {"name": "用友YonBuilder", "keyword": "用友低代码"},
        {"name": "金蝶云苍穹", "keyword": "金蝶云苍穹低代码"},
    ]

    # 行业通用信息化痛点
    INDUSTRY_WEAKNESSES = {
        "制造业": [
            "生产数据分散在 Excel/纸质单据中，缺乏统一管理平台",
            "订单交付周期长，跨部门协同效率低，进度不透明",
            "质量追溯困难，客诉处理响应慢，不良品管理粗放",
        ],
        "建筑业": [
            "项目进度不透明，现场管理依赖人工汇报",
            "材料成本核算困难，预算超支频发",
            "分包商协同效率低，签证变更管理混乱",
        ],
        "批发和零售业": [
            "库存数据不同步，缺货与积压并存",
            "多渠道订单管理复杂，错发漏发率高",
            "会员数据分散，缺乏精准营销能力",
        ],
        "金融业": [
            "审批流程冗长，合规成本高",
            "数据孤岛严重，报表时效性差",
            "风控模型迭代慢，响应市场变化能力弱",
        ],
        "医疗卫生": [
            "患者信息分散，跨科室协作困难",
            "耗材管理混乱，成本难以精确控制",
            "质控数据收集依赖手工，合规压力大",
        ],
        "能源化工": [
            "安全管理信息化程度低，隐患排查依赖人工",
            "设备巡检记录分散，预防性维护不到位",
            "环保数据报送繁琐，合规风险高",
        ],
        "房地产": [
            "项目全生命周期数据割裂，决策缺乏数据支撑",
            "供应商管理分散，招采过程不透明",
            "客户跟进依赖个人经验，转化率低",
        ],
        "交通运输": [
            "车辆调度依赖人工，资源利用率低",
            "运输轨迹不透明，客户查询体验差",
            "运费结算流程繁琐，对账困难",
        ],
    }

    def __init__(self):
        pass

    def analyze(self, customer_name, industry, sub_industry, region, company_type=""):
        """生成完整的打单攻略分析

        Returns:
            dict: 包含经营范围、业务属性、信息化弱点、竞品分析、策略建议
        """
        result = {
            "customer_name": customer_name,
            "industry": industry,
            "sub_industry": sub_industry,
            "region": region,
            "business_scope": "",
            "business_attributes": [],
            "it_weaknesses": [],
            "competitors": [],
            "strategy_suggestions": [],
        }

        # 1. 搜索企业工商信息/经营范围
        scope_info = self._search_business_scope(customer_name)
        result["business_scope"] = scope_info.get("scope", "")
        result["business_attributes"] = scope_info.get("attributes", [])

        # 2. 搜索信息化弱点
        weaknesses = self._search_it_weaknesses(customer_name, industry)
        result["it_weaknesses"] = weaknesses

        # 3. 搜索竞品案例
        competitors = self._search_competitors(customer_name, industry)
        result["competitors"] = competitors

        # 4. 生成策略建议
        result["strategy_suggestions"] = self._generate_strategy(
            customer_name, industry, result["it_weaknesses"], result["competitors"]
        )

        return result

    def _search_business_scope(self, customer_name):
        """搜索企业经营范围和业务属性"""
        try:
            with DDGS() as ddgs:
                query = f"{customer_name} 经营范围 工商信息"
                results = list(ddgs.text(query, max_results=3))

            scope = ""
            for r in results:
                body = r.get("body", "")
                if len(body) > 30:
                    scope = body[:400]
                    break

            if not scope:
                scope = "未在公开网络检索到该企业的详细工商经营范围信息。"

            # 从经营范围推断业务属性
            attributes = self._infer_attributes(scope)

            return {"scope": scope, "attributes": attributes}
        except Exception as e:
            print(f"[DealStrategy] 搜索经营范围失败: {e}")
            return {
                "scope": "网络搜索服务暂时不可用，以下为基于行业经验的推断。",
                "attributes": [],
            }

    def _infer_attributes(self, text):
        """从文本中推断业务属性"""
        attrs = []
        keywords = {
            "生产制造企业": ["制造", "生产", "加工", "组装", "工厂"],
            "贸易流通企业": ["销售", "贸易", "批发", "零售", "经销", "进出口"],
            "科技研发企业": ["科技", "技术", "研发", "软件开发", "信息技术"],
            "服务型企业": ["服务", "咨询", "设计", "运维", "外包"],
            "工程建设企业": ["建筑", "工程", "施工", "安装", "监理"],
            "物流运输企业": ["物流", "运输", "仓储", "配送", "供应链"],
        }
        for attr, words in keywords.items():
            if any(w in text for w in words):
                if attr not in attrs:
                    attrs.append(attr)
        return attrs[:3]  # 最多取3个

    def _search_it_weaknesses(self, customer_name, industry):
        """搜索信息化方面的弱点/痛点"""
        weaknesses = []
        try:
            with DDGS() as ddgs:
                # 尝试多个搜索角度
                queries = [
                    f"{customer_name} 数字化转型 痛点 挑战",
                    f"{customer_name} 信息化 问题 困难",
                    f"{industry} 行业 数字化 信息化 痛点",
                ]
                for query in queries:
                    results = list(ddgs.text(query, max_results=2))
                    for r in results:
                        body = r.get("body", "")
                        if len(body) > 40:
                            weaknesses.append(body[:220])
                    if len(weaknesses) >= 3:
                        break
        except Exception as e:
            print(f"[DealStrategy] 搜索信息化弱点失败: {e}")

        # 如果搜索结果不足，补充行业通用痛点
        if len(weaknesses) < 3:
            defaults = self.INDUSTRY_WEAKNESSES.get(
                industry,
                [
                    "信息化程度整体偏低，业务流程依赖人工和纸质单据",
                    "部门间数据孤岛严重，缺乏统一的数据管理平台",
                    "报表统计耗时耗力，管理层决策缺乏实时数据支撑",
                ],
            )
            for d in defaults:
                if d not in weaknesses:
                    weaknesses.append(d)
                if len(weaknesses) >= 3:
                    break

        return weaknesses[:3]

    def _search_competitors(self, customer_name, industry):
        """搜索竞品是否有该客户或同行业的案例"""
        competitors_found = []
        try:
            with DDGS() as ddgs:
                for comp in self.COMPETITORS:
                    # 搜索竞品 + 客户名称
                    query = f"{comp['keyword']} {customer_name} 客户案例"
                    results = list(ddgs.text(query, max_results=2))

                    has_case = False
                    evidence = ""
                    match_type = "无明确匹配"

                    for r in results:
                        title = r.get("title", "")
                        body = r.get("body", "")
                        snippet = title + " " + body

                        # 判断是否包含客户名称（取前4个字匹配，避免全称差异）
                        short_name = customer_name[:4] if len(customer_name) >= 4 else customer_name
                        if short_name in snippet:
                            has_case = True
                            evidence = body[:180]
                            match_type = "疑似已合作"
                            break

                    # 如果没有直接匹配，搜索竞品 + 行业案例
                    if not has_case:
                        query2 = f"{comp['keyword']} {industry} 行业 案例"
                        results2 = list(ddgs.text(query2, max_results=1))
                        for r in results2:
                            body = r.get("body", "")
                            if len(body) > 30:
                                evidence = body[:180]
                                match_type = f"有{industry}行业案例"
                                break

                    competitors_found.append({
                        "name": comp["name"],
                        "has_case": has_case,
                        "evidence": evidence,
                        "match_type": match_type,
                    })
        except Exception as e:
            print(f"[DealStrategy] 搜索竞品失败: {e}")

        return competitors_found

    def _generate_strategy(self, customer_name, industry, weaknesses, competitors):
        """基于分析结果生成打单策略建议"""
        suggestions = []

        # 基于弱点生成
        if weaknesses:
            suggestions.append(
                f"针对「{weaknesses[0][:30]}...」的核心痛点，建议以"
                f"简道云{industry}行业解决方案为切入点，强调快速上线和零代码灵活配置的优势。"
            )

        # 基于竞品生成
        active_competitors = [c for c in competitors if c["has_case"]]
        if active_competitors:
            comp_names = "、".join([c["name"] for c in active_competitors[:2]])
            suggestions.append(
                f"⚠️ 竞品预警：{comp_names}已有该客户或同行业标杆案例。"
                f"建议提前准备差异化方案，突出简道云在数据联动、复杂业务流和 FineReport 集成方面的优势。"
            )
        else:
            suggestions.append(
                f"✅ 竞品渗透迹象较弱，是简道云切入的良好时机。"
                f"建议快速建立 POC，用同行业标杆案例增强说服力。"
            )

        # 通用建议
        suggestions.append(
            f"建议邀请客户参观帆软{industry}行业标杆客户，"
            f"或安排简道云产品专家进行场景化 demo 演示，重点展示生产管理/供应链协同模块。"
        )

        return suggestions
