"""
交易机器人核心逻辑
实现套利策略的所有步骤
"""

import time
import logging
from typing import Dict, Optional, Tuple
from binance_client import BinanceClient
from calculator import ProfitCalculator

logger = logging.getLogger(__name__)


class TradingBot:
    """套利交易机器人"""

    def __init__(self, client: BinanceClient, calculator: ProfitCalculator):
        self.client = client
        self.calculator = calculator
        self.current_symbol = None
        self.current_asset = None
        self.spot_entry_price = 0
        self.futures_entry_price = 0
        self.spot_amount = 0
        self.futures_amount = 0
        self.product_id = None
        self.interest_earned = 0
        self.funding_fees_paid = 0
        self.is_active = False

    def select_best_product(self) -> Optional[Dict]:
        """
        选择最佳理财产品
        返回APR最高且现货+合约都支持的币种
        """
        logger.info("正在查询理财产品...")
        top_products = self.client.get_top_apr_products(top_n=5)

        for product in top_products:
            asset = product['asset']
            symbol_spot = f"{asset}USDT"
            symbol_futures = f"{asset}USDT"

            # 检查现货和合约市场是否都支持
            spot_exists = self.client.check_symbol_exists(symbol_spot, 'spot')
            futures_exists = self.client.check_symbol_exists(symbol_futures, 'futures')

            if spot_exists and futures_exists:
                logger.info(f"选择币种: {asset}, APR: {product['latestAnnualPercentageRate']}")
                return product

        logger.warning("未找到合适的币种")
        return None

    def step1_transfer_funds(self, total_usdt: float) -> bool:
        """
        第一步骤：资金划转
        将现货账户的一半资金转到合约账户

        Args:
            total_usdt: 总USDT金额

        Returns:
            是否成功
        """
        logger.info(f"========== 第一步骤：资金划转 ==========")
        logger.info(f"总金额: {total_usdt} USDT")

        # 计算转账金额（一半）
        transfer_amount = total_usdt / 2

        try:
            # 转账到合约账户
            self.client.transfer_to_futures('USDT', transfer_amount)
            time.sleep(2)  # 等待转账完成

            # 验证账户余额
            spot_balance = self.client.get_spot_balance('USDT')
            futures_balance = self.client.get_futures_balance('USDT')

            logger.info(f"现货账户余额: {spot_balance} USDT")
            logger.info(f"合约账户余额: {futures_balance} USDT")

            # 检查是否满足条件
            if futures_balance >= transfer_amount * 0.95 and spot_balance >= transfer_amount * 0.95:
                logger.info("✓ 资金划转成功")
                self.spot_amount = transfer_amount
                self.futures_amount = transfer_amount
                return True
            else:
                logger.error("✗ 账户余额不足，停止运行")
                return False

        except Exception as e:
            logger.error(f"✗ 资金划转失败: {e}")
            return False

    def wait_for_entry_opportunity(self, symbol: str, timeout: int = 300) -> Tuple[float, float]:
        """
        等待合适的进场机会
        确保现货和合约价格误差在0.05%以内

        Args:
            symbol: 交易对
            timeout: 超时时间（秒）

        Returns:
            (现货价格, 合约价格)
        """
        logger.info("等待合适的进场价格...")
        start_time = time.time()

        while time.time() - start_time < timeout:
            try:
                # 获取现货价格（从订单簿获取更准确的价格）
                spot_orderbook = self.client.get_orderbook(symbol)
                spot_bid = float(spot_orderbook['bids'][0][0])  # 买一价
                spot_ask = float(spot_orderbook['asks'][0][0])  # 卖一价
                spot_price = (spot_bid + spot_ask) / 2

                # 获取合约价格
                futures_price = self.client.get_ticker_price(symbol)

                # 计算价格差异
                price_diff = abs(spot_price - futures_price) / spot_price

                logger.info(f"现货价格: {spot_price}, 合约价格: {futures_price}, 误差: {price_diff*100:.4f}%")

                if price_diff <= 0.0005:  # 0.05%
                    logger.info("✓ 找到合适的进场点")
                    return spot_price, futures_price

                time.sleep(1)

            except Exception as e:
                logger.error(f"获取价格失败: {e}")
                time.sleep(2)

        logger.warning("超时：未找到合适的进场点，使用当前市价")
        spot_price = self.client.get_ticker_price(symbol)
        futures_price = spot_price
        return spot_price, futures_price

    def step2_open_positions(self, symbol: str, asset: str) -> bool:
        """
        第二步骤：开仓
        现货买入做多 + 合约做空

        Args:
            symbol: 交易对（如BTCUSDT）
            asset: 资产名称（如BTC）

        Returns:
            是否成功
        """
        logger.info(f"========== 第二步骤：开仓 ==========")
        logger.info(f"交易对: {symbol}")

        try:
            # 设置合约杠杆为1倍
            self.client.set_futures_leverage(symbol, 1)
            time.sleep(1)

            # 等待合适的进场价格
            spot_price, futures_price = self.wait_for_entry_opportunity(symbol)

            # 计算合约开仓数量（98%的资金）
            futures_amount_to_use = self.futures_amount * 0.98
            futures_quantity = futures_amount_to_use / futures_price

            # 获取交易对精度
            symbol_info = self.client.get_symbol_info(symbol, 'futures')
            if symbol_info:
                # 获取数量精度
                for filter_item in symbol_info.get('filters', []):
                    if filter_item['filterType'] == 'LOT_SIZE':
                        step_size = float(filter_item['stepSize'])
                        # 根据stepSize调整精度
                        precision = len(str(step_size).rstrip('0').split('.')[-1])
                        futures_quantity = round(futures_quantity, precision)
                        break

            spot_completed = False
            futures_completed = False

            # 尝试同时进场
            try:
                # 现货市价买入
                logger.info(f"现货买入: {self.spot_amount} USDT")
                spot_order = self.client.spot_market_buy(symbol, self.spot_amount)
                spot_completed = True
                self.spot_entry_price = spot_price

                # 合约市价开空
                logger.info(f"合约做空: {futures_quantity} {asset}")
                futures_order = self.client.futures_market_sell(symbol, futures_quantity)
                futures_completed = True
                self.futures_entry_price = futures_price

            except Exception as e:
                logger.error(f"进场失败: {e}")

                # 如果只有一边完成，另一边用市价进场
                if spot_completed and not futures_completed:
                    logger.warning("现货已完成，合约使用市价进场")
                    futures_order = self.client.futures_market_sell(symbol, futures_quantity)
                    self.futures_entry_price = self.client.get_ticker_price(symbol)

                elif futures_completed and not spot_completed:
                    logger.warning("合约已完成，现货使用市价进场")
                    spot_order = self.client.spot_market_buy(symbol, self.spot_amount)
                    self.spot_entry_price = self.client.get_ticker_price(symbol)
                else:
                    return False

            logger.info(f"✓ 开仓完成")
            logger.info(f"  现货入场价: {self.spot_entry_price}")
            logger.info(f"  合约入场价: {self.futures_entry_price}")

            self.current_symbol = symbol
            self.current_asset = asset
            self.is_active = True
            return True

        except Exception as e:
            logger.error(f"✗ 开仓失败: {e}")
            return False

    def step3_subscribe_savings(self) -> bool:
        """
        第三步骤：申购理财
        将现货持仓申购到活期理财

        Returns:
            是否成功
        """
        logger.info(f"========== 第三步骤：申购理财 ==========")

        try:
            # 获取当前币种的持仓数量
            quantity = self.client.get_spot_position(self.current_asset)

            if quantity <= 0:
                logger.error("现货持仓为0，无法申购理财")
                return False

            # 获取该币种的理财产品
            products = self.client.get_savings_products()
            target_product = None

            for product in products:
                if product['asset'] == self.current_asset:
                    target_product = product
                    break

            if not target_product:
                logger.error(f"未找到{self.current_asset}的理财产品")
                return False

            # 申购理财（最大金额）
            self.product_id = target_product['productId']
            result = self.client.subscribe_savings(self.product_id, quantity)

            logger.info(f"✓ 理财申购成功")
            logger.info(f"  产品ID: {self.product_id}")
            logger.info(f"  数量: {quantity}")
            logger.info(f"  APR: {target_product['latestAnnualPercentageRate']}")

            return True

        except Exception as e:
            logger.error(f"✗ 理财申购失败: {e}")
            return False

    def close_all_positions(self, reason: str = "手动关闭") -> Dict:
        """
        平仓流程
        赎回理财 -> 卖出现货 -> 平仓合约

        Args:
            reason: 平仓原因

        Returns:
            盈亏数据
        """
        logger.info(f"========== 平仓流程 ==========")
        logger.info(f"原因: {reason}")

        try:
            # 1. 赎回理财
            logger.info("赎回理财...")
            positions = self.client.get_savings_position(self.current_asset)
            if positions:
                for pos in positions:
                    amount = float(pos['totalAmount'])
                    self.client.redeem_savings(self.product_id, amount, 'FAST')
                    time.sleep(2)  # 等待赎回完成

            # 2. 获取持仓数量
            spot_quantity = self.client.get_spot_position(self.current_asset)
            futures_position = self.client.get_futures_position(self.current_symbol)
            futures_quantity = abs(futures_position['quantity'])

            spot_completed = False
            futures_completed = False

            # 3. 同时平仓
            try:
                # 现货市价卖出
                if spot_quantity > 0:
                    logger.info(f"现货卖出: {spot_quantity} {self.current_asset}")
                    self.client.spot_market_sell(self.current_symbol, spot_quantity)
                    spot_completed = True

                # 合约平空
                if futures_quantity > 0:
                    logger.info(f"合约平空: {futures_quantity} {self.current_asset}")
                    self.client.futures_market_buy(self.current_symbol, futures_quantity)
                    futures_completed = True

            except Exception as e:
                logger.error(f"平仓失败: {e}")

                # 如果只有一边完成，另一边用市价平仓
                if spot_completed and not futures_completed:
                    logger.warning("现货已完成，合约使用市价平仓")
                    if futures_quantity > 0:
                        self.client.futures_market_buy(self.current_symbol, futures_quantity)

                elif futures_completed and not spot_completed:
                    logger.warning("合约已完成，现货使用市价平仓")
                    if spot_quantity > 0:
                        self.client.spot_market_sell(self.current_symbol, spot_quantity)

            # 4. 获取平仓价格
            spot_exit_price = self.client.get_ticker_price(self.current_symbol)
            futures_exit_price = spot_exit_price

            # 5. 计算盈亏
            pnl_data = self.calculator.calculate_total_pnl(
                self.spot_amount,
                self.futures_amount * 0.98,
                self.spot_entry_price,
                self.futures_entry_price,
                spot_exit_price,
                futures_exit_price,
                self.interest_earned,
                self.funding_fees_paid
            )

            logger.info("✓ 平仓完成")
            logger.info(self.calculator.format_pnl_report(pnl_data))

            self.is_active = False
            return pnl_data

        except Exception as e:
            logger.error(f"✗ 平仓失败: {e}")
            return {}

    def emergency_close(self) -> Dict:
        """
        紧急关闭流程
        赎回理财 -> 平仓 -> 资金回转 -> 结算盈亏
        """
        logger.info("========== 紧急关闭流程 ==========")

        # 平仓
        pnl_data = self.close_all_positions("紧急关闭")

        # 将合约账户的USDT转回现货账户
        try:
            futures_balance = self.client.get_futures_balance('USDT')
            if futures_balance > 0:
                self.client.transfer_to_spot('USDT', futures_balance)
                logger.info(f"合约资金转回现货: {futures_balance} USDT")
        except Exception as e:
            logger.error(f"资金回转失败: {e}")

        return pnl_data

    def get_current_status(self) -> Dict:
        """获取当前状态"""
        if not self.is_active:
            return {'active': False}

        try:
            # 获取当前价格
            current_price = self.client.get_ticker_price(self.current_symbol)

            # 获取合约持仓信息
            futures_position = self.client.get_futures_position(self.current_symbol)

            # 计算亏损率
            loss_rate = self.calculator.calculate_position_loss_rate(
                self.futures_entry_price,
                current_price,
                'SHORT'
            )

            # 获取资金费率
            funding_rate = self.client.get_funding_rate(self.current_symbol)

            status = {
                'active': True,
                'symbol': self.current_symbol,
                'asset': self.current_asset,
                'current_price': current_price,
                'spot_entry_price': self.spot_entry_price,
                'futures_entry_price': self.futures_entry_price,
                'futures_unrealized_pnl': futures_position['unrealized_pnl'],
                'loss_rate': loss_rate,
                'funding_rate': funding_rate
            }

            return status

        except Exception as e:
            logger.error(f"获取状态失败: {e}")
            return {'active': True, 'error': str(e)}
