"""
盈亏计算模块
计算套利策略的各项收益和成本
"""

import logging
from typing import Dict

logger = logging.getLogger(__name__)


class ProfitCalculator:
    """盈亏计算器"""

    def __init__(self):
        # 手续费率
        self.spot_maker_fee = 0.001  # 现货Maker手续费 0.1%
        self.spot_taker_fee = 0.001  # 现货Taker手续费 0.1%
        self.futures_maker_fee = 0.0002  # 合约Maker手续费 0.02%
        self.futures_taker_fee = 0.0004  # 合约Taker手续费 0.04%

    def calculate_spot_fee(self, amount: float, is_maker: bool = False) -> float:
        """计算现货交易手续费"""
        fee_rate = self.spot_maker_fee if is_maker else self.spot_taker_fee
        return amount * fee_rate

    def calculate_futures_fee(self, amount: float, is_maker: bool = False) -> float:
        """计算合约交易手续费"""
        fee_rate = self.futures_maker_fee if is_maker else self.futures_taker_fee
        return amount * fee_rate

    def calculate_daily_profit(
        self,
        spot_amount: float,
        futures_amount: float,
        apr: float,
        funding_rate: float,
        spot_entry_price: float,
        futures_entry_price: float,
        current_price: float
    ) -> Dict:
        """
        计算每日预期损益

        Args:
            spot_amount: 现货持仓金额（USDT）
            futures_amount: 合约持仓金额（USDT）
            apr: 理财年化收益率
            funding_rate: 资金费率
            spot_entry_price: 现货入场价格
            futures_entry_price: 合约入场价格
            current_price: 当前价格

        Returns:
            包含各项收益和总损益的字典
        """
        # 1. 理财利息收入（每日）
        daily_interest = spot_amount * (apr / 365)

        # 2. 资金费率成本（每8小时一次，一天3次）
        # 如果是做空，资金费率为正时需要支付，为负时收取
        daily_funding_cost = futures_amount * funding_rate * 3

        # 3. 现货持仓盈亏
        spot_quantity = spot_amount / spot_entry_price
        spot_pnl = spot_quantity * (current_price - spot_entry_price)

        # 4. 合约持仓盈亏（做空）
        futures_quantity = futures_amount / futures_entry_price
        futures_pnl = futures_quantity * (futures_entry_price - current_price)

        # 5. 对冲后的净盈亏（理论上现货和合约盈亏应该相互抵消）
        hedge_pnl = spot_pnl + futures_pnl

        # 6. 交易手续费（开仓时的成本）
        spot_open_fee = self.calculate_spot_fee(spot_amount)
        futures_open_fee = self.calculate_futures_fee(futures_amount)
        total_open_fee = spot_open_fee + futures_open_fee

        # 7. 总损益（每日）
        total_daily_profit = daily_interest - daily_funding_cost - (total_open_fee / 365)

        result = {
            'daily_interest': daily_interest,  # 每日理财利息
            'daily_funding_cost': daily_funding_cost,  # 每日资金费率成本
            'spot_pnl': spot_pnl,  # 现货盈亏
            'futures_pnl': futures_pnl,  # 合约盈亏
            'hedge_pnl': hedge_pnl,  # 对冲净盈亏
            'total_open_fee': total_open_fee,  # 开仓总手续费
            'daily_profit': total_daily_profit,  # 每日净收益
            'annual_profit_rate': (total_daily_profit / spot_amount) * 365  # 年化收益率
        }

        return result

    def calculate_position_loss_rate(
        self,
        entry_price: float,
        current_price: float,
        position_side: str = 'SHORT'
    ) -> float:
        """
        计算持仓亏损率

        Args:
            entry_price: 入场价格
            current_price: 当前价格
            position_side: 持仓方向 (LONG/SHORT)

        Returns:
            亏损率（正数表示亏损，负数表示盈利）
        """
        if position_side == 'SHORT':
            # 做空：价格上涨为亏损
            loss_rate = (current_price - entry_price) / entry_price
        else:
            # 做多：价格下跌为亏损
            loss_rate = (entry_price - current_price) / entry_price

        return loss_rate

    def calculate_total_pnl(
        self,
        spot_amount: float,
        futures_amount: float,
        spot_entry_price: float,
        futures_entry_price: float,
        spot_exit_price: float,
        futures_exit_price: float,
        interest_earned: float,
        funding_fees_paid: float
    ) -> Dict:
        """
        计算总盈亏（平仓时）

        Args:
            spot_amount: 现货持仓金额（USDT）
            futures_amount: 合约持仓金额（USDT）
            spot_entry_price: 现货入场价格
            futures_entry_price: 合约入场价格
            spot_exit_price: 现货出场价格
            futures_exit_price: 合约出场价格
            interest_earned: 累计理财利息
            funding_fees_paid: 累计资金费率

        Returns:
            总盈亏详情
        """
        # 现货盈亏
        spot_quantity = spot_amount / spot_entry_price
        spot_pnl = spot_quantity * (spot_exit_price - spot_entry_price)

        # 合约盈亏（做空）
        futures_quantity = futures_amount / futures_entry_price
        futures_pnl = futures_quantity * (futures_entry_price - futures_exit_price)

        # 交易手续费
        spot_open_fee = self.calculate_spot_fee(spot_amount)
        spot_close_fee = self.calculate_spot_fee(spot_quantity * spot_exit_price)
        futures_open_fee = self.calculate_futures_fee(futures_amount)
        futures_close_fee = self.calculate_futures_fee(futures_quantity * futures_exit_price)
        total_fees = spot_open_fee + spot_close_fee + futures_open_fee + futures_close_fee

        # 总盈亏
        total_pnl = (
            spot_pnl +
            futures_pnl +
            interest_earned -
            funding_fees_paid -
            total_fees
        )

        result = {
            'spot_pnl': spot_pnl,
            'futures_pnl': futures_pnl,
            'interest_earned': interest_earned,
            'funding_fees_paid': funding_fees_paid,
            'total_fees': total_fees,
            'total_pnl': total_pnl,
            'return_rate': total_pnl / (spot_amount + futures_amount)
        }

        logger.info(f"总盈亏计算: {result}")
        return result

    def format_pnl_report(self, pnl_data: Dict) -> str:
        """格式化盈亏报告"""
        report = f"""
========================================
盈亏报告
========================================
现货盈亏:           {pnl_data['spot_pnl']:>12.4f} USDT
合约盈亏:           {pnl_data['futures_pnl']:>12.4f} USDT
理财利息:           {pnl_data['interest_earned']:>12.4f} USDT
资金费率:           {pnl_data['funding_fees_paid']:>12.4f} USDT
交易手续费:         {pnl_data['total_fees']:>12.4f} USDT
----------------------------------------
总盈亏:             {pnl_data['total_pnl']:>12.4f} USDT
收益率:             {pnl_data['return_rate']*100:>12.4f} %
========================================
"""
        return report
