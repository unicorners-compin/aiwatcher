# config.py - 实验室基础设施统一配置

# 1. 存储与网络 (MinIO)
# 遵循“先出现为准”：使用内网 IP 192.168.0.5
MINIO_ENDPOINT = "http://192.168.0.5:9000"
MINIO_ACCESS_KEY = "minioadmin"
MINIO_SECRET_KEY = "minioadmin123"
MINIO_SECURE = False  # 内网 HTTP 通常不启用安全传输
BUCKET_OBS = "obsidian"     # 原 MINIO_BUCKET
BUCKET_SIM = "labsim"       # 存放仿真结果和 meta.json
MINIO_PREFIX = "杂事通知/"
TODO_FILE_KEY = "杂事通知/todo.md"

# 2. AI 审计与分析大脑 (Ollama)
AI_SERVER_URL = "http://10.55.110.89:11434/api/chat"
AI_MODEL_NAME = "qwen2.5-coder:32b"  # 统一变量名
TEMPERATURE = 0.2
REQUEST_TIMEOUT = 300  # 审计逻辑复杂，建议设置较长超时

# 3. 协作与通知 (WPS Webhook)
WPS_WEBHOOK_URL = "https://365.kdocs.cn/woa/api/v1/webhook/send?key=8b91885b4df4ee4286240ecc2bf32f4c"

# 4. 代码管理 (Gitea)
GITEA_URL = "http://localhost:3000"
GITEA_TOKEN = "3aa96c88e2e86fd0412e670b19f1080ca5820158"
GITEA_OWNER = "compin"

# 5. 集群监控配置 (Paramiko)
SERVERS = [
    {"ip": "10.55.110.89", "user": "zyren", "pwd": "F1o2o3l4"},
    {"ip": "192.168.0.5",  "user": "zyren", "pwd": "F1o2o3l4"},
    {"ip": "192.168.0.2",  "user": "zyren", "pwd": "aA1@!+-="},
    {"ip": "192.168.0.12", "user": "zyren", "pwd": "F1o2o3l4"},
    {"ip": "192.168.0.50", "user": "zyren", "pwd": "F1o2o3l4"},
    {"ip": "192.168.0.55", "user": "zyren", "pwd": "F1o2o3l4"},
    {"ip": "192.168.0.52", "user": "zyren", "pwd": "F1o2o3l4"},
    {"ip": "192.168.0.53", "user": "zyren", "pwd": "F1o2o3l4"},
    {"ip": "192.168.0.54", "user": "zyren", "pwd": "F1o2o3l4"},
]

MONITOR_COMMANDS = {
    "cpu": "top -bn1 | grep 'Cpu(s)'",
    "mem": "free -m",
    "disk": "df -h /",
    "gpu": "nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader,nounits || echo 'No GPU'",
    "dpu": "lsmod | grep -i 'sdk' || echo 'No DPU module'"
}

# 6. 审计专用参数
AUDIT_DAYS = 7
MAX_README_LEN = 2000

# 7. 论文自动化 (Zotero)
ZOTERO_DB_PATH = '/home/zyren/zotero-docker/zotero_config/Zotero/zotero.sqlite'
BUCKET_ZOTERO_SOURCE = 'zotero'
BUCKET_ZOTERO_LIB = 'lib'