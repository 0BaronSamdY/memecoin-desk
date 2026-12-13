import aiohttp
import base64
from solders.keypair import Keypair
from solders.transaction import VersionedTransaction
from solana.rpc.async_api import AsyncClient
from config import RPC_URL, TRADING_CONFIG


class JupiterAPI:
    BASE_URL = "https://quote-api.jup.ag/v6"
    
    def __init__(self, private_key: str):
        self.keypair = Keypair.from_base58_string(private_key)
        self.client = AsyncClient(RPC_URL)
        self.session = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()
    
    async def get_price(self, token_address: str) -> float:
        """Получает цену токена в SOL."""
        url = f"{self.BASE_URL}/quote"
        params = {
            "inputMint": "So11111111111111111111111111111111111111112",
            "outputMint": token_address,
            "amount": str(1 * 10**9),
            "slippageBps": TRADING_CONFIG["slippage_bps"]
        }
        async with self.session.get(url, params=params) as resp:
            if resp.status == 200:
                data = await resp.json()
                out_amount = int(data["outAmount"])
                price = 1 / (out_amount / 10**data["outputDecimals"])
                return price
            raise Exception(f"Ошибка цены: {resp.status}")
    
    async def get_swap_transaction(self, input_mint, output_mint, amount, slippage_bps=50):
        """Создаёт транзакцию свопа."""
        quote_url = f"{self.BASE_URL}/quote"
        quote_params = {
            "inputMint": input_mint,
            "outputMint": output_mint,
            "amount": str(amount),
            "slippageBps": slippage_bps
        }
        async with self.session.get(quote_url, params=quote_params) as resp:
            if resp.status != 200:
                raise Exception(f"Ошибка котировки: {resp.status}")
            quote = await resp.json()
        
        swap_url = f"{self.BASE_URL}/swap"
        swap_data = {
            "quoteResponse": quote,
            "userPublicKey": str(self.keypair.pubkey()),
            "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True,
            "prioritizationFeeLamports": "auto"
        }
        async with self.session.post(swap_url, json=swap_data) as resp:
            if resp.status != 200:
                raise Exception(f"Ошибка свопа: {resp.status}")
            return await resp.json()
    
    async def execute_swap(self, input_mint, output_mint, amount, slippage_bps=None):
        """Выполняет своп."""
        if slippage_bps is None:
            slippage_bps = TRADING_CONFIG["slippage_bps"]
        
        swap_tx = await self.get_swap_transaction(input_mint, output_mint, amount, slippage_bps)
        tx_bytes = base64.b64decode(swap_tx["swapTransaction"])
        transaction = VersionedTransaction.from_bytes(tx_bytes)
        signed_tx = VersionedTransaction(transaction.message, [self.keypair])
        
        result = await self.client.send_transaction(signed_tx)
        tx_signature = result.value
        await self.client.confirm_transaction(tx_signature)
        return tx_signature
    
    async def buy_token(self, token_address: str, sol_amount: float) -> str:
        """Покупает токен за SOL."""
        lamports = int(sol_amount * 10**9)
        return await self.execute_swap(
            input_mint="So11111111111111111111111111111111111111112",
            output_mint=token_address,
            amount=lamports
        )
    
    async def sell_token(self, token_address: str, token_amount: float, decimals: int) -> str:
        """Продаёт токен за SOL."""
        amount = int(token_amount * 10**decimals)
        return await self.execute_swap(
            input_mint=token_address,
            output_mint="So11111111111111111111111111111111111111112",
            amount=amount
        )
