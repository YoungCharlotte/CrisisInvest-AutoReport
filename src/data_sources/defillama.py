"""DeFiLlama API 客户端 — 无需 API Key"""
import httpx
from typing import Any
from src.cache import cache
from src.config import CACHE_TTL, PROXY_URL

BASE_URL = "https://api.llama.fi"
TIMEOUT = 15


class DefiLlamaClient:
    def _get(self, path: str) -> Any | None:
        try:
            r = httpx.get(f"{BASE_URL}{path}", timeout=TIMEOUT, proxy=PROXY_URL)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"[DeFiLlama] 请求失败 {path}: {e}")
            return None

    def get_protocol(self, slug: str) -> dict | None:
        """获取协议 TVL 历史和基本信息"""
        key = f"defillama_protocol_{slug}"
        cached = cache.get(key, CACHE_TTL["defillama_tvl"])
        if cached is not None:
            return cached
        data = self._get(f"/protocol/{slug}")
        if data:
            cache.set(key, data)
        return data

    def get_protocol_fees(self, protocol: str) -> dict | None:
        """获取协议手续费/收入数据"""
        key = f"defillama_fees_{protocol}"
        cached = cache.get(key, CACHE_TTL["defillama_fees"])
        if cached is not None:
            return cached
        data = self._get(f"/summary/fees/{protocol}?dataType=dailyFees")
        if data:
            cache.set(key, data)
        return data

    def get_protocol_revenue(self, protocol: str) -> dict | None:
        """获取协议收入数据"""
        key = f"defillama_revenue_{protocol}"
        cached = cache.get(key, CACHE_TTL["defillama_fees"])
        if cached is not None:
            return cached
        data = self._get(f"/summary/fees/{protocol}?dataType=dailyRevenue")
        if data:
            cache.set(key, data)
        return data

    def get_protocols(self) -> list | None:
        """获取所有协议列表（用于赛道份额对比）"""
        key = "defillama_all_protocols"
        cached = cache.get(key, CACHE_TTL["defillama_protocols"])
        if cached is not None:
            return cached
        data = self._get("/protocols")
        if data:
            cache.set(key, data)
        return data

    def search_protocol(self, name: str) -> list[dict]:
        """按名称模糊搜索协议，返回候选列表"""
        protocols = self.get_protocols()
        if not protocols:
            return []
        name_lower = name.lower()
        results = []
        for p in protocols:
            p_name = p.get("name", "").lower()
            p_slug = p.get("slug", "").lower()
            if name_lower in p_name or name_lower in p_slug:
                results.append({
                    "name": p.get("name"),
                    "slug": p.get("slug"),
                    "tvl": p.get("tvl"),
                    "category": p.get("category"),
                })
        return results[:10]

    def _extract_annual(self, data: dict) -> float | None:
        """从 DeFiLlama fees/revenue 响应中提取年化数据"""
        if not data:
            return None
        try:
            daily = data.get("totalDataChart") or data.get("totalDataChartBreakdown") or []
            if not daily:
                return None
            recent = daily[-30:] if len(daily) >= 30 else daily
            values = []
            for entry in recent:
                if isinstance(entry, (list, tuple)) and len(entry) > 1:
                    v = entry[1]
                    if isinstance(v, (int, float)) and v > 0:
                        values.append(v)
                elif isinstance(entry, dict):
                    v = entry.get("value") or entry.get("fees") or entry.get("revenue")
                    if v and isinstance(v, (int, float)) and v > 0:
                        values.append(v)
            if not values:
                return None
            avg_daily = sum(values) / len(values)
            return avg_daily * 365
        except Exception:
            return None

    def get_annual_revenue(self, protocol: str) -> float | None:
        """计算年化协议收入"""
        data = self.get_protocol_revenue(protocol)
        return self._extract_annual(data)

    def get_annual_fees(self, protocol: str) -> float | None:
        """计算年化手续费"""
        data = self.get_protocol_fees(protocol)
        return self._extract_annual(data)

    def get_current_tvl(self, slug: str) -> float | None:
        """获取当前 TVL（取最新一条历史记录）"""
        data = self.get_protocol(slug)
        if not data:
            return None
        chain_tvls = data.get("currentChainTvls")
        if chain_tvls and isinstance(chain_tvls, dict):
            total = sum(v for v in chain_tvls.values() if isinstance(v, (int, float)))
            if total > 0:
                return total
        tvl_field = data.get("tvl")
        if isinstance(tvl_field, list) and tvl_field:
            last = tvl_field[-1]
            return last.get("totalLiquidityUSD") or last.get("tvl")
        if isinstance(tvl_field, (int, float)):
            return tvl_field
        return None

    def get_tvl_auto(self, slug: str) -> float | None:
        """自动获取 TVL：先尝试协议级，失败自动回退到链级查询

        适用于所有 Web3 项目 —— DeFi 协议、L1/L2 链均可。
        """
        # 1. 尝试协议级
        tvl = self.get_current_tvl(slug)
        if tvl is not None and tvl > 0:
            return tvl

        # 2. 回退到链级（尝试多种命名格式）
        chain_names = self._generate_chain_names(slug)
        for name in chain_names:
            tvl = self.get_chain_tvl(name)
            if tvl is not None and tvl > 0:
                return tvl

        return None

    def get_fees_auto(self, slug: str) -> float | None:
        """自动获取年化手续费：先尝试协议 slug，失败尝试常见变体"""
        result = self.get_annual_fees(slug)
        if result is not None:
            return result
        for variant in self._generate_slug_variants(slug):
            result = self.get_annual_fees(variant)
            if result is not None:
                return result
        return None

    def get_revenue_auto(self, slug: str) -> float | None:
        """自动获取年化收入：先尝试协议 slug，失败尝试常见变体"""
        result = self.get_annual_revenue(slug)
        if result is not None:
            return result
        for variant in self._generate_slug_variants(slug):
            result = self.get_annual_revenue(variant)
            if result is not None:
                return result
        return None

    def _generate_chain_names(self, slug: str) -> list[str]:
        """根据 slug 生成可能的链名称变体"""
        base = slug.lower().replace("-", " ").replace("_", " ")
        candidates = set()

        # 原始名
        candidates.add(slug)

        # 首字母大写（DeFiLlama 链名通常首字母大写）
        candidates.add(slug.capitalize())
        candidates.add(base.title().replace(" ", ""))

        # 常见 L1/L2 链名映射
        chain_aliases = {
            "cardano": ["Cardano"],
            "solana": ["Solana"],
            "ethereum": ["Ethereum"],
            "polygon": ["Polygon"],
            "avalanche": ["Avalanche"],
            "arbitrum": ["Arbitrum"],
            "optimism": ["Optimism"],
            "bsc": ["BSC", "Binance"],
            "binance": ["BSC", "Binance"],
            "fantom": ["Fantom"],
            "tron": ["Tron"],
            "near": ["Near"],
            "cosmos": ["Cosmos"],
            "polkadot": ["Polkadot"],
            "sui": ["Sui"],
            "aptos": ["Aptos"],
            "sei": ["Sei"],
            "base": ["Base"],
            "zksync": ["zkSync Era"],
            "starknet": ["Starknet"],
            "manta": ["Manta"],
            "mantle": ["Mantle"],
            "linea": ["Linea"],
            "scroll": ["Scroll"],
            "blast": ["Blast"],
            "mode": ["Mode"],
            "ton": ["TON"],
            "hedera": ["Hedera"],
            "algorand": ["Algorand"],
            "icp": ["ICP"],
            "internet-computer": ["ICP"],
            "cronos": ["Cronos"],
            "kava": ["Kava"],
            "celo": ["Celo"],
            "moonbeam": ["Moonbeam"],
            "aurora": ["Aurora"],
            "harmony": ["Harmony"],
            "klaytn": ["Klaytn"],
            "gnosis": ["Gnosis"],
            "metis": ["Metis"],
        }

        for key, aliases in chain_aliases.items():
            if key in base:
                candidates.update(aliases)

        # 去掉原始 slug 避免重复查询
        candidates.discard(slug)
        return list(candidates)

    def _generate_slug_variants(self, slug: str) -> list[str]:
        """生成协议 slug 的常见变体"""
        variants = set()
        base = slug.lower()

        # 带版本后缀的变体
        for suffix in ["-v2", "-v3", "-finance", "-protocol", "-network", "-chain"]:
            variants.add(base + suffix)

        # 去掉常见后缀
        for suffix in ["-finance", "-protocol", "-network", "-chain", "-v2", "-v3"]:
            if base.endswith(suffix):
                variants.add(base[: -len(suffix)])

        variants.discard(slug)
        return list(variants)

    def get_chain_tvl(self, chain_name: str) -> float | None:
        """获取链级别当前 TVL（适用于 L1/L2 链，而非 DeFi 协议）"""
        key = f"defillama_chain_tvl_{chain_name.lower()}"
        cached = cache.get(key, CACHE_TTL["defillama_tvl"])
        if cached is not None:
            return cached
        data = self._get(f"/v2/historicalChainTvl/{chain_name}")
        if data and isinstance(data, list) and data:
            tvl = data[-1].get("tvl")
            if tvl is not None:
                cache.set(key, tvl)
            return tvl
        return None

    def get_chain_tvl_history_90d(self, chain_name: str) -> list[dict] | None:
        """获取链级别近90天 TVL 历史"""
        key = f"defillama_chain_tvl_hist_{chain_name.lower()}"
        cached = cache.get(key, CACHE_TTL["defillama_tvl"])
        if cached is not None:
            return cached
        data = self._get(f"/v2/historicalChainTvl/{chain_name}")
        if data and isinstance(data, list):
            result = data[-90:]
            cache.set(key, result)
            return result
        return None

    def get_tvl_history_90d(self, slug: str) -> list[dict] | None:
        """获取最近90天 TVL 历史"""
        data = self.get_protocol(slug)
        if not data:
            return None
        try:
            tvl_chart = data.get("tvl", [])
            if isinstance(tvl_chart, list):
                return tvl_chart[-90:]
            return None
        except Exception:
            return None
