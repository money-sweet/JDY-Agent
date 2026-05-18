"""
自动导入全量客户信息
从 D:\AI开发&学习\JDY业务\JDY客户推荐\全量客户信息.xlsx 读取
- JDY合同额 >= 100万 → 历史大单（标杆客户）
- JDY合同额 < 100万 或 为空 → 潜力客户
"""
import pandas as pd
import os
from database import get_db

EXCEL_PATH = r"D:\AI开发&学习\JDY业务\JDY客户推荐\全量客户信息.xlsx"

# 列索引（基于Excel实际结构）
COLS = {
    "company_id": 0,       # 公司ID
    "company_name": 1,     # 公司名称
    "sp_group": 2,         # SP客群标签
    "customer_tier": 3,    # 客户分层（头部/小腰/尾部/大腰）
    "company_region": 4,   # 公司归属战区（北京大区/华东区等）
    "sales_group": 5,      # 责任销售小组中英文
    "sales_person": 6,     # 责任销售中英文（格式：英文名-中文名）
    "pre_sales": 7,        # 责任售前中英文
    "industry1": 8,        # 客户一级行业
    "industry2": 9,        # 客户二级行业标签
    "industry3": 10,       # 客户三级行业标签
    "total_contract": 11,  # 公司累计合同金额
    "jdy_amount": 12,      # JDY合同额-总（非关联）
    "jdy_opportunity_count": 13,  # JDY全量机会数
    "jdy_fail_count": 14,       # JDY失败机会数
    "jdy_follow_count": 15,     # JDY跟进中机会数
    "business_record_count": 16,    # 客户商务记录数
    "jdy_business_record_count": 17, # JDY客户商务记录数
}


def load_excel():
    """读取Excel文件"""
    print(f"[INFO] 正在读取: {EXCEL_PATH}")
    df = pd.read_excel(EXCEL_PATH)
    cols = list(df.columns)
    print(f"[INFO] 共读取 {len(df)} 条客户记录, {len(cols)} 个字段")
    return df, cols


def _sub_industry_match(sub1, sub2):
    """判断两个二级行业是否有交集（支持组合值如'能源化工,医药制造'）"""
    if not sub1 or not sub2:
        return False
    parts1 = [s.strip() for s in str(sub1).split(",")]
    parts2 = [s.strip() for s in str(sub2).split(",")]
    for p in parts1:
        if p in parts2:
            return True
    return False


def _get_big_deal_industries(big_deals_df, cols):
    """提取大单客户的一级+二级行业集合，用于辐射判断"""
    industry_col = cols[COLS["industry1"]]
    industry2_col = cols[COLS["industry2"]]
    industries = {}
    for _, row in big_deals_df.iterrows():
        ind1 = str(row.get(industry_col, "")).strip()
        ind2 = str(row.get(industry2_col, "")).strip()
        if not ind1:
            continue
        if ind1 not in industries:
            industries[ind1] = set()
        if ind2:
            for part in ind2.split(","):
                industries[ind1].add(part.strip())
    return industries


def classify_customers(df, cols):
    """根据JDY合同额分类客户，并严格限定潜力客户范围

    大单客户: JDY合同额 >= 100万
    潜力客户: 必须同时满足以下条件
        1. 未购买过JDY（JDY合同额为0或空）
        2. 未建过JDY机会（JDY客户活跃阶段为0或空）
        3. 被大单二级行业辐射（一级行业相同且二级行业有交集）
    """
    jdy_col = cols[COLS["jdy_amount"]]
    jdy_stage_col = cols[COLS["jdy_business_record_count"]]
    industry_col = cols[COLS["industry1"]]
    industry2_col = cols[COLS["industry2"]]

    # 大单客户: JDY合同额 >= 100万
    big_deals = df[df[jdy_col] >= 1000000].copy()

    # 条件1: 未购买过JDY（合同额为0或空）
    has_jdy_amount = df[jdy_col].notna() & (df[jdy_col] > 0)
    potential = df[~has_jdy_amount].copy()

    # 条件2: 未建过JDY机会（JDY客户活跃阶段为0或空/NaN）
    def _has_jdy_opportunity(row):
        stage = row.get(jdy_stage_col)
        if pd.isna(stage):
            return False
        try:
            return float(stage) > 0
        except (ValueError, TypeError):
            return bool(str(stage).strip())

    potential = potential[~potential.apply(_has_jdy_opportunity, axis=1)].copy()

    # 条件3: 过滤掉无行业信息的客户
    potential = potential[potential[industry_col].notna() & (potential[industry_col] != "")].copy()

    # 条件4: 被大单二级行业辐射
    big_industries = _get_big_deal_industries(big_deals, cols)
    radiated_mask = []
    for _, row in potential.iterrows():
        ind1 = str(row.get(industry_col, "")).strip()
        ind2 = str(row.get(industry2_col, "")).strip()
        if ind1 in big_industries:
            # 一级行业匹配，检查二级行业是否有交集
            if _sub_industry_match(ind2, ", ".join(big_industries[ind1])):
                radiated_mask.append(True)
            else:
                radiated_mask.append(False)
        else:
            radiated_mask.append(False)

    potential = potential[radiated_mask].copy()

    print(f"[INFO] 大单客户: {len(big_deals)} 个 (JDY >= 100万)")
    print(f"[INFO] 潜力客户: {len(potential)} 个")
    print(f"  - 筛选条件: 未购JDY + 未建JDY机会 + 被大单二级行业辐射")

    return big_deals, potential


def clean_value(val):
    """清洗数据值"""
    if pd.isna(val):
        return ""
    if isinstance(val, str):
        return val.strip()
    return str(val)


