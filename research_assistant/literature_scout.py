# research_assistant/literature_scout.py
import feedparser
from datetime import datetime, timedelta
import markdown
import config
from common import utils
import io
from minio import Minio

# Configuration for the scout
KEYWORDS = ["Spiking Neural Network", "SRv6", "DPU", "RDMA", "B-spline","emergency network","in network computing","programmable data plane","BNN","llm"] # Keywords to search for in papers
ARXIV_CATEGORIES = ["cs.AI", "cs.NI", "cs.AR", "cs.PL", "cs.DC"]
DAYS_TO_SCAN = 2 # Scan for papers published in the last 2 days

def upload_to_minio(content, filename):
    """上传报告到 MinIO"""
    try:
        endpoint = config.MINIO_ENDPOINT.replace("http://", "").replace("https://", "").rstrip("/")
        client = Minio(
            endpoint,
            access_key=config.MINIO_ACCESS_KEY,
            secret_key=config.MINIO_SECRET_KEY,
            secure=config.MINIO_SECURE
        )
        data = content.encode('utf-8')
        client.put_object(
            config.BUCKET_REPORT, 
            f"literature/{filename}", 
            io.BytesIO(data), 
            len(data), 
            content_type='text/html; charset=utf-8'
        )
        print(f"✅ Report uploaded to MinIO: {config.BUCKET_REPORT}/literature/{filename}")
    except Exception as e:
        print(f"❌ Failed to upload to MinIO: {e}")

def search_arxiv():
    """Searches arXiv for recent papers matching the keywords and categories."""
    base_url = 'http://export.arxiv.org/api/query?'
    
    # Construct the search query
    # Search for any of the keywords in title (ti) or abstract (abs)
    search_query = "+OR+".join([f'(ti:%22{kw.replace(" ", "+")}%22+OR+abs:%22{kw.replace(" ", "+")}%22)' for kw in KEYWORDS])
    
    # Search within specific categories
    cat_query = "+OR+".join([f'cat:{cat}' for cat in ARXIV_CATEGORIES])
    
    full_query = f'search_query=({search_query})+AND+({cat_query})&sortBy=submittedDate&sortOrder=descending&max_results=50'
    
    url = base_url + full_query
    print(f"Querying arXiv with URL: {url}")
    
    feed = feedparser.parse(url)
    
    recent_papers = []
    scan_since = datetime.utcnow() - timedelta(days=DAYS_TO_SCAN)
    
    for entry in feed.entries:
        published_date = datetime.strptime(entry.published, '%Y-%m-%dT%H:%M:%SZ')
        if published_date >= scan_since:
            paper = {
                'title': entry.title,
                'summary': entry.summary,
                'link': entry.link,
                'authors': [author.name for author in entry.authors]
            }
            recent_papers.append(paper)
            
    print(f"Found {len(recent_papers)} recent papers matching criteria.")
    return recent_papers

def analyze_and_summarize(paper):
    """Uses AI to analyze a paper's abstract and generate a summary with a relevance score."""
    content_to_analyze = f"Title: {paper['title']}\\n\\nAbstract: {paper['summary']}"
    
    prompt = f"""
    你是一名资深的科研员，正在评估一篇新发表的论文。请根据以下标题和摘要，用中文回答以下问题：

    1.  **关联度评分**: 请根据这篇论文与我们团队关键词（{', '.join(KEYWORDS)}）的匹配程度，给出一个 0-10 的分数（10分代表核心相关，0分代表完全无关）。
    2.  **核心创新点**: 这篇论文最关键的技术或思想创新是什么？
    3.  **快速总结**: 请用三句简短的话总结这篇论文的核心内容。

    **重要：请务必在回复的第一行严格按照以下格式输出评分：**
    【评分】: <分数>

    论文信息:
    {content_to_analyze}
    """
    
    return utils.call_ai_model(prompt)

def generate_html_report(summaries):
    """Generates an HTML report from the list of summaries."""
    if not summaries:
        return "<h1>今日无高关联度论文</h1><p>未发现与团队研究方向高度相关的新论文。</p>"
        
    html = "<h1>科研前沿情报简报</h1>"
    for summary_info in summaries:
        paper = summary_info['paper']
        ai_summary = summary_info['summary']
        score = summary_info.get('score', 0)
        
        # Convert the markdown-like AI summary to HTML
        ai_summary_html = markdown.markdown(ai_summary)
        
        html += f"""
        <hr>
        <h2>{paper['title']} <span style="color:red; font-size:0.8em;">(AI评分: {score})</span></h2>
        <p><strong>作者:</strong> {', '.join(paper['authors'])}</p>
        <p><strong>链接:</strong> <a href="{paper['link']}">{paper['link']}</a></p>
        <h3>AI 洞察与总结:</h3>
        {ai_summary_html}
        """
    return html

def run_literature_scout():
    """Main function to run the literature scout."""
    papers = search_arxiv()
    scored_papers = []
    
    print(f"Starting analysis of {len(papers)} papers...")

    for paper in papers:
        print(f"Analyzing paper: {paper['title']}")
        ai_result = analyze_and_summarize(paper)
        
        if ai_result:
            # 尝试提取分数
            score = 0
            try:
                # 查找第一行或前几行包含 【评分】: 的内容
                import re
                match = re.search(r"【评分】\s*[:：]\s*(\d+(\.\d+)?)", ai_result)
                if match:
                    score = float(match.group(1))
            except Exception as e:
                print(f"Failed to parse score: {e}")
            
            # 只有分数大于等于 6 分的才考虑保留
            if score >= 6.0:
                scored_papers.append({
                    'paper': paper,
                    'summary': ai_result,
                    'score': score
                })
    
    # 按分数从高到低排序
    scored_papers.sort(key=lambda x: x['score'], reverse=True)
    
    # 只取前 10 篇
    top_papers = scored_papers[:10]
    
    if top_papers:
        print(f"Found {len(top_papers)} high-relevance papers (Top 10). Generating report...")
        report_html = generate_html_report(top_papers)
        
        # Save to MinIO
        filename = f"Literature-Report-{datetime.now().strftime('%Y-%m-%d')}.html"
        upload_to_minio(report_html, filename)

        subject = f"科研前沿情报 ({datetime.now().strftime('%Y-%m-%d')}) - 精选 Top {len(top_papers)} 论文"
        utils.send_email(subject, report_html)
    else:
        print("No high-relevance papers found to report.")

if __name__ == "__main__":
    run_literature_scout()
