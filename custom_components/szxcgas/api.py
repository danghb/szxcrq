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
    def __init__(self, session, url, proxy="", proxy_username="", proxy_password=""):
        self.session = session
        self.url = validate_url(url.strip())
        self.proxy = proxy.strip() or None
        if self.proxy and urlsplit(self.proxy).scheme not in ("http", "https"):
            raise ValueError("代理地址应为 http://服务器:端口")
        self.auth = aiohttp.BasicAuth(proxy_username, proxy_password) if proxy_username else None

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
        first = today.replace(day=1)
        start = (first - timedelta(days=1)).replace(day=1)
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
        return {
            "balance": result["balance"],
            "records": records,
            "latest_date": latest,
            "latest_usage": records.get(latest),
            "yesterday_usage": records.get((today - timedelta(days=1)).isoformat()),
            "month_usage": float(sum((Decimal(str(v)) for v in month_records.values()), Decimal(0))) if month_records else None,
            "month": today.strftime("%Y-%m"),
            "month_record_count": len(month_records),
        }
