import json
import os
import requests
import time

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
SEEN_FILE = "seen.json"
MIN_DISCOUNT = 98  # 98% 이상 (98~99%)

CATEGORIES = {
    "아울렛": "105",
    "부티크": "107",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.musinsa.com/",
    "Origin": "https://www.musinsa.com",
}


def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_seen(seen_set):
    # 파일이 너무 커지지 않도록 최근 2,000개만 유지
    recent = list(seen_set)[-2000:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(recent, f, ensure_ascii=False, indent=2)


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "disable_web_page_preview": False,
    }
    resp = requests.post(url, json=payload, timeout=15)
    resp.raise_for_status()


def fetch_high_discount_goods(category_code):
    url = "https://api.musinsa.com/api2/dp/v1/plp/goods"
    params = {
        "gf": "A",
        "sortCode": "DISCOUNT_RATE",
        "category": category_code,
        "size": 60,
        "caller": "CATEGORY",
        "page": 1,
    }
    resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    items = data.get("data", {}).get("list", [])
    print(f"[DEBUG {category_code}] 전체 응답 개수: {len(items)}")
    if items:
        print(f"[DEBUG {category_code}] 첫 상품: {json.dumps(items[0], ensure_ascii=False)[:300]}")
    else:
        print(f"[DEBUG {category_code}] 원본 응답: {json.dumps(data, ensure_ascii=False)[:300]}")
    results = []

    for item in items:
        sale_rate = int(item.get("saleRate") or 0)
        is_sold_out = bool(item.get("isSoldOut", False))
        if sale_rate < MIN_DISCOUNT or is_sold_out:
            continue

        goods_no = str(item.get("goodsNo") or "")
        if not goods_no:
            continue

        results.append({
            "id": goods_no,
            "brand": item.get("brandName") or "",
            "name": item.get("goodsName") or "상품명 없음",
            "sale_rate": sale_rate,
            "price": int(item.get("price") or 0),
            "link": item.get("goodsLinkUrl") or f"https://www.musinsa.com/products/{goods_no}",
        })
    return results


def main():
    first_run = not os.path.exists(SEEN_FILE)
    seen = load_seen()
    new_alerts = []

    for cat_name, cat_code in CATEGORIES.items():
        try:
            goods_list = fetch_high_discount_goods(cat_code)
            print(f"[{cat_name}] {MIN_DISCOUNT}% 이상 상품 {len(goods_list)}개 조회됨")
            for g in goods_list:
                if g["id"] not in seen:
                    seen.add(g["id"])
                    new_alerts.append((cat_name, g))
        except Exception as e:
            print(f"[{cat_name}] 조회 오류: {e}")

    if new_alerts:
        # 한 번에 최대 10개씩 묶어서 전송
        for i in range(0, len(new_alerts), 10):
            chunk = new_alerts[i : i + 10]
            lines = ["🔥 무신사 98~99% 신규 초특가 알림!\n"]
            for cat_name, g in chunk:
                lines.append(
                    f"[{cat_name}] {g['sale_rate']}% | {g['price']:,}원\n"
                    f"{g['brand']} - {g['name']}\n"
                    f"{g['link']}\n"
                )
            send_telegram("\n".join(lines))
    elif first_run:
        send_telegram("✅ 무신사 아울렛·부티크 98~99% 감시 봇이 정상 시작되었습니다! 새 상품이 뜨면 바로 알려드릴게요.")

    save_seen(seen)


if __name__ == "__main__":
    for i in range(5):  # 2분 간격으로 5번 반복
        print(f"=== {i + 1}/5회차 확인 ===")
        main()
        if i < 4:
            time.sleep(120)  # 120초(2분) 대기

