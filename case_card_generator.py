"""
案例卡片生成器
结合 Knowhow 知识库，生成营销案例卡片
"""
import uuid
import json
from database import get_db

# 复用已有的 KnowhowClient
import sys
sys.path.insert(0, r"D:\AI开发&学习")
from knowhow_client import KnowhowClient, RetrievalModel, MetadataFilter


class CaseCardGenerator:
    """案例卡片生成器"""

    def __init__(self):
        self.knowhow = KnowhowClient(
            api_key="frg_PWo94DnefT7_EiaBTF6waWap4TkY6JqvFUzFaO09ys32A-RDkessKQ"
        )

    def search_related_cases(self, industry, sub_industry, use_case, top_k=5):
        """检索 Knowhow 中与目标行业最相关的案例

        策略：先尝试带行业 filter，如果无结果则逐步降级 fallback
        """
        query = f"{industry} {sub_industry} JDY 简道云 客户案例 数字化转型"

        # 基础 filter：必须包含 JDY
        base_filters = [MetadataFilter("products", ["JDY"], "containsAny")]

        # 尝试1：完整 filter（industry + tags + products）
        filters = list(base_filters)
        if industry:
            filters.append(MetadataFilter("industry", [industry], "containsAny"))
        if sub_industry:
            # sub_industry 可能是逗号分隔的多值，拆分成列表
            sub_parts = [s.strip() for s in str(sub_industry).split(",") if s.strip()]
            if sub_parts:
                filters.append(MetadataFilter("tags", sub_parts, "containsAny"))

        try:
            result = self.knowhow.retrieve(
                query=query,
                retrieval_model=RetrievalModel(
                    business_domain="project",
                    datasets="both",
                    rerank_enable=True,
                    top_k=top_k,
                    vector_weight=0.7,
                    rerank_blend_weight=0.3
                ),
                metadata_filters=filters
            )
            chunks = result.get("chunks", [])

            # 尝试2：如果行业 filter 导致 0 结果，fallback 到只按 products 检索
            if not chunks:
                result = self.knowhow.retrieve(
                    query=query,
                    retrieval_model=RetrievalModel(
                        business_domain="project",
                        datasets="both",
                        rerank_enable=True,
                        top_k=top_k,
                        vector_weight=0.7,
                        rerank_blend_weight=0.3
                    ),
                    metadata_filters=base_filters
                )
                chunks = result.get("chunks", [])

            return chunks
        except Exception as e:
            print(f"Knowhow 检索失败: {e}")
            return []

    def generate_card_html(self, recommendation, related_chunks):
        """生成案例卡片 HTML"""
        customer_name = recommendation.get("customer_name", "")
        industry = recommendation.get("industry", "")
        sub_industry = recommendation.get("sub_industry", "")
        source_customer = recommendation.get("source_customer", "")
        source_amount = recommendation.get("deal_amount", 0)
        source_use_case = recommendation.get("use_case", "")
        source_success = recommendation.get("success_factors", "")
        match_score = recommendation.get("match_score", 0)
        match_reasons = recommendation.get("match_reason", "").split("; ")

        # 构建相关案例内容（展示用户选择的所有案例）
        case_sections = []
        for i, chunk in enumerate(related_chunks, 1):
            title = chunk.get("title", f"案例 {i}")
            content = chunk.get("content", "")
            summary = chunk.get("summary", "")
            meta = chunk.get("metadata", {})
            link = meta.get("link", "")
            case_customer = meta.get("customer", "")

            display_text = summary if summary else content
            if display_text:
                display_text = display_text.replace("\n", "<br>").strip()[:400]

            case_sections.append(f"""
            <div class="case-item" style="margin-bottom:20px; padding:15px; background:#f8fafc; border-radius:8px; border-left:4px solid #3b82f6;">
                <h4 style="color:#1e40af; margin:0 0 8px 0;">{i}. {title}</h4>
                <p style="color:#475569; font-size:14px; line-height:1.6; margin:0;">
                    {display_text}{'...' if len(display_text) >= 400 else ''}
                </p>
                {f'<p style="margin:8px 0 0 0; font-size:12px; color:#64748b;">客户: {case_customer}</p>' if case_customer else ''}
                {f'<p style="margin:4px 0 0 0; font-size:12px;"><a href="{link}" target="_blank" style="color:#3b82f6;">查看详情 →</a></p>' if link else ''}
            </div>
            """)

        cases_html = "\n".join(case_sections) if case_sections else "<p style='color:#94a3b8;'>暂无相关案例</p>"

        # 生成追踪token
        tracking_token = str(uuid.uuid4())[:8]

        # 构建完整HTML
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>JDY标杆案例推荐 - {customer_name}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif; line-height: 1.6; color: #1e293b; max-width: 800px; margin: 0 auto; padding: 20px; background: #f1f5f9; }}
        .card {{ background: white; border-radius: 16px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1); overflow: hidden; }}
        .header {{ background: linear-gradient(135deg, #1e40af 0%, #3b82f6 100%); color: white; padding: 30px; }}
        .header h1 {{ margin: 0 0 8px 0; font-size: 24px; }}
        .header p {{ margin: 0; opacity: 0.9; font-size: 14px; }}
        .content {{ padding: 30px; }}
        .section {{ margin-bottom: 28px; }}
        .section h2 {{ color: #1e40af; font-size: 18px; margin: 0 0 12px 0; padding-bottom: 8px; border-bottom: 2px solid #e2e8f0; }}
        .section p {{ margin: 0 0 8px 0; color: #475569; }}
        .tag {{ display: inline-block; padding: 4px 12px; background: #dbeafe; color: #1e40af; border-radius: 20px; font-size: 12px; margin-right: 8px; margin-bottom: 8px; }}
        .highlight-box {{ background: linear-gradient(135deg, #fef3c7 0%, #fde68a 100%); padding: 20px; border-radius: 12px; margin: 16px 0; }}
        .highlight-box h3 {{ margin: 0 0 8px 0; color: #92400e; font-size: 16px; }}
        .cta {{ text-align: center; padding: 30px; background: #f8fafc; }}
        .cta-button {{ display: inline-block; padding: 14px 32px; background: linear-gradient(135deg, #1e40af 0%, #3b82f6 100%); color: white; text-decoration: none; border-radius: 8px; font-weight: 600; font-size: 16px; }}
        .footer {{ text-align: center; padding: 20px; color: #94a3b8; font-size: 12px; }}
        .score-badge {{ display: inline-block; padding: 6px 16px; background: #10b981; color: white; border-radius: 20px; font-weight: 700; font-size: 14px; }}
        .reason-list {{ list-style: none; padding: 0; margin: 0; }}
        .reason-list li {{ padding: 6px 0; color: #475569; font-size: 14px; }}
        .reason-list li::before {{ content: "✓ "; color: #10b981; font-weight: bold; }}
    </style>
</head>
<body>
    <div class="card">
        <div class="header">
            <h1>🎯 {customer_name} 专属案例推荐</h1>
            <p>基于帆软 {source_customer} 等标杆客户，为您精选同行业数字化转型方案</p>
            <div style="margin-top:12px;">
                <span class="score-badge">推荐指数 {match_score}/10</span>
            </div>
        </div>

        <div class="content">
            <div class="section">
                <h2>📊 客户画像匹配</h2>
                <div style="margin-bottom:12px;">
                    <span class="tag">{industry}</span>
                    <span class="tag">{sub_industry}</span>
                    <span class="tag">{recommendation.get('company_scale','')}</span>
                    <span class="tag">{recommendation.get('company_type','')}</span>
                </div>
                <ul class="reason-list">
                    {''.join([f'<li>{r}</li>' for r in match_reasons if r])}
                </ul>
            </div>

            <div class="section">
                <h2>🏆 标杆案例参考</h2>
                <div class="highlight-box">
                    <h3>参考客户：{source_customer}</h3>
                    <p><strong>成交金额：</strong>¥{source_amount:,.0f}</p>
                    <p><strong>应用场景：</strong>{source_use_case}</p>
                    <p><strong>核心成效：</strong>{source_success}</p>
                </div>
            </div>

            <div class="section">
                <h2>📚 更多同行业案例</h2>
                {cases_html}
            </div>

            <div class="section">
                <h2>💡 简道云（JDY）能为您做什么？</h2>
                <p>简道云是帆软旗下零代码应用搭建平台，助力企业快速实现：</p>
                <ul style="color:#475569; padding-left:20px;">
                    <li><strong>生产管理：</strong>工单管理、扫码报工、进度监控、MES补点</li>
                    <li><strong>质量管理：</strong>检验任务化、不良品处理、客诉追溯</li>
                    <li><strong>设备管理：</strong>扫码点检、报修保养、配件全生命周期</li>
                    <li><strong>供应链协同：</strong>供应商准入、采购寻源、订单协同、财务对账</li>
                    <li><strong>人事行政：</strong>核心人事、招聘绩效、考勤薪酬、资产管理</li>
                </ul>
            </div>
        </div>

        <div class="cta">
            <a href="https://www.jiandaoyun.com/?source=agent&utm_token={tracking_token}" class="cta-button" target="_blank">
                了解简道云 →
            </a>
            <p style="margin-top:12px; color:#64748b; font-size:13px;">
                已有 30,000+ 家企业使用简道云实现数字化转型
            </p>
        </div>

        <div class="footer">
            <p>本案例由帆软智能营销系统生成 | 如需更多行业方案，请联系您的专属顾问</p>
            <p style="margin-top:4px;">帆软软件有限公司 | www.fanruan.com</p>
        </div>
    </div>
</body>
</html>"""

        return html, tracking_token

    def save_case_card(self, recommendation_id, title, content_html, related_docs, tracking_token):
        """保存案例卡片到数据库"""
        db = get_db()
        cursor = db.cursor()
        cursor.execute("""
            INSERT INTO case_cards (recommendation_id, title, content_html, related_docs, tracking_token)
            VALUES (?, ?, ?, ?, ?)
        """, (recommendation_id, title, content_html, json.dumps(related_docs), tracking_token))
        db.commit()
        return cursor.lastrowid

    def get_case_card(self, card_id):
        """获取案例卡片"""
        db = get_db()
        cursor = db.cursor()
        cursor.execute("SELECT * FROM case_cards WHERE id = ?", (card_id,))
        row = cursor.fetchone()
        return dict(row) if row else None
