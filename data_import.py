"""
Excel/CSV 数据导入模块
"""
import pandas as pd
import sqlite3
from database import get_db


# 期望的列名映射（支持中文和英文）
COLUMN_MAPPING = {
    # 客户名称
    "客户名称": "customer_name",
    "客户": "customer_name",
    "company": "customer_name",
    "customer_name": "customer_name",
    # 行业
    "行业": "industry",
    "industry": "industry",
    # 细分行业
    "细分行业": "sub_industry",
    "sub_industry": "sub_industry",
    # 公司性质
    "公司性质": "company_type",
    "公司类型": "company_type",
    "company_type": "company_type",
    # 公司规模
    "公司规模": "company_scale",
    "规模": "company_scale",
    "company_scale": "company_scale",
    # 区域
    "区域": "region",
    "地区": "region",
    "region": "region",
    # 产品线
    "产品线": "product_line",
    "产品": "product_line",
    "product_line": "product_line",
    # 成交金额
    "成交金额": "deal_amount",
    "金额": "deal_amount",
    "合同金额": "deal_amount",
    "deal_amount": "deal_amount",
    # 成交日期
    "成交日期": "deal_date",
    "日期": "deal_date",
    "deal_date": "deal_date",
    # 应用场景
    "应用场景": "use_case",
    "场景": "use_case",
    "use_case": "use_case",
    # 成功因素
    "成功因素": "success_factors",
    "success_factors": "success_factors",
    # 联系人
    "联系人": "contact_person",
    "contact_person": "contact_person",
    # 联系邮箱
    "联系邮箱": "contact_email",
    "邮箱": "contact_email",
    "contact_email": "contact_email",
    # 合作历史
    "合作历史": "cooperation_history",
    "cooperation_history": "cooperation_history",
}


def normalize_columns(df):
    """标准化列名"""
    rename_map = {}
    for col in df.columns:
        col_clean = col.strip()
        if col_clean in COLUMN_MAPPING:
            rename_map[col] = COLUMN_MAPPING[col_clean]
    return df.rename(columns=rename_map)


def import_big_deals(file_path):
    """导入历史大单数据"""
    # 读取文件
    if file_path.endswith(".csv"):
        df = pd.read_csv(file_path, encoding="utf-8")
    else:
        df = pd.read_excel(file_path)

    # 标准化列名
    df = normalize_columns(df)

    # 确保必要列存在
    required = ["customer_name"]
    missing = [r for r in required if r not in df.columns]
    if missing:
        raise ValueError(f"缺少必要列: {missing}，可用列: {list(df.columns)}")

    # 填充缺失值
    for col in ["industry", "sub_industry", "company_type", "company_scale",
                "region", "product_line", "use_case", "success_factors",
                "contact_person", "contact_email", "cooperation_history"]:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str)
        else:
            df[col] = ""

    if "deal_amount" not in df.columns:
        df["deal_amount"] = 0.0
    else:
        df["deal_amount"] = pd.to_numeric(df["deal_amount"], errors="coerce").fillna(0)

    if "deal_date" not in df.columns:
        df["deal_date"] = ""
    else:
        df["deal_date"] = df["deal_date"].fillna("").astype(str)

    # 存入数据库
    conn = get_db()
    cursor = conn.cursor()

    imported = 0
    for _, row in df.iterrows():
        cursor.execute("""
            INSERT INTO big_deals (
                customer_name, industry, sub_industry, company_type, company_scale,
                region, product_line, deal_amount, deal_date, use_case,
                success_factors, contact_person, contact_email, cooperation_history
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            row.get("customer_name", ""),
            row.get("industry", ""),
            row.get("sub_industry", ""),
            row.get("company_type", ""),
            row.get("company_scale", ""),
            row.get("region", ""),
            row.get("product_line", ""),
            row.get("deal_amount", 0),
            row.get("deal_date", ""),
            row.get("use_case", ""),
            row.get("success_factors", ""),
            row.get("contact_person", ""),
            row.get("contact_email", ""),
            row.get("cooperation_history", "")
        ))
        imported += 1

    conn.commit()
    conn.close()
    return imported


def import_potential_customers(file_path):
    """导入潜力客户数据"""
    if file_path.endswith(".csv"):
        df = pd.read_csv(file_path, encoding="utf-8")
    else:
        df = pd.read_excel(file_path)

    df = normalize_columns(df)

    required = ["customer_name"]
    missing = [r for r in required if r not in df.columns]
    if missing:
        raise ValueError(f"缺少必要列: {missing}")

    for col in ["industry", "sub_industry", "company_type", "company_scale",
                "region", "cooperation_history", "jdy_opportunity",
                "business_status", "contact_person", "contact_email"]:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str)
        else:
            df[col] = ""

    conn = get_db()
    cursor = conn.cursor()

    imported = 0
    for _, row in df.iterrows():
        cursor.execute("""
            INSERT INTO potential_customers (
                customer_name, industry, sub_industry, company_type, company_scale,
                region, cooperation_history, jdy_opportunity, business_status,
                contact_person, contact_email
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            row.get("customer_name", ""),
            row.get("industry", ""),
            row.get("sub_industry", ""),
            row.get("company_type", ""),
            row.get("company_scale", ""),
            row.get("region", ""),
            row.get("cooperation_history", ""),
            row.get("jdy_opportunity", ""),
            row.get("business_status", ""),
            row.get("contact_person", ""),
            row.get("contact_email", "")
        ))
        imported += 1

    conn.commit()
    conn.close()
    return imported


