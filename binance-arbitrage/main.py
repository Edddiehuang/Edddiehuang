"""
币安套利机器人主程序
支持全自动、手动指令模式
"""

import sys
import logging
import threading
import signal
from typing import Optional
from binance_client import BinanceClient
from calculator import ProfitCalculator
from trading_bot import TradingBot
from monitor import PositionMonitor, ProfitMonitor
import config

# 配置日志
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(config.LOG_FILE),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)


class ArbitrageApp:
    """套利应用主类"""

    def __init__(self):
        self.client = None
        self.calculator = None
        self.bot = None
        self.monitor = None
        self.profit_monitor = None
        self.monitor_thread = None
        self.is_running = False

    def initialize(self, api_key: str, api_secret: str):
        """初始化组件"""
        logger.info("初始化币安套利机器人...")
        self.client = BinanceClient(api_key, api_secret)
        self.calculator = ProfitCalculator()
        self.bot = TradingBot(self.client, self.calculator)
        self.monitor = PositionMonitor(self.bot)
        self.profit_monitor = ProfitMonitor(self.bot)
        logger.info("✓ 初始化完成")

    def run_auto_mode(self):
        """全自动模式"""
        logger.info("========== 全自动模式 ==========")

        try:
            # 选择最佳产品
            product = self.bot.select_best_product()
            if not product:
                logger.error("未找到合适的产品")
                return

            asset = product['asset']
            symbol = f"{asset}USDT"

            # 获取现货账户余额
            spot_balance = self.client.get_spot_balance('USDT')
            logger.info(f"现货账户余额: {spot_balance} USDT")

            if spot_balance < 10:
                logger.error("现货账户余额不足10 USDT")
                return

            # 执行套利流程
            self.run_arbitrage(symbol, asset, spot_balance)

        except Exception as e:
            logger.error(f"全自动模式执行失败: {e}")

    def run_manual_mode(self, asset: str, amount: float):
        """手动指定模式"""
        logger.info(f"========== 手动模式 ==========")
        logger.info(f"币种: {asset}, 金额: {amount} USDT")

        try:
            symbol = f"{asset}USDT"

            # 检查交易对是否存在
            spot_exists = self.client.check_symbol_exists(symbol, 'spot')
            futures_exists = self.client.check_symbol_exists(symbol, 'futures')

            if not spot_exists or not futures_exists:
                logger.error(f"{symbol} 在现货或合约市场不可用")
                return

            # 执行套利流程
            self.run_arbitrage(symbol, asset, amount)

        except Exception as e:
            logger.error(f"手动模式执行失败: {e}")

    def run_arbitrage(self, symbol: str, asset: str, total_amount: float):
        """
        执行套利流程

        Args:
            symbol: 交易对
            asset: 资产
            total_amount: 总金额
        """
        try:
            # 第一步骤：资金划转
            if not self.bot.step1_transfer_funds(total_amount):
                return

            # 第二步骤：开仓
            if not self.bot.step2_open_positions(symbol, asset):
                return

            # 第三步骤：申购理财
            if not self.bot.step3_subscribe_savings():
                return

            # 显示每日收益预估
            self.profit_monitor.display_daily_profit_estimate()

            # 启动监控
            self.start_monitoring()

        except Exception as e:
            logger.error(f"套利流程执行失败: {e}")
            # 尝试紧急关闭
            if self.bot.is_active:
                self.bot.emergency_close()

    def start_monitoring(self):
        """启动监控线程"""
        self.is_running = True
        self.monitor_thread = threading.Thread(target=self.monitor.start_monitoring)
        self.monitor_thread.daemon = True
        self.monitor_thread.start()
        logger.info("监控线程已启动")

    def stop(self):
        """停止程序"""
        logger.info("正在停止程序...")
        self.is_running = False

        if self.monitor:
            self.monitor.stop_monitoring()

        if self.bot and self.bot.is_active:
            self.bot.emergency_close()

        logger.info("程序已停止")

    def handle_command(self, command: str):
        """
        处理手动指令

        支持的指令：
        - 停止: 平仓并退出
        - BTC 50: 手动指定币种和金额
        - 全自动: 全自动选择币种
        - 状态: 查看当前状态
        - 收益: 查看收益预估
        """
        command = command.strip()

        if command == "停止":
            logger.info("收到停止指令")
            if self.bot and self.bot.is_active:
                self.bot.close_all_positions("手动停止")
            self.stop()
            return True

        elif command == "全自动":
            if self.bot and self.bot.is_active:
                logger.warning("已有活跃仓位，无法启动新的套利")
                return False
            self.run_auto_mode()
            return False

        elif command == "状态":
            if self.bot:
                status = self.bot.get_current_status()
                if status.get('active'):
                    logger.info(f"""
当前状态:
  交易对: {status['symbol']}
  当前价格: {status['current_price']}
  亏损率: {status['loss_rate']*100:.2f}%
  合约未实现盈亏: {status['futures_unrealized_pnl']:.4f} USDT
""")
                else:
                    logger.info("当前无活跃仓位")
            return False

        elif command == "收益":
            if self.profit_monitor:
                self.profit_monitor.display_daily_profit_estimate()
            return False

        else:
            # 尝试解析为 "币种 金额" 格式
            parts = command.split()
            if len(parts) == 2:
                asset = parts[0].upper()
                try:
                    amount = float(parts[1])
                    if self.bot and self.bot.is_active:
                        logger.warning("已有活跃仓位，无法启动新的套利")
                        return False
                    self.run_manual_mode(asset, amount)
                    return False
                except ValueError:
                    logger.error("金额格式错误")
                    return False

        logger.warning(f"未知指令: {command}")
        return False


