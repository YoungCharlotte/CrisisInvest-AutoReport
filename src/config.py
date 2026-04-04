import os
from dotenv import load_dotenv

load_dotenv()

# 代理配置（Clash 默认端口）
PROXY_URL = os.getenv("PROXY_URL", "http://127.0.0.1:7890")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
COINGECKO_API_KEY = os.getenv("COINGECKO_API_KEY")
THE_GRAPH_API_KEY = os.getenv("THE_GRAPH_API_KEY")
DUNE_API_KEY = os.getenv("DUNE_API_KEY")

# 模型配置
ANALYSIS_MODEL = "claude-opus-4-6"
FAST_MODEL = "claude-haiku-4-5"

# 缓存 TTL（秒）
CACHE_TTL = {
    "coingecko_price": 300,       # 5分钟
    "coingecko_history": 3600,    # 1小时
    "coingecko_fdv": 3600,
    "coingecko_list": 86400,      # 24小时
    "defillama_tvl": 3600,        # 1小时
    "defillama_fees": 3600,
    "defillama_protocols": 3600,
    "thegraph": 86400,            # 24小时
    "snapshot": 21600,            # 6小时
    "github": 86400,              # 24小时
    "dune": 86400,                # 24小时
}

# 项目目录
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(PROJECT_ROOT, "data", "cache")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")
CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
MAPPINGS_FILE = os.path.join(CONFIG_DIR, "project_mappings.json")

# 确保目录存在
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(REPORTS_DIR, exist_ok=True)
os.makedirs(CONFIG_DIR, exist_ok=True)