def generate_sample_data():
    """生成示例数据（用于演示）"""
    import os

    sample_deals = [
        ["上海新动力汽车科技", "大制造", "电子电气", "国有控股", "1000-5000人", "上海", "JDY", 450000, "2024-03", "智能排班+工时管理+精益生产", "覆盖2000人，人员利用率提升30%", "张澍生", "zhangss@example.com", "已合作3年，FR+BI+JDY全产品线"],
        ["湖南华纳大药厂", "大健康", "医药制造", "上市公司", "500-1000人", "湖南", "JDY+FDL", 280000, "2024-01", "FDL+简道云打通ERP/北森，工时管理", "三个厂区上线，工时统计效率提升80%", "车昱呈", "cheyc@example.com", "首次合作，JDY试点项目"],
        ["天津普林电路", "大制造", "电子电气", "上市公司", "500-1000人", "天津", "JDY+FDL", 320000, "2023-11", "PCB质量管理+FDL数据仓库", "日活10000+，300+看板，质量追溯全覆盖", "刘懿瑶", "liuyy@example.com", "老客户增购，从FR扩展到JDY"],
        ["中铁特货物流", "大民生", "交通运输", "央企", "5000+人", "北京", "BI+JDY", 580000, "2024-06", "深度运营促成合作模式升级", "严选案例，覆盖财务+经营管理", "邢安", "xinga@example.com", "BI老客户，升级增加JDY"],
        ["中石化化销华北", "大制造", "能源化工", "央企", "2000-5000人", "天津", "JDY", 350000, "2023-09", "危险品水运数字化管理", "资质/计划/检查/动态全线上化", "刘懿瑶", "liuyy2@example.com", "新客户，JDY私有化部署"],
        ["延吉卷烟厂", "大制造", "烟草工业", "央企", "3000-5000人", "吉林", "JDY+FDL+BI", 720000, "2024-02", "122个简道云应用，742名用户", "生产+质量+设备全覆盖", "姜兴辰", "jiangxc@example.com", "老客户，从FR扩展到全产品线"],
        ["金风科技", "大制造", "电气设备", "上市公司", "5000+人", "北京", "JDY", 420000, "2023-12", "HSE安全管理系统", "整改率99.8%，10万+隐患数据", "黄珊", "huangs@example.com", "老客户增购，新增HSE场景"],
        ["晶科能源", "大制造", "光伏", "上市公司", "10000+人", "江西", "JDY+FR+BI", 1200000, "2024-04", "光伏一体化精益生产", "合同超100万，覆盖90%+生产指标", "者宇飞", "zheyf@example.com", "光伏行业龙头，首次合作"],
        ["河南中烟南阳卷烟厂", "大制造", "烟草工业", "央企", "1000-3000人", "河南", "JDY+FDL", 380000, "2023-08", "生产管理+质量管理+仓储物流", "保密案例，内部标杆", "吉浩平", "jihp@example.com", "老客户，JDY深度应用"],
        ["北斗智联科技", "大制造", "汽车零部件", "专精特新", "1000-3000人", "重庆", "JDY+FR+BI+FDL", 650000, "2024-05", "财务管报自动化，17个维度标准统一", "数据线上化率100%，管报效率大幅提升", "张国文", "zhanggw@example.com", "新客户，全产品线合作"],
    ]

    sample_customers = [
        ["潍柴动力股份有限公司", "大制造", "装备制造", "国有控股", "5000+人", "山东", "已合作FR，未购JDY", "生产管理数字化需求强烈", "意向客户", "王经理", "wangjl@weichai.com"],
        ["三一重工股份有限公司", "大制造", "装备制造", "上市公司", "10000+人", "湖南", "已合作FR+BI", "工程云助手场景匹配", "高意向", "李总监", "lizj@sany.com.cn"],
        ["比亚迪股份有限公司", "大制造", "整车制造", "上市公司", "200000+人", "广东", "已合作FR", "新能源汽车生产数字化", "重点跟进", "张部长", "zhangb@byd.com"],
        ["宁德时代新能源科技", "大制造", "电子电气", "上市公司", "50000+人", "福建", "未合作", "电池生产质量追溯", "潜在客户", "陈经理", "chenjl@catl.com"],
        ["海尔集团", "大制造", "家电3C", "民营", "100000+人", "山东", "已合作BI", "智慧工厂可视化平台", "高意向", "刘总", "liuz@haier.com"],
        ["美的集团股份有限公司", "大制造", "家电3C", "上市公司", "100000+人", "广东", "已合作FR+BI", "SRM采购云平台", "意向客户", "赵经理", "zhaojl@midea.com"],
        ["徐工集团工程机械", "大制造", "装备制造", "国有控股", "20000+人", "江苏", "未合作", "设备管理+售后服务", "潜在客户", "孙主任", "sunzw@xcmg.com"],
        ["立讯精密工业", "大制造", "精密电子", "上市公司", "100000+人", "广东", "已合作FR", "电子制造MES+质量管理", "重点跟进", "周总监", "zhouzj@luxshare.com"],
        ["中国中车集团", "大制造", "交通装备", "央企", "150000+人", "北京", "已合作FR+BI", "智能工厂监控平台", "高意向", "吴部长", "wub@crcgc.cc"],
        ["隆基绿能科技", "大制造", "光伏", "上市公司", "50000+人", "陕西", "未合作", "光伏精益生产数字化", "潜在客户", "郑经理", "zhengjl@longi.com"],
        ["迈瑞医疗", "大健康", "医疗器械", "上市公司", "10000+人", "广东", "已合作BI", "医疗设备全生命周期管理", "意向客户", "何总监", "hezj@mindray.com"],
        ["华润微电子", "大制造", "半导体", "央企", "5000+人", "江苏", "已合作FR", "代工WIP+质量FMEA", "重点跟进", "冯经理", "fengjl@crmicro.com"],
        ["万华化学集团", "大制造", "能源化工", "国有控股", "10000+人", "山东", "未合作", "化工HSE安全管理", "潜在客户", "杨主任", "yangzw@whchem.com"],
        ["京东方科技集团", "大制造", "半导体", "上市公司", "80000+人", "北京", "已合作FR+BI", "半导体生产数字化", "高意向", "曹总监", "caozj@boe.com.cn"],
        ["通威股份有限公司", "大制造", "光伏", "上市公司", "30000+人", "四川", "已合作FR", "光伏+农业双主业数字化", "意向客户", "许经理", "xujl@tongwei.com"],
    ]

    # 保存示例文件
    deals_df = pd.DataFrame(sample_deals, columns=[
        "客户名称", "行业", "细分行业", "公司性质", "公司规模", "区域",
        "产品线", "成交金额", "成交日期", "应用场景", "成功因素",
        "联系人", "联系邮箱", "合作历史"
    ])

    customers_df = pd.DataFrame(sample_customers, columns=[
        "客户名称", "行业", "细分行业", "公司性质", "公司规模", "区域",
        "合作历史", "JDY机会", "商务状态", "联系人", "联系邮箱"
    ])

    os.makedirs("sample_data", exist_ok=True)
    deals_df.to_excel("sample_data/历史JDY大单示例.xlsx", index=False)
    customers_df.to_excel("sample_data/潜力客户池示例.xlsx", index=False)

    return "sample_data/历史JDY大单示例.xlsx", "sample_data/潜力客户池示例.xlsx"


if __name__ == "__main__":
    f1, f2 = generate_sample_data()
    print(f"[OK] 示例数据已生成: {f1}, {f2}")
