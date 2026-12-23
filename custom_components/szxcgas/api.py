"""Read-only client for the captured Xiangcheng Gas account page."""
import asyncio
import calendar
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import aiohttp

from .parser import parse_page

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def validate_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme not in ("http", "https")
        or parsed.hostname not in ("www.szxcgas.com", "szxcgas.com")
        or parsed.username or parsed.password or parsed.fragment
        or parsed.path != "/Template1/WebForm/IotChargeRecordList.aspx"
        or not {"CustomerGuid", "CustomerID"}.issubset(parse_qs(parsed.query))):
        raise ValueError("请填写相城燃气用气明细页面的完整链接")
    return url


class GasClient:
    def __init__(self, session, url, proxy="", proxy_username="", proxy_password="",
                 tier1_limit=400, tier2_limit=1000, tier1_price=3.02,
                 tier2_price=3.62, tier3_price=4.53):
        self.session = session
        self.url = validate_url(url.strip())
        self.proxy = proxy.strip() or None
        if self.proxy and urlsplit(self.proxy).scheme not in ("http", "https"):
            raise ValueError("代理地址应为 http://服务器:端口")
        self.auth = aiohttp.BasicAuth(proxy_username, proxy_password) if proxy_username else None
        self.tier1_limit = float(tier1_limit)
        self.tier2_limit = float(tier2_limit)
        self.tier1_price = float(tier1_price)
        self.tier2_price = float(tier2_price)
        self.tier3_price = float(tier3_price)
        if not (0 < self.tier1_limit < self.tier2_limit):
            raise ValueError("阶梯用量阈值必须递增")
        if min(self.tier1_price, self.tier2_price, self.tier3_price) < 0:
            raise ValueError("阶梯单价不能为负数")

    def _annual_cost(self, usage):
        first = min(usage, self.tier1_limit)
        second = min(max(usage - self.tier1_limit, 0), self.tier2_limit - self.tier1_limit)
        third = max(usage - self.tier2_limit, 0)
        return round(first * self.tier1_price + second * self.tier2_price + third * self.tier3_price, 2)

    async def _request(self, method, data=None):
        try:
            async with self.session.request(
                method, self.url, data=data,
                headers={"User-Agent": USER_AGENT},
                proxy=self.proxy, proxy_auth=self.auth,
                timeout=aiohttp.ClientTimeout(total=30),
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    raise ValueError(f"燃气页面返回 HTTP {response.status}")
                return await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise ValueError("无法连接燃气网站，请检查网络和代理") from None

    async def snapshot(self, today=None):
        today = today or date.today()
        start = today.replace(month=1, day=1)
        end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
        initial = parse_page(await self._request("GET"))
        fields = {k: v for k, v in initial["fields"].items() if k.startswith("__")}
        if "__VIEWSTATE" not in fields:
            raise ValueError("燃气页面结构已变化，缺少日期查询表单")
        fields.update(showDatePickerStart=start.isoformat(), showDatePickerEnd=end.isoformat(), btnSearch="确定")
        result = parse_page(await self._request("POST", fields))
        records = result["records"]
        latest = next(iter(records), None)
        month_records = {k: v for k, v in records.items() if k.startswith(today.strftime("%Y-%m-"))}
        annual_usage = float(sum((Decimal(str(v)) for k, v in records.items()
                                  if k.startswith(today.strftime("%Y-"))), Decimal(0)))
        if annual_usage < self.tier1_limit:
            tier, next_tier_remaining = "一档", round(self.tier1_limit - annual_usage, 2)
        elif annual_usage < self.tier2_limit:
            tier, next_tier_remaining = "二档", round(self.tier2_limit - annual_usage, 2)
        else:
            tier, next_tier_remaining = "三档", None
        return {
            "balance": result["balance"],
            "records": records,
            "latest_date": latest,
            "latest_usage": records.get(latest),
            "yesterday_usage": records.get((today - timedelta(days=1)).isoformat()),
            "month_usage": float(sum((Decimal(str(v)) for v in month_records.values()), Decimal(0))) if month_records else None,
            "month": today.strftime("%Y-%m"),
            "month_record_count": len(month_records),
            "year": today.year,
            "annual_usage": round(annual_usage, 3),
            "annual_cost_estimate": self._annual_cost(annual_usage),
            "current_tier": tier,
            "next_tier_remaining": next_tier_remaining,
            "tier1_limit": self.tier1_limit,
            "tier2_limit": self.tier2_limit,
        }