def signal_handler(signum, frame):
    """信号处理器"""
    logger.info("收到终止信号")
    if app:
        app.stop()
    sys.exit(0)


def print_usage():
    """打印使用说明"""
    print("""
========================================
币安套利机器人
========================================

支持的指令：
  全自动          - 自动选择APR最高的币种进行套利
  BTC 50          - 手动指定币种(BTC)和金额(50 USDT)
  停止            - 平仓并退出
  状态            - 查看当前仓位状态
  收益            - 查看每日收益预估
  帮助            - 显示此帮助信息
  退出            - 退出程序

使用方法：
  1. 配置 .env 文件中的 API Key 和 Secret
  2. 运行程序：python main.py
  3. 输入指令

注意事项：
  - 请确保现货账户有足够的USDT余额
  - 建议先小额测试
  - 程序会自动监控亏损并执行止损
  - 关闭程序时会自动平仓并结算

========================================
""")


# 全局app实例
app: Optional[ArbitrageApp] = None


def main():
    """主函数"""
    global app

    # 注册信号处理器
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # 打印使用说明
    print_usage()

    # 检查API配置
    api_key = config.API_KEY
    api_secret = config.API_SECRET

    if api_key == "your_api_key_here" or api_secret == "your_api_secret_here":
        logger.error("请先在 config.py 中配置 API Key 和 Secret")
        logger.info("或者使用 .env 文件配置环境变量")
        return

    # 初始化应用
    app = ArbitrageApp()
    app.initialize(api_key, api_secret)

    # 命令行交互循环
    logger.info("请输入指令（输入'帮助'查看所有指令）：")

    try:
        while True:
            try:
                command = input("> ").strip()

                if not command:
                    continue

                if command == "帮助":
                    print_usage()
                    continue

                if command == "退出":
                    logger.info("退出程序...")
                    if app:
                        app.stop()
                    break

                # 处理指令
                should_exit = app.handle_command(command)
                if should_exit:
                    break

            except EOFError:
                break
            except Exception as e:
                logger.error(f"指令执行错误: {e}")

    except KeyboardInterrupt:
        logger.info("接收到中断信号")
        if app:
            app.stop()

    logger.info("程序已退出")


if __name__ == "__main__":
    main()
