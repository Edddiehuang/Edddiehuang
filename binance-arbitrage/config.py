"""
币安套利机器人配置文件
"""

# API配置
API_KEY = "your_api_key_here"
API_SECRET = "your_api_secret_here"

# API端点
BASE_URL = "https://api.binance.com"
FUTURES_URL = "https://fapi.binance.com"

# 交易配置
LEVERAGE = 1  # 合约杠杆倍数
FUTURES_POSITION_RATIO = 0.98  # 合约仓位使用比例（98%）
ENTRY_PRICE_TOLERANCE = 0.0005  # 进场价格误差容忍度（0.05%）

# 风险控制
LOSS_THRESHOLD_40 = 0.40  # 40%亏损阈值（赎回理财）
LOSS_THRESHOLD_50 = 0.50  # 50%亏损阈值（全部平仓）

# 监控配置
MONITOR_INTERVAL = 60  # 监控间隔（秒）

# 日志配置
LOG_LEVEL = "INFO"
LOG_FILE = "arbitrage_bot.log"
