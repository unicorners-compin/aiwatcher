import sqlite3
import boto3
import re
import os
import shutil
import zipfile
import io
from botocore.exceptions import ClientError

# --- 配置信息 ---
DB_PATH = '/home/zyren/zotero-docker/zotero_config/Zotero/zotero.sqlite'
TEMP_DB = '/tmp/zotero_sync_copy.sqlite'

S3_ENDPOINT = 'http://192.168.0.5:9000' 
ACCESS_KEY = 'minioadmin' 
SECRET_KEY = 'minioadmin123' 

SOURCE_BUCKET = 'zotero'  # 存放原始 .zip 的桶
DEST_BUCKET = 'lib'       # 存放整理后 PDF 的目标桶

# 初始化 S3 客户端
s3 = boto3.client('s3', endpoint_url=S3_ENDPOINT,
                  aws_access_key_id=ACCESS_KEY,
                  aws_secret_access_key=SECRET_KEY)

def clean_name(text):
    """清理文件名中的非法字符"""
    if not text: return "Unknown"
    return re.sub(r'[\\/*?:"<>|]', '', text).strip().replace(' ', '_')

def get_collection_paths(cursor):
    """
    预处理：构建分类 ID 到完整路径的映射
    例如：{25: "Research/DeepLearning", 26: "Review"}
    """
    cursor.execute("SELECT collectionID, parentCollectionID, collectionName FROM collections")
    col_data = cursor.fetchall()
    
    names = {row[0]: row[2] for row in col_data}
    parents = {row[0]: row[1] for row in col_data}
    
    full_paths = {}
    for col_id in names:
        path_parts = []
        curr = col_id
        while curr is not None:
            path_parts.append(clean_name(names[curr]))
            curr = parents.get(curr)
        # 逆序并拼接：父分类/子分类
        full_paths[col_id] = "/".join(reversed(path_parts))
    return full_paths

def process_zotero_to_s3():
    # --- Step 1: 数据库安全拷贝 ---
    try:
        shutil.copy2(DB_PATH, TEMP_DB)
        print(">>> 数据库副本已创建，准备进行全量分析...")
    except Exception as e:
        print(f"❌ 无法拷贝数据库: {e}")
        return

    conn = sqlite3.connect(TEMP_DB)
    cursor = conn.cursor()

    try:
        # 1. 预构建分类路径映射
        collection_map = get_collection_paths(cursor)

        # 2. 获取所有 PDF 附件及其元数据（兼容无父条目的论文）
        # 我们这里不再在 SQL 里 JOIN collections，而是在 Python 逻辑里匹配
        query = """
        SELECT 
            IA.itemID,
            IA.parentItemID,
            A_Item.key,
            COALESCE(
                (SELECT V.value FROM itemDataValues V JOIN itemData D ON D.valueID = V.valueID JOIN fields F ON F.fieldID = D.fieldID 
                 WHERE D.itemID = IA.parentItemID AND F.fieldName = 'title' LIMIT 1),
                (SELECT V.value FROM itemDataValues V JOIN itemData D ON D.valueID = V.valueID JOIN fields F ON F.fieldID = D.fieldID 
                 WHERE D.itemID = IA.itemID AND F.fieldName = 'title' LIMIT 1),
                'Unknown_Title'
            ) AS title,
            COALESCE(
                (SELECT SUBSTR(V.value, 1, 4) FROM itemDataValues V JOIN itemData D ON D.valueID = V.valueID JOIN fields F ON F.fieldID = D.fieldID 
                 WHERE D.itemID = IA.parentItemID AND F.fieldName = 'date' LIMIT 1),
                (SELECT SUBSTR(V.value, 1, 4) FROM itemDataValues V JOIN itemData D ON D.valueID = V.valueID JOIN fields F ON F.fieldID = D.fieldID 
                 WHERE D.itemID = IA.itemID AND F.fieldName = 'date' LIMIT 1),
                '0000'
            ) AS year
        FROM itemAttachments AS IA
        JOIN items AS A_Item ON IA.itemID = A_Item.itemID
        WHERE IA.contentType = 'application/pdf' AND IA.path IS NOT NULL;
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        print(f">>> 扫描完成，准备处理 {len(rows)} 条 PDF 记录...")

        # --- Step 3: 循环处理 ---
        for item_id, parent_id, key, title, year in rows:
            # 确定该条目所属的所有分类路径
            # 如果是附件，优先查其父条目的分类；如果是独立条目，查其本身的分类
            target_id = parent_id if parent_id else item_id
            cursor.execute("SELECT collectionID FROM collectionItems WHERE itemID = ?", (target_id,))
            col_ids = cursor.fetchall()

            if not col_ids:
                paths = ["Uncategorized"]
            else:
                paths = [collection_map.get(c[0], "Unknown") for c in col_ids]

            # 清理元数据用于路径构建
            year_str = year if (year and year.isdigit()) else "NoDate"
            safe_title = clean_name(title)

            # 对该论文所属的每一个分类路径进行分发
            for folder_path in paths:
                dest_key = f"{folder_path}/{year_str}/{safe_title}.pdf"

                # 1. 增量检查
                try:
                    s3.head_object(Bucket=DEST_BUCKET, Key=dest_key)
                    continue 
                except ClientError:
                    pass

                # 2. 从源桶下载并上传
                source_zip_key = f"zotero/{key}.zip"
                try:
                    response = s3.get_object(Bucket=SOURCE_BUCKET, Key=source_zip_key)
                    with zipfile.ZipFile(io.BytesIO(response['Body'].read())) as z:
                        pdf_in_zip = next((f for f in z.namelist() if f.lower().endswith('.pdf')), None)
                        if pdf_in_zip:
                            with z.open(pdf_in_zip) as pdf_content:
                                s3.put_object(
                                    Bucket=DEST_BUCKET,
                                    Key=dest_key,
                                    Body=pdf_content.read(),
                                    ContentType='application/pdf'
                                )
                            print(f"✅ 归档成功: {dest_key}")
                except s3.exceptions.NoSuchKey:
                    # 忽略尚未同步完成的 Zip 文件
                    pass
                except Exception as e:
                    print(f"❌ 处理 {key} 到 {folder_path} 时出错: {e}")

    finally:
        conn.close()
        if os.path.exists(TEMP_DB): os.remove(TEMP_DB)
        print(">>> 处理结束，临时数据库已清理。")

if __name__ == "__main__":
    process_zotero_to_s3()