def import_to_db(df, cols, table_type="deals"):
    """导入到数据库"""
    conn = get_db()
    cursor = conn.cursor()

    name_col = cols[COLS["company_name"]]
    industry_col = cols[COLS["industry1"]]
    industry2_col = cols[COLS["industry2"]]
    industry3_col = cols[COLS["industry3"]]
    tier_col = cols[COLS["customer_tier"]]
    region_col = cols[COLS["company_region"]]
    sales_col = cols[COLS["sales_person"]]
    total_col = cols[COLS["total_contract"]]
    jdy_col = cols[COLS["jdy_amount"]]
    marketing_col = cols[COLS["jdy_opportunity_count"]]
    active_col = cols[COLS["business_record_count"]]

    imported = 0

    if table_type == "deals":
        # 清空旧数据
        cursor.execute("DELETE FROM big_deals")

        for _, row in df.iterrows():
            cursor.execute("""
                INSERT INTO big_deals (
                    customer_name, industry, sub_industry, company_type, company_scale,
                    region, product_line, deal_amount, deal_date, use_case,
                    success_factors, contact_person, contact_email, cooperation_history
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                clean_value(row.get(name_col)),
                clean_value(row.get(industry_col)),
                clean_value(row.get(industry2_col, "")),
                clean_value(row.get(tier_col, "")),
                "",  # company_scale 原表没有
                clean_value(row.get(region_col, "")),
                "JDY",
                float(row.get(jdy_col, 0)) if pd.notna(row.get(jdy_col)) else 0,
                "",  # deal_date
                clean_value(row.get(industry3_col, "")),
                f"JDY合同额: {float(row.get(jdy_col, 0))/10000:.1f}万 | 机会数: {int(row.get(marketing_col, 0)) if pd.notna(row.get(marketing_col)) else 0}",
                "",
                "",
                f"累计合同: {float(row.get(total_col, 0))/10000:.1f}万 | 商务记录: {clean_value(row.get(active_col, ''))}"
            ))
            imported += 1

    else:
        # 清空旧数据
        cursor.execute("DELETE FROM potential_customers")

        for _, row in df.iterrows():
            jdy_amt = float(row.get(jdy_col, 0)) if pd.notna(row.get(jdy_col)) else 0
            marketing_cnt = int(row.get(marketing_col, 0)) if pd.notna(row.get(marketing_col)) else 0

            # 判断JDY状态
            if jdy_amt > 0:
                jdy_status = f"已购JDY {jdy_amt/10000:.1f}万"
            else:
                jdy_status = "未购买JDY"

            marketing_cnt = int(row.get(marketing_col, 0)) if pd.notna(row.get(marketing_col)) else 0

            # 提取责任销售中文名（格式：英文名-中文名）
            sales_raw = clean_value(row.get(sales_col, ""))
            sales_name = sales_raw.split("-")[-1].strip() if "-" in sales_raw else sales_raw

            cursor.execute("""
                INSERT INTO potential_customers (
                    customer_name, industry, sub_industry, company_type, company_scale,
                    region, cooperation_history, jdy_opportunity, business_status,
                    contact_person, contact_email, total_contract, jdy_marketing_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                clean_value(row.get(name_col)),
                clean_value(row.get(industry_col)),
                clean_value(row.get(industry2_col, "")),
                clean_value(row.get(tier_col, "")),
                "",
                clean_value(row.get(region_col, "")),
                f"帆软累计合同: {float(row.get(total_col, 0))/10000:.1f}万",
                jdy_status,
                clean_value(row.get(active_col, "")),
                sales_name,
                "",
                float(row.get(total_col, 0)) if pd.notna(row.get(total_col)) else 0,
                marketing_cnt
            ))
            imported += 1

    conn.commit()

    # 清空旧的推荐记录（因为客户数据已更新）
    cursor.execute("DELETE FROM recommendations")
    cursor.execute("DELETE FROM case_cards")
    cursor.execute("DELETE FROM tracking_events")
    conn.commit()
    conn.close()

    return imported


def auto_import_all():
    """一键导入全部客户数据，并自动生成推荐"""
    print("=" * 60)
    print("JDY 智能营销 Agent - 自动导入全量客户")
    print("=" * 60)

    if not os.path.exists(EXCEL_PATH):
        print(f"[ERROR] 文件不存在: {EXCEL_PATH}")
        return False

    df, cols = load_excel()
    big_deals, potential = classify_customers(df, cols)

    print("\n[INFO] 正在导入大单客户...")
    n1 = import_to_db(big_deals, cols, "deals")
    print(f"[OK] 导入 {n1} 个大单客户")

    print("\n[INFO] 正在导入潜力客户...")
    n2 = import_to_db(potential, cols, "potential")
    print(f"[OK] 导入 {n2} 个潜力客户")

    # 显示大单行业分布
    industry_col = cols[COLS["industry1"]]
    print(f"\n[INFO] 大单客户行业分布:")
    for ind, count in big_deals[industry_col].value_counts().items():
        print(f"  {ind}: {count} 个")

    print("\n[INFO] 潜力客户Top10行业:")
    for ind, count in potential[industry_col].value_counts().head(10).items():
        print(f"  {ind}: {count} 个")

    # 导入完成后自动生成推荐（避免服务重启后推荐表为空）
    print("\n[INFO] 正在生成智能推荐...")
    from recommend_engine import RecommendEngine
    engine = RecommendEngine()
    recs = engine.generate_recommendations(top_n=50)
    engine.save_recommendations(recs)
    print(f"[OK] 生成 {len(recs)} 条推荐")

    print("\n" + "=" * 60)
    print(f"[OK] 导入完成! 大单: {n1}, 潜力: {n2}, 推荐: {len(recs)}")
    print("=" * 60)

    return True


if __name__ == "__main__":
    auto_import_all()
