"""
JDY 智能营销 Agent - Flask 主应用
自动读取 D:\AI开发&学习\JDY业务\JDY客户推荐\全量客户信息.xlsx
"""
import os
import json
import sqlite3
from flask import Flask, render_template, request, jsonify, send_file, redirect
from werkzeug.utils import secure_filename

from database import init_db, get_db
from auto_import import auto_import_all
from recommend_engine import RecommendEngine
from case_card_generator import CaseCardGenerator
from deal_strategy import DealStrategyAnalyzer
from email_sender import send_case_card_email, send_case_card_email_with_image, DEFAULT_CUSTOMER_EMAIL

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = "uploads"
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

# 初始化数据库
init_db()

# 启动时自动导入全量客户数据
print("[INFO] 正在自动导入全量客户数据...")
auto_import_all()
print("[INFO] 自动导入完成，系统就绪")


@app.route("/")
def index():
    """首页"""
    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT COUNT(*) as cnt FROM big_deals")
    deal_count = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM potential_customers")
    customer_count = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM recommendations")
    rec_count = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM case_cards")
    card_count = cursor.fetchone()["cnt"]

    # 大单二级行业分布
    cursor.execute("SELECT sub_industry, COUNT(*) as cnt FROM big_deals WHERE sub_industry != '' AND sub_industry IS NOT NULL GROUP BY sub_industry ORDER BY cnt DESC")
    deal_industries = [dict(row) for row in cursor.fetchall()]

    # 大单客户明细
    cursor.execute("""
        SELECT id, customer_name, industry, sub_industry, company_scale, region, 
               deal_amount, use_case, success_factors
        FROM big_deals
        ORDER BY deal_amount DESC
    """)
    deals = [dict(row) for row in cursor.fetchall()]

    # 辐射潜在客户明细（如果推荐表为空则自动生成）
    cursor.execute("SELECT COUNT(*) as cnt FROM recommendations")
    rec_db_count = cursor.fetchone()["cnt"]
    if rec_db_count == 0:
        engine = RecommendEngine()
        generated = engine.generate_recommendations(top_n=50)
        engine.save_recommendations(generated)

    cursor.execute("""
        SELECT 
            r.id,
            r.match_score,
            r.match_reason,
            pc.id as customer_id,
            pc.customer_name,
            pc.sub_industry,
            pc.region,
            pc.cooperation_history,
            pc.company_type,
            pc.jdy_marketing_count,
            pc.contact_person,
            bd.customer_name as source_deal_customer,
            bd.deal_amount as source_deal_amount,
            bd.use_case as source_use_case
        FROM recommendations r
        JOIN potential_customers pc ON r.target_customer_id = pc.id
        JOIN big_deals bd ON r.source_deal_id = bd.id
        ORDER BY r.match_score DESC
        LIMIT 50
    """)
    radiation_customers = [dict(row) for row in cursor.fetchall()]

    return render_template("index.html",
                         deal_count=deal_count,
                         customer_count=customer_count,
                         rec_count=rec_count,
                         card_count=card_count,
                         deal_industries=deal_industries,
                         deals=deals,
                         radiation_customers=radiation_customers)


@app.route("/recommendations")
def recommendations():
    """推荐列表页面"""
    engine = RecommendEngine()

    recs = engine.get_recommendations_from_db()
    if not recs:
        recs = engine.generate_recommendations(top_n=50)
        engine.save_recommendations(recs)
        recs = engine.get_recommendations_from_db()

    return render_template("recommendations.html", recommendations=recs)


@app.route("/api/refresh-recommendations", methods=["POST"])
def refresh_recommendations():
    """刷新推荐"""
    engine = RecommendEngine()
    recs = engine.generate_recommendations(top_n=50)
    engine.save_recommendations(recs)
    return jsonify({"success": True, "count": len(recs)})


@app.route("/select-cases/<int:rec_id>")
def select_cases(rec_id):
    """案例选择页面：从Knowhow检索同行业案例，供用户勾选"""
    db = get_db()
    cursor = db.cursor()

    cursor.execute("""
        SELECT r.*, pc.*, bd.customer_name as source_customer, bd.deal_amount, bd.use_case, bd.success_factors
        FROM recommendations r
        JOIN potential_customers pc ON r.target_customer_id = pc.id
        JOIN big_deals bd ON r.source_deal_id = bd.id
        WHERE r.id = ?
    """, (rec_id,))
    rec = cursor.fetchone()

    if not rec:
        return "推荐记录不存在", 404

    rec = dict(rec)

    generator = CaseCardGenerator()
    raw_chunks = generator.search_related_cases(
        rec.get("industry", ""),
        rec.get("sub_industry", ""),
        rec.get("use_case", ""),
        top_k=20
    )

    # 按 doc_id 去重，保留 score 最高的
    seen = {}
    for chunk in raw_chunks:
        doc_id = chunk.get("doc_id")
        if not doc_id:
            continue
        if doc_id not in seen or chunk.get("score", 0) > seen[doc_id].get("score", 0):
            seen[doc_id] = chunk

    chunks = sorted(seen.values(), key=lambda x: x.get("score", 0), reverse=True)

    return render_template("select_cases.html", rec=rec, chunks=chunks)


