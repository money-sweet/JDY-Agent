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
    "sp_group": 2,         # SP群组标签
    "customer_branch": 3,  # 客户分部
    "company_stage": 4,    # 公司发展阶段
    "sub_group_en": 5,     # 客户所属小群英文
    "group_en": 6,         # 客户所属群英文
    "current_en": 7,       # 客户当前英文
    "industry1": 8,        # 客户一级行业
    "industry2": 9,        # 客户二级行业标签
    "industry3": 10,       # 客户三级行业标签
    "total_contract": 11,  # 公司累计合同金额
    "jdy_amount": 12,      # JDY合同额-总（公域加私域）
    "jdy_marketing_count": 13,  # JDY全量营销次数
    "jdy_fail_count": 14,       # JDY失败营销次数
    "jdy_fail_reason": 15,      # JDY失败中放弃原因
    "active_stage": 16,         # 客户活跃阶段
    "jdy_active_stage": 17,     # JDY客户活跃阶段
}


def load_excel():
    """读取Excel文件"""
    print(f"[INFO] 正在读取: {EXCEL_PATH}")
    df = pd.read_excel(EXCEL_PATH)
    cols = list(df.columns)
    print(f"[INFO] 共读取 {len(df)} 条客户记录, {len(cols)} 个字段")
    return df, cols


def classify_customers(df, cols):
    """根据JDY合同额分类客户
    
    大单客户: JDY合同额 >= 100万
    潜力客户: 完全未接触过JDY（无合同额 + 无营销记录）
    """
    jdy_col = cols[COLS["jdy_amount"]]
    marketing_col = cols[COLS["jdy_marketing_count"]]

    # 大单客户: JDY合同额 >= 100万
    big_deals = df[df[jdy_col] >= 1000000].copy()

    # 潜力客户: 严格筛选 - 无JDY合同额且无营销记录
    has_jdy_amount = df[jdy_col].notna() & (df[jdy_col] > 0)
    has_marketing = df[marketing_col].notna() & (df[marketing_col] > 0)
    
    # 完全未接触过JDY的客户
    potential = df[(~has_jdy_amount) & (~has_marketing)].copy()

    # 过滤掉无行业信息的客户
    industry_col = cols[COLS["industry1"]]
    potential = potential[potential[industry_col].notna() & (potential[industry_col] != "")].copy()

    print(f"[INFO] 大单客户: {len(big_deals)} 个 (JDY >= 100万)")
    print(f"[INFO] 潜力客户: {len(potential)} 个 (完全未接触JDY)")
    print(f"  - 已排除: 有JDY合同额或营销记录的客户")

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
    stage_col = cols[COLS["company_stage"]]
    branch_col = cols[COLS["customer_branch"]]
    total_col = cols[COLS["total_contract"]]
    jdy_col = cols[COLS["jdy_amount"]]
    marketing_col = cols[COLS["jdy_marketing_count"]]
    active_col = cols[COLS["jdy_active_stage"]]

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
                clean_value(row.get(stage_col, "")),
                "",  # company_scale 原表没有
                clean_value(row.get(branch_col, "")),
                "JDY",
                float(row.get(jdy_col, 0)) if pd.notna(row.get(jdy_col)) else 0,
                "",  # deal_date
                clean_value(row.get(industry3_col, "")),
                f"JDY合同额: {float(row.get(jdy_col, 0))/10000:.1f}万 | 营销次数: {int(row.get(marketing_col, 0)) if pd.notna(row.get(marketing_col)) else 0}",
                "",
                "",
                f"累计合同: {float(row.get(total_col, 0))/10000:.1f}万 | 活跃阶段: {clean_value(row.get(active_col, ''))}"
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

            cursor.execute("""
                INSERT INTO potential_customers (
                    customer_name, industry, sub_industry, company_type, company_scale,
                    region, cooperation_history, jdy_opportunity, business_status,
                    contact_person, contact_email
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                clean_value(row.get(name_col)),
                clean_value(row.get(industry_col)),
                clean_value(row.get(industry2_col, "")),
                clean_value(row.get(stage_col, "")),
                "",
                clean_value(row.get(branch_col, "")),
                f"帆软累计合同: {float(row.get(total_col, 0))/10000:.1f}万",
                jdy_status,
                clean_value(row.get(active_col, "")),
                "",
                ""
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
    """一键导入全部客户数据"""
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

    print("\n" + "=" * 60)
    print(f"[OK] 导入完成! 大单: {n1}, 潜力: {n2}")
    print("=" * 60)

    return True


if __name__ == "__main__":
    auto_import_all()
