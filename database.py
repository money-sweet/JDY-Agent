"""
SQLite 数据库连接和初始化
"""
import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "jdy_agent.db")


def get_db():
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """初始化数据库表结构"""
    conn = get_db()
    cursor = conn.cursor()

    # 历史大单表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS big_deals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL,
        industry TEXT,
        sub_industry TEXT,
        company_type TEXT,
        company_scale TEXT,
        region TEXT,
        product_line TEXT,
        deal_amount REAL,
        deal_date TEXT,
        use_case TEXT,
        success_factors TEXT,
        contact_person TEXT,
        contact_email TEXT,
        cooperation_history TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 潜力客户表（待推荐的目标客户池）
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS potential_customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL,
        industry TEXT,
        sub_industry TEXT,
        company_type TEXT,
        company_scale TEXT,
        region TEXT,
        cooperation_history TEXT,
        jdy_opportunity TEXT,
        business_status TEXT,
        contact_person TEXT,
        contact_email TEXT,
        total_contract REAL DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 兼容性：为旧表添加 total_contract 列
    try:
        cursor.execute("ALTER TABLE potential_customers ADD COLUMN total_contract REAL DEFAULT 0")
    except sqlite3.OperationalError:
        pass  # 列已存在

    # 兼容性：为旧表添加 jdy_marketing_count 列
    try:
        cursor.execute("ALTER TABLE potential_customers ADD COLUMN jdy_marketing_count INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass  # 列已存在

    # 推荐记录表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS recommendations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_deal_id INTEGER,
        target_customer_id INTEGER,
        match_score REAL,
        match_reason TEXT,
        status TEXT DEFAULT 'pending',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (source_deal_id) REFERENCES big_deals(id),
        FOREIGN KEY (target_customer_id) REFERENCES potential_customers(id)
    )
    """)

    # 案例卡片表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS case_cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        recommendation_id INTEGER,
        title TEXT,
        content_html TEXT,
        related_docs TEXT,
        download_count INTEGER DEFAULT 0,
        tracking_token TEXT UNIQUE,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (recommendation_id) REFERENCES recommendations(id)
    )
    """)

    # 追踪事件表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tracking_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT,
        case_card_id INTEGER,
        customer_id INTEGER,
        ip_address TEXT,
        user_agent TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 邮件发送记录表
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS email_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        case_card_id INTEGER,
        to_email TEXT,
        subject TEXT,
        success INTEGER DEFAULT 0,
        message TEXT,
        saved_path TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (case_card_id) REFERENCES case_cards(id)
    )
    """)

    conn.commit()
    conn.close()
    print("[OK] 数据库初始化完成")


if __name__ == "__main__":
    init_db()
