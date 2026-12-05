#!/usr/bin/env python3
"""
Robert J. Shiller のデータ（shillerdata.com）— S&P 500 の株価と12ヶ月利益の月次表
----------------------------------------------------
https://shillerdata.com/ の ie_data.xls。無料・APIキー不要。

multpl.com が 2026-11-24 から接続を受け付けなくなったため、PER の取得元をこちらに移した。
multpl の実績PERも同じ Shiller の表（S&P 500 の報告利益ベース）が元になっている。

- ファイルの置き場所（URL）は更新のたびに変わるので、毎回トップページのリンクから探す。
- 利益（E）は決算が出そろうまで2〜3ヶ月遅れる。E がある月だけを「確定」として返し、
  それより後の月は株価だけを返す（PER を推測で埋めない。推定値は呼び出し側が明示して作る）。
- 株価（P）はその月の日次終値の平均。最新月は月の途中までの平均。
"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import http_get  # noqa: E402

PAGE = "https://shillerdata.com/"
UA_WEB = "Mozilla/5.0 (compatible; macro-monitor/1.0)"
SOURCE_NAME = "Robert J. Shiller — U.S. Stock Markets 1871-Present（ie_data.xls）"


def _ym(x):
    """Shiller の日付 2026.1 / 2026.10 / 2026.01 → '2026-10' など。

    セルは数値で入っているので 2026.10 が 2026.1 になる。小数部を2桁に直して月を取る。
    """
    y = int(x)
    m = int(round((x - y) * 100))
    if not 1 <= m <= 12:
        raise ValueError(f"日付を読めません: {x}")
    return f"{y:04d}-{m:02d}"


def fetch_pe(cache_dir=None, use_cache=True, max_age_hours=12):
    """S&P 500 の実績PER（株価 ÷ 過去12ヶ月の報告利益）を月次で返す。

    戻り値: {"monthly": [{"d": "1871-01", "v": 11.1, "p": 4.44, "e": 0.4}, ...],  # E がある月だけ・古い順
             "prices": [{"d": "2026-12", "p": 7405.98}, ...],                     # E がまだ無い月の株価
             "latest": {"d": 最新の確定月, "v": PER},
             "source": {...}}
    """
    page, _ = http_get(PAGE, "shiller_page.html", cache_dir=cache_dir, use_cache=use_cache,
                       max_age_hours=max_age_hours, ua=UA_WEB)
    m = re.search(r'href="([^"]*ie_data\.xls[^"]*)"', page.decode("utf-8", "replace"))
    if not m:
        raise RuntimeError(f"shillerdata.com に ie_data.xls へのリンクが見つかりません: {PAGE}")
    url = m.group(1).replace("&amp;", "&")
    url = "https:" + url if url.startswith("//") else url
    body, meta = http_get(url, "shiller_ie_data.xls", cache_dir=cache_dir, use_cache=use_cache,
                          max_age_hours=max_age_hours, ua=UA_WEB)
    try:
        import xlrd
    except ImportError as e:
        raise RuntimeError("Shiller の .xls を読むには xlrd が必要です（pip install xlrd）") from e
    sheet = xlrd.open_workbook(file_contents=body).sheet_by_name("Data")

    # 見出し行（Date / P / D / E）の位置を確かめる。表の形が変わったら黙って読まずに止める
    head = next((i for i in range(min(20, sheet.nrows))
                 if [str(c).strip() for c in sheet.row_values(i)[:4]] == ["Date", "P", "D", "E"]), None)
    if head is None:
        raise RuntimeError("Shiller の表の見出し（Date, P, D, E）が見つかりません。表の形が変わった可能性があります")

    monthly, prices = [], []
    for i in range(head + 1, sheet.nrows):
        row = sheet.row_values(i)
        if not isinstance(row[0], float):
            continue
        d = _ym(row[0])
        p = row[1] if isinstance(row[1], float) else None
        e = row[3] if isinstance(row[3], float) else None
        if p is None:
            continue
        if e and e > 0:
            monthly.append({"d": d, "v": round(p / e, 2), "p": round(p, 2), "e": round(e, 4)})
        else:
            prices.append({"d": d, "p": round(p, 2)})
    if len(monthly) < 1500 or any(o["v"] <= 0 for o in monthly):
        raise RuntimeError(f"Shiller の表から読めたPERが少なすぎます（{len(monthly)}ヶ月）")
    prices = [o for o in prices if o["d"] > monthly[-1]["d"]]
    return {
        "monthly": monthly,
        "prices": prices,
        "latest": {"d": monthly[-1]["d"], "v": monthly[-1]["v"]},
        "source": {"name": SOURCE_NAME, "url": url, "page": PAGE,
                   "retrievedAt": meta.get("retrievedAt"), "cached": meta.get("cached"),
                   "stale": meta.get("stale", False)},
    }


if __name__ == "__main__":
    r = fetch_pe()
    print(len(r["monthly"]), "ヶ月", r["monthly"][0], "…", r["monthly"][-3:])
    print("利益がまだ無い月:", r["prices"])
