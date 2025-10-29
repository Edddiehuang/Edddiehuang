"""
监控模块
监控合约仓位的亏损情况，触发止损策略
"""

import time
import logging
from typing import Dict
from trading_bot import TradingBot
import config

logger = logging.getLogger(__name__)


class PositionMonitor:
    """仓位监控器"""

    def __init__(self, bot: TradingBot):
        self.bot = bot
        self.is_monitoring = False
        self.monitor_interval = config.MONITOR_INTERVAL
        self.loss_threshold_40 = config.LOSS_THRESHOLD_40
        self.loss_threshold_50 = config.LOSS_THRESHOLD_50

    def start_monitoring(self):
        """开始监控"""
        logger.info("========== 开始监控 ==========")
        self.is_monitoring = True

        while self.is_monitoring and self.bot.is_active:
            try:
                # 获取当前状态
                status = self.bot.get_current_status()

                if not status.get('active'):
                    logger.info("仓位已关闭，停止监控")
                    break

                # 显示状态
                self._display_status(status)

                # 检查亏损率
                loss_rate = status.get('loss_rate', 0)

                # 第四步骤：合约仓位亏损40% - 赎回理财
                if loss_rate >= self.loss_threshold_40 and loss_rate < self.loss_threshold_50:
                    logger.warning(f"⚠ 触发40%止损线，当前亏损率: {loss_rate*100:.2f}%")
                    self._handle_40_percent_loss()

                # 第五步骤：合约仓位亏损50% - 全部平仓
                elif loss_rate >= self.loss_threshold_50:
                    logger.warning(f"⚠ 触发50%止损线，当前亏损率: {loss_rate*100:.2f}%")
                    self._handle_50_percent_loss()
                    break

                # 等待下一次检查
                time.sleep(self.monitor_interval)

            except Exception as e:
                logger.error(f"监控异常: {e}")
                time.sleep(self.monitor_interval)

        logger.info("监控结束")

    def stop_monitoring(self):
        """停止监控"""
        logger.info("停止监控")
        self.is_monitoring = False

    def _display_status(self, status: Dict):
        """显示状态信息"""
        if status.get('error'):
            logger.error(f"状态错误: {status['error']}")
            return

        logger.info(f"""
----------------------------------------
交易对:         {status['symbol']}
当前价格:       {status['current_price']:.4f}
现货入场价:     {status['spot_entry_price']:.4f}
合约入场价:     {status['futures_entry_price']:.4f}
合约未实现盈亏: {status['futures_unrealized_pnl']:.4f} USDT
亏损率:         {status['loss_rate']*100:.2f}%
资金费率:       {status['funding_rate']*100:.4f}%
----------------------------------------
""")

    def _handle_40_percent_loss(self):
        """
        处理40%亏损
        赎回理财 -> 卖出现货 -> 平仓合约
        """
        logger.info("========== 第四步骤：40%止损 ==========")

        try:
            # 执行平仓
            pnl_data = self.bot.close_all_positions("触发40%止损")

            logger.info("✓ 40%止损执行完成")

        except Exception as e:
            logger.error(f"✗ 40%止损执行失败: {e}")

    def _handle_50_percent_loss(self):
        """
        处理50%亏损
        执行现货平仓和合约平仓
        """
        logger.info("========== 第五步骤：50%止损 ==========")

        try:
            # 执行平仓
            pnl_data = self.bot.close_all_positions("触发50%止损")

            logger.info("✓ 50%止损执行完成")

            # 第六步骤：计算盈亏
            logger.info("========== 第六步骤：计算盈亏 ==========")
            logger.info(self.bot.calculator.format_pnl_report(pnl_data))

        except Exception as e:
            logger.error(f"✗ 50%止损执行失败: {e}")


class ProfitMonitor:
    """收益监控器"""

    def __init__(self, bot: TradingBot):
        self.bot = bot

    def display_daily_profit_estimate(self):
        """显示每日收益预估"""
        if not self.bot.is_active:
            logger.warning("当前无活跃仓位")
            return

        try:
            status = self.bot.get_current_status()

            if not status.get('active'):
                logger.warning("当前无活跃仓位")
                return

            # 获取理财产品信息
            products = self.bot.client.get_savings_products()
            apr = 0
            for product in products:
                if product['asset'] == self.bot.current_asset:
                    apr = float(product['latestAnnualPercentageRate'])
                    break

            # 获取资金费率
            funding_rate = self.bot.client.get_funding_rate(self.bot.current_symbol)

            # 计算每日收益
            daily_profit = self.bot.calculator.calculate_daily_profit(
                self.bot.spot_amount,
                self.bot.futures_amount * 0.98,
                apr,
                funding_rate,
                self.bot.spot_entry_price,
                self.bot.futures_entry_price,
                status['current_price']
            )

            # 显示报告
            report = f"""
========================================
每日收益预估
========================================
理财利息收入:   {daily_profit['daily_interest']:>12.4f} USDT
资金费率成本:   {daily_profit['daily_funding_cost']:>12.4f} USDT
开仓手续费:     {daily_profit['total_open_fee']:>12.4f} USDT
----------------------------------------
每日净收益:     {daily_profit['daily_profit']:>12.4f} USDT
年化收益率:     {daily_profit['annual_profit_rate']*100:>12.4f} %
----------------------------------------
对冲盈亏:       {daily_profit['hedge_pnl']:>12.4f} USDT
  现货盈亏:     {daily_profit['spot_pnl']:>12.4f} USDT
  合约盈亏:     {daily_profit['futures_pnl']:>12.4f} USDT
========================================
"""
            logger.info(report)

        except Exception as e:
            logger.error(f"计算每日收益失败: {e}")
