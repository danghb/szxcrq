"""Parse the observed Xiangcheng Gas ASP.NET pages without executing scripts."""
from datetime import date
from decimal import Decimal
from html.parser import HTMLParser
import re


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fields = {}
        self.parts = []
        self.balance_parts = []
        self.in_balance = False
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "input" and attrs.get("name"):
            self.fields[attrs["name"]] = attrs.get("value", "")
        if tag == "span" and attrs.get("id") == "lblForeheadPool":
            self.in_balance = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag == "span":
            self.in_balance = False

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)
        if self.in_balance:
            self.balance_parts.append(data)


def parse_page(html):
    page = PageParser()
    page.feed(html)
    balance_text = "".join(page.balance_parts).strip().replace(",", "")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", balance_text):
        raise ValueError("页面缺少有效余额，请重新获取用气明细链接")
    records = {}
    text = " ".join(page.parts)
    for qty, day in re.findall(r"(\d+(?:\.\d+)?)\s*m³\s*(\d{4}-\d{2}-\d{2})", text):
        date.fromisoformat(day)
        records[day] = float(Decimal(qty))
    return {
        "balance": float(Decimal(balance_text)),
        "records": dict(sorted(records.items(), reverse=True)),
        "fields": page.fields,
    }