@app.route("/api/generate-case-card", methods=["POST"])
def api_generate_case_card():
    """根据用户选择的案例生成卡片"""
    data = request.json or {}
    rec_id = data.get("rec_id")
    selected_doc_ids = data.get("selected_doc_ids", [])

    if not rec_id or selected_doc_ids is None:
        return jsonify({"success": False, "error": "参数不完整，请选择至少一个案例"}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("""
        SELECT r.*, pc.*, bd.customer_name as source_customer, bd.deal_amount, bd.use_case, bd.success_factors
        FROM recommendations r
        JOIN potential_customers pc ON r.target_customer_id = pc.id
        JOIN big_deals bd ON r.source_deal_id = bd.id
        WHERE r.id = ?
    """, (rec_id,))
    rec = cursor.fetchone()

    if not rec:
        return jsonify({"success": False, "error": "推荐记录不存在"}), 404

    rec = dict(rec)

    generator = CaseCardGenerator()
    all_chunks = generator.search_related_cases(
        rec.get("industry", ""),
        rec.get("sub_industry", ""),
        rec.get("use_case", ""),
        top_k=50
    )

    if selected_doc_ids:
        selected_chunks = [c for c in all_chunks if c.get("doc_id") in selected_doc_ids]
        if not selected_chunks:
            return jsonify({"success": False, "error": "未找到选中的案例"}), 400
    else:
        # 未选择案例时，取匹配度最高的前5个生成通用卡片
        selected_chunks = all_chunks[:5]

    html, token = generator.generate_card_html(rec, selected_chunks)
    doc_ids = [c.get("doc_id") for c in selected_chunks]

    # 删除该推荐记录下的旧卡片（避免重复累积）
    cursor.execute("DELETE FROM case_cards WHERE recommendation_id = ?", (rec_id,))
    db.commit()

    card_id = generator.save_case_card(
        recommendation_id=rec_id,
        title=f"JDY标杆案例推荐 - {rec['customer_name']}",
        content_html=html,
        related_docs=doc_ids,
        tracking_token=token
    )

    return jsonify({
        "success": True,
        "card_id": card_id,
        "redirect_url": f"/case-card/{rec_id}"
    })


@app.route("/api/deal-strategy/<int:customer_id>")
def api_deal_strategy(customer_id):
    """获取客户打单攻略分析（基于网络搜索）"""
    db = get_db()
    cursor = db.cursor()

    cursor.execute("""
        SELECT customer_name, industry, sub_industry, region, company_type
        FROM potential_customers
        WHERE id = ?
    """, (customer_id,))
    row = cursor.fetchone()

    if not row:
        return jsonify({"success": False, "error": "客户不存在"}), 404

    customer = dict(row)

    try:
        analyzer = DealStrategyAnalyzer()
        result = analyzer.analyze(
            customer_name=customer["customer_name"],
            industry=customer["industry"],
            sub_industry=customer["sub_industry"],
            region=customer["region"],
            company_type=customer["company_type"],
        )
        return jsonify({"success": True, "data": result})
    except Exception as e:
        print(f"[ERROR] 打单攻略分析失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/case-card/<int:rec_id>")
def case_card(rec_id):
    """生成/查看案例卡片页面"""
    db = get_db()
    cursor = db.cursor()

    cursor.execute("""
        SELECT r.*, pc.*, bd.customer_name as source_customer, bd.deal_amount, bd.use_case, bd.success_factors
        FROM recommendations r
        JOIN potential_customers pc ON r.target_customer_id = pc.id
        JOIN big_deals bd ON r.source_deal_id = bd.id
        WHERE r.id = ?
    """, (rec_id,))
    rec = cursor.fetchone()

    if not rec:
        return "推荐记录不存在", 404

    rec = dict(rec)

    cursor.execute("SELECT * FROM case_cards WHERE recommendation_id = ?", (rec_id,))
    existing = cursor.fetchone()

    if existing:
        card = dict(existing)
        return render_template("case_card.html",
                             rec=rec,
                             card=card,
                             content_html=card["content_html"])

    # 无已有卡片时，自动搜索生成（兼容旧逻辑）
    generator = CaseCardGenerator()
    chunks = generator.search_related_cases(
        rec.get("industry", ""),
        rec.get("sub_industry", ""),
        rec.get("use_case", ""),
        top_k=5
    )

    html, token = generator.generate_card_html(rec, chunks)
    doc_ids = [c.get("doc_id") for c in chunks]

    card_id = generator.save_case_card(
        recommendation_id=rec_id,
        title=f"JDY标杆案例推荐 - {rec['customer_name']}",
        content_html=html,
        related_docs=doc_ids,
        tracking_token=token
    )

    return render_template("case_card.html",
                         rec=rec,
                         card={"id": card_id, "tracking_token": token},
                         content_html=html)


@app.route("/api/case-card/<int:card_id>", methods=["GET", "POST"])
def api_case_card(card_id):
    """案例卡片 API"""
    db = get_db()
    cursor = db.cursor()

    if request.method == "GET":
        cursor.execute("SELECT * FROM case_cards WHERE id = ?", (card_id,))
        row = cursor.fetchone()
        if row:
            return jsonify({"success": True, "data": dict(row)})
        return jsonify({"success": False, "error": "卡片不存在"})

    elif request.method == "POST":
        data = request.json
        content_html = data.get("content_html", "")

        cursor.execute("""
            UPDATE case_cards SET content_html = ? WHERE id = ?
        """, (content_html, card_id))
        db.commit()
        return jsonify({"success": True})


@app.route("/api/send-case-card/<int:card_id>", methods=["POST"])
def api_send_case_card(card_id):
    """发送案例卡片图片给客户邮箱"""
    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT * FROM case_cards WHERE id = ?", (card_id,))
    row = cursor.fetchone()
    if not row:
        return jsonify({"success": False, "message": "卡片不存在"}), 404

    card = dict(row)

    # 获取表单数据
    to_email = request.form.get("to_email", DEFAULT_CUSTOMER_EMAIL).strip()
    subject = request.form.get("subject", "【帆软简道云】案例推荐").strip()
    image_file = request.files.get("image")

    if not image_file:
        return jsonify({"success": False, "message": "未收到图片文件"}), 400

    # 保存图片
    from datetime import datetime
    filename = f"case_card_{card_id}_{int(datetime.now().timestamp())}.png"
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    image_file.save(filepath)

    # 调用邮件发送模块（支持 SMTP 或本地保存降级）
    result = send_case_card_email_with_image(
        card_id=card_id,
        image_path=filepath,
        to_email=to_email,
        subject=subject,
        customer_name=card.get("title", "")
    )

    return jsonify(result)


@app.route("/download-case-card/<int:card_id>")
def download_case_card(card_id):
    """下载案例卡片 HTML"""
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM case_cards WHERE id = ?", (card_id,))
    row = cursor.fetchone()

    if not row:
        return "卡片不存在", 404

    card = dict(row)

    cursor.execute("""
        INSERT INTO tracking_events (event_type, case_card_id, created_at)
        VALUES (?, ?, datetime('now'))
    """, ("download", card_id))

    cursor.execute("""
        UPDATE case_cards SET download_count = download_count + 1 WHERE id = ?
    """, (card_id,))
    db.commit()

    filename = f"case_card_{card_id}.html"
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(card["content_html"])

    return send_file(filepath, as_attachment=True, download_name=filename)


@app.route("/tracking")
def tracking_dashboard():
    """追踪仪表盘"""
    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT COUNT(*) as cnt FROM tracking_events WHERE event_type = 'download'")
    download_count = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM tracking_events WHERE event_type = 'view'")
    view_count = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM tracking_events WHERE event_type = 'send'")
    send_count = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM tracking_events WHERE event_type = 'click_website'")
    click_count = cursor.fetchone()["cnt"]

    cursor.execute("""
        SELECT te.*, cc.title, pc.customer_name
        FROM tracking_events te
        LEFT JOIN case_cards cc ON te.case_card_id = cc.id
        LEFT JOIN potential_customers pc ON te.customer_id = pc.id
        ORDER BY te.created_at DESC
        LIMIT 50
    """)
    events = [dict(row) for row in cursor.fetchall()]

    return render_template("tracking.html",
                         download_count=download_count,
                         view_count=view_count,
                         send_count=send_count,
                         click_count=click_count,
                         events=events)


@app.route("/track/<token>")
def track_click(token):
    """追踪官网点击"""
    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT * FROM case_cards WHERE tracking_token = ?", (token,))
    card = cursor.fetchone()

    if card:
        cursor.execute("""
            INSERT INTO tracking_events (event_type, case_card_id, ip_address, created_at)
            VALUES (?, ?, ?, datetime('now'))
        """, ("click_website", card["id"], request.remote_addr))
        db.commit()

    return redirect("https://www.jiandaoyun.com/")


if __name__ == "__main__":
    # use_reloader=False 解决 Windows 下刷新/重启时旧进程不退出、端口占用的问题
    app.run(debug=True, use_reloader=False, host="0.0.0.0", port=5000)
