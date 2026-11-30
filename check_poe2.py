import os
import re
import xml.etree.ElementTree as ET
import requests

RSS_URL = "https://www.pathofexile.com/news/rss"
STATE_FILE = "last_seen.txt"

POE2_KEYWORDS = ["path of exile 2", "poe 2", "poe2", "1.0", "conquerors"]
PATCH_KEYWORDS = ["patch notes", "hotfix"]

WEBHOOK_NEWS = os.environ.get("DISCORD_WEBHOOK_NEWS")
WEBHOOK_PATCH = os.environ.get("DISCORD_WEBHOOK_PATCH")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")


def clean_html(text):
    return re.sub(r"<[^>]+>", "", text or "").strip()


def summarize_korean(title, content, is_patch):
    if not GEMINI_API_KEY:
        return content[:300] + ("..." if len(content) > 300 else "")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    role_text = "패치노트 핵심 변경사항" if is_patch else "공식 게임 소식 핵심 내용"
    prompt = (
        f"다음은 Path of Exile 2 공지입니다. {role_text}만 한국어로 깔끔하게 3줄 요약해 주세요.\n\n"
        f"제목: {title}\n내용: {content[:1500]}"
    )
    try:
        res = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=20,
        )
        res.raise_for_status()
        return res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return content[:300] + ("..." if len(content) > 300 else "")


def send_discord(webhook_url, title, link, summary, is_patch):
    if is_patch:
        prefix = "🛠️ [POE2 패치노트]"
        color = 3447003
    else:
        prefix = "🔥 [POE2 게임정보]"
        color = 13938487

    payload = {
        "embeds": [
            {
                "title": f"{prefix} {title}",
                "url": link,
                "description": summary,
                "color": color,
            }
        ]
    }
    res = requests.post(webhook_url, json=payload, timeout=15)
    res.raise_for_status()


def main():
    if not WEBHOOK_NEWS or not WEBHOOK_PATCH:
        raise ValueError("DISCORD_WEBHOOK_NEWS 또는 DISCORD_WEBHOOK_PATCH 시크릿이 설정되지 않았습니다.")

    headers = {"User-Agent": "POE2-News-Alert-Bot/1.0"}
    response = requests.get(RSS_URL, headers=headers, timeout=15)
    response.raise_for_status()

    root = ET.fromstring(response.content)
    items = root.findall(".//item")

    first_run = not os.path.exists(STATE_FILE)
    seen_links = set()
    if not first_run:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            seen_links = set(line.strip() for line in f if line.strip())

    all_current_links = []
    new_poe2_posts = []

    for item in items:
        title = item.findtext("title", "").strip()
        link = item.findtext("link", "").strip()
        desc = clean_html(item.findtext("description", ""))
        all_current_links.append(link)

        text_to_check = f"{title} {desc}".lower()
        is_poe2 = any(kw in text_to_check for kw in POE2_KEYWORDS)

        if is_poe2 and link not in seen_links:
            is_patch = any(kw in title.lower() for kw in PATCH_KEYWORDS)
            new_poe2_posts.append((title, link, desc, is_patch))

    posts_to_send = new_poe2_posts[:1] if first_run else list(reversed(new_poe2_posts))

    for title, link, desc, is_patch in posts_to_send:
        target_webhook = WEBHOOK_PATCH if is_patch else WEBHOOK_NEWS
        summary = summarize_korean(title, desc, is_patch)
        send_discord(target_webhook, title, link, summary, is_patch)
        print(f"전송 완료 ({'패치노트' if is_patch else '게임정보'}): {title}")

    updated_seen = list(dict.fromkeys(all_current_links + list(seen_links)))[:100]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(updated_seen))


if __name__ == "__main__":
    main()
