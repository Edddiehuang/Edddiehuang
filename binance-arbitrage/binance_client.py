"""
币安API客户端
封装所有与币安API交互的功能
"""

import hashlib
import hmac
import time
import requests
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class BinanceClient:
    """币安API客户端"""

    def __init__(self, api_key: str, api_secret: str):
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = "https://api.binance.com"
        self.futures_url = "https://fapi.binance.com"
        self.session = requests.Session()
        self.session.headers.update({
            'X-MBX-APIKEY': self.api_key
        })

    def _generate_signature(self, params: Dict) -> str:
        """生成签名"""
        query_string = '&'.join([f"{k}={v}" for k, v in params.items()])
        signature = hmac.new(
            self.api_secret.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return signature

    def _request(self, method: str, url: str, params: Dict = None, signed: bool = False) -> Dict:
        """发送API请求"""
        if params is None:
            params = {}

        if signed:
            params['timestamp'] = int(time.time() * 1000)
            params['signature'] = self._generate_signature(params)

        try:
            if method == 'GET':
                response = self.session.get(url, params=params)
            elif method == 'POST':
                response = self.session.post(url, params=params)
            elif method == 'DELETE':
                response = self.session.delete(url, params=params)
            else:
                raise ValueError(f"不支持的HTTP方法: {method}")

            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"API请求失败: {e}")
            raise

    # ==================== 账户相关 ====================

    def get_spot_account(self) -> Dict:
        """获取现货账户信息"""
        url = f"{self.base_url}/api/v3/account"
        return self._request('GET', url, signed=True)

    def get_futures_account(self) -> Dict:
        """获取合约账户信息"""
        url = f"{self.futures_url}/fapi/v2/account"
        return self._request('GET', url, signed=True)

    def get_spot_balance(self, asset: str = 'USDT') -> float:
        """获取现货账户余额"""
        account = self.get_spot_account()
        for balance in account.get('balances', []):
            if balance['asset'] == asset:
                return float(balance['free'])
        return 0.0

    def get_futures_balance(self, asset: str = 'USDT') -> float:
        """获取合约账户余额"""
        account = self.get_futures_account()
        for balance in account.get('assets', []):
            if balance['asset'] == asset:
                return float(balance['availableBalance'])
        return 0.0

    # ==================== 资金划转 ====================

    def transfer_to_futures(self, asset: str, amount: float) -> Dict:
        """从现货账户转账到合约账户"""
        url = f"{self.base_url}/sapi/v1/futures/transfer"
        params = {
            'asset': asset,
            'amount': amount,
            'type': 1  # 1: 现货到USDT合约
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"转账到合约账户: {asset} {amount}, 结果: {result}")
        return result

    def transfer_to_spot(self, asset: str, amount: float) -> Dict:
        """从合约账户转账到现货账户"""
        url = f"{self.base_url}/sapi/v1/futures/transfer"
        params = {
            'asset': asset,
            'amount': amount,
            'type': 2  # 2: USDT合约到现货
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"转账到现货账户: {asset} {amount}, 结果: {result}")
        return result

    # ==================== 市场数据 ====================

    def get_ticker_price(self, symbol: str) -> float:
        """获取当前价格"""
        url = f"{self.base_url}/api/v3/ticker/price"
        params = {'symbol': symbol}
        result = self._request('GET', url, params)
        return float(result['price'])

    def get_orderbook(self, symbol: str, limit: int = 5) -> Dict:
        """获取订单簿"""
        url = f"{self.base_url}/api/v3/depth"
        params = {'symbol': symbol, 'limit': limit}
        return self._request('GET', url, params)

    # ==================== 现货交易 ====================

    def spot_market_buy(self, symbol: str, quote_amount: float) -> Dict:
        """现货市价买入（使用USDT金额）"""
        url = f"{self.base_url}/api/v3/order"
        params = {
            'symbol': symbol,
            'side': 'BUY',
            'type': 'MARKET',
            'quoteOrderQty': quote_amount
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"现货市价买入: {symbol} {quote_amount} USDT, 订单ID: {result.get('orderId')}")
        return result

    def spot_market_sell(self, symbol: str, quantity: float) -> Dict:
        """现货市价卖出（使用币数量）"""
        url = f"{self.base_url}/api/v3/order"
        params = {
            'symbol': symbol,
            'side': 'SELL',
            'type': 'MARKET',
            'quantity': quantity
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"现货市价卖出: {symbol} {quantity}, 订单ID: {result.get('orderId')}")
        return result

    def get_spot_position(self, asset: str) -> float:
        """获取现货持仓数量"""
        account = self.get_spot_account()
        for balance in account.get('balances', []):
            if balance['asset'] == asset:
                return float(balance['free']) + float(balance['locked'])
        return 0.0

    # ==================== 合约交易 ====================

    def set_futures_leverage(self, symbol: str, leverage: int) -> Dict:
        """设置合约杠杆"""
        url = f"{self.futures_url}/fapi/v1/leverage"
        params = {
            'symbol': symbol,
            'leverage': leverage
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"设置合约杠杆: {symbol} {leverage}x")
        return result

    def futures_market_sell(self, symbol: str, quantity: float) -> Dict:
        """合约市价开空（做空）"""
        url = f"{self.futures_url}/fapi/v1/order"
        params = {
            'symbol': symbol,
            'side': 'SELL',
            'type': 'MARKET',
            'quantity': quantity
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"合约市价开空: {symbol} {quantity}, 订单ID: {result.get('orderId')}")
        return result

    def futures_market_buy(self, symbol: str, quantity: float) -> Dict:
        """合约市价平空（买入平仓）"""
        url = f"{self.futures_url}/fapi/v1/order"
        params = {
            'symbol': symbol,
            'side': 'BUY',
            'type': 'MARKET',
            'quantity': quantity
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"合约市价平空: {symbol} {quantity}, 订单ID: {result.get('orderId')}")
        return result

    def get_futures_position(self, symbol: str) -> Dict:
        """获取合约持仓信息"""
        url = f"{self.futures_url}/fapi/v2/positionRisk"
        result = self._request('GET', url, signed=True)
        for position in result:
            if position['symbol'] == symbol:
                return {
                    'quantity': float(position['positionAmt']),
                    'entry_price': float(position['entryPrice']),
                    'unrealized_pnl': float(position['unRealizedProfit']),
                    'leverage': int(position['leverage'])
                }
        return {'quantity': 0, 'entry_price': 0, 'unrealized_pnl': 0, 'leverage': 1}

    def get_funding_rate(self, symbol: str) -> float:
        """获取资金费率"""
        url = f"{self.futures_url}/fapi/v1/premiumIndex"
        params = {'symbol': symbol}
        result = self._request('GET', url, params)
        return float(result.get('lastFundingRate', 0))

    # ==================== 理财产品 ====================

    def get_savings_products(self) -> List[Dict]:
        """获取活期理财产品列表"""
        url = f"{self.base_url}/sapi/v1/lending/daily/product/list"
        params = {'status': 'SUBSCRIBABLE'}
        result = self._request('GET', url, params, signed=True)
        return result

    def get_top_apr_products(self, top_n: int = 5) -> List[Dict]:
        """获取APR最高的前N个理财产品"""
        products = self.get_savings_products()
        # 按照年化收益率排序
        sorted_products = sorted(
            products,
            key=lambda x: float(x.get('latestAnnualPercentageRate', 0)),
            reverse=True
        )
        return sorted_products[:top_n]

    def subscribe_savings(self, product_id: str, amount: float) -> Dict:
        """申购理财产品"""
        url = f"{self.base_url}/sapi/v1/lending/daily/purchase"
        params = {
            'productId': product_id,
            'amount': amount
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"申购理财产品: {product_id} {amount}")
        return result

    def redeem_savings(self, product_id: str, amount: float, redeem_type: str = 'FAST') -> Dict:
        """赎回理财产品"""
        url = f"{self.base_url}/sapi/v1/lending/daily/redeem"
        params = {
            'productId': product_id,
            'amount': amount,
            'type': redeem_type  # FAST: 快速赎回
        }
        result = self._request('POST', url, params, signed=True)
        logger.info(f"赎回理财产品: {product_id} {amount}")
        return result

    def get_savings_position(self, asset: str = None) -> List[Dict]:
        """获取理财持仓"""
        url = f"{self.base_url}/sapi/v1/lending/daily/token/position"
        params = {}
        if asset:
            params['asset'] = asset
        result = self._request('GET', url, params, signed=True)
        return result

    # ==================== 交易对信息 ====================

    def check_symbol_exists(self, symbol: str, market_type: str = 'spot') -> bool:
        """检查交易对是否存在"""
        try:
            if market_type == 'spot':
                url = f"{self.base_url}/api/v3/exchangeInfo"
                result = self._request('GET', url)
                symbols = [s['symbol'] for s in result.get('symbols', [])]
            else:  # futures
                url = f"{self.futures_url}/fapi/v1/exchangeInfo"
                result = self._request('GET', url)
                symbols = [s['symbol'] for s in result.get('symbols', [])]

            return symbol in symbols
        except Exception as e:
            logger.error(f"检查交易对失败: {e}")
            return False

    def get_symbol_info(self, symbol: str, market_type: str = 'spot') -> Optional[Dict]:
        """获取交易对信息"""
        try:
            if market_type == 'spot':
                url = f"{self.base_url}/api/v3/exchangeInfo"
                result = self._request('GET', url)
                for s in result.get('symbols', []):
                    if s['symbol'] == symbol:
                        return s
            else:  # futures
                url = f"{self.futures_url}/fapi/v1/exchangeInfo"
                result = self._request('GET', url)
                for s in result.get('symbols', []):
                    if s['symbol'] == symbol:
                        return s
            return None
        except Exception as e:
            logger.error(f"获取交易对信息失败: {e}")
            return None
