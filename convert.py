#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LibreTV 源自动同步脚本
从 MoonTV/LunaTV 聚合仓拉取配置 -> 转成 LibreTV-SourceList 格式 -> 写成本地静态 JSON

用法（在群晖上，用 docker 跑，不需要装 python）：
  docker run --rm -v /volume1/docker/libretv/sub:/out python:3-alpine python /out/convert.py

可选环境变量：
  UPSTREAM=上游 JSON 地址
  OUT_DIR=输出根目录（默认 /out），结果写到 OUT_DIR/public/sources.json
  EXCLUDE_ADULT=1 过滤成人源（默认 1，家庭用别关）
  LIVE_URL=附加的直播源 m3u 地址，留空则不附加
"""

import json
import os
import re
import sys
import time
import urllib.request

UPSTREAM = os.environ.get(
    "UPSTREAM",
    "https://raw.githubusercontent.com/smallmain/moontv-aggr-config/main/lite.json",
)
OUT_DIR = os.environ.get("OUT_DIR", "/out")
EXCLUDE_ADULT = os.environ.get("EXCLUDE_ADULT", "1") == "1"
LIVE_URL = os.environ.get("LIVE_URL", "https://iptv-org.github.io/iptv/countries/cn.m3u")

PUBLIC_DIR = os.path.join(OUT_DIR, "public")
OUT_JSON = os.path.join(PUBLIC_DIR, "sources.json")
LOG_FILE = os.path.join(OUT_DIR, "last-run.log")

ADULT_PAT = re.compile(r"🔞|成人|里番|无码|福利|约炮|色情")


def log(msg):
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line)


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "libretv-sync/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8-sig", errors="replace")


def looks_like_cms(url):
    return isinstance(url, str) and url.startswith("http") and (
        "/api.php/provide/vod" in url or "/provide/vod" in url
    )


def collect(payload):
    """兼容 MoonTV/LunaTV(api_site)、TVBox(sites)、以及已经转好的 sources"""
    out = []

    def push(name, url, detail=""):
        if not url or not url.startswith("http"):
            return
        out.append(
            {
                "name": (name or "未命名").strip(),
                "url": url.strip().rstrip("\\"),
                "detail": (detail or "").strip(),
            }
        )

    if isinstance(payload, dict):
        api_site = payload.get("api_site")
        if isinstance(api_site, dict):
            for key, v in api_site.items():
                if not isinstance(v, dict):
                    continue
                push(v.get("name") or key, v.get("api") or v.get("url"), v.get("detail"))

        for key in ("sources", "api_sites", "list"):
            arr = payload.get(key)
            if isinstance(arr, list):
                for s in arr:
                    if isinstance(s, dict):
                        push(s.get("name"), s.get("url") or s.get("api"), s.get("detail"))

        sites = payload.get("sites")
        if isinstance(sites, list):
            for s in sites:
                if not isinstance(s, dict):
                    continue
                url = s.get("api") or s.get("url") or ""
                if looks_like_cms(url):
                    push(s.get("name") or s.get("key"), url, s.get("detail"))

    elif isinstance(payload, list):
        for s in payload:
            if isinstance(s, dict):
                push(s.get("name"), s.get("url") or s.get("api"), s.get("detail"))

    return out


def main():
    log("开始同步：%s" % UPSTREAM)
    try:
        raw = fetch(UPSTREAM)
        payload = json.loads(raw)
    except Exception as e:
        log("拉取或解析失败，保留上一份配置：%s" % e)
        return 1

    items = collect(payload)
    if not items:
        log("上游没有解析出任何源，保留上一份配置")
        return 1

    # 先按 URL 去重，再按“去掉表情/空格后的名字”去重（同名多为同一源的不同镜像）
    # 同名时优先 https、再优先地址短的，避免把可用源换成一个挂掉的镜像
    def norm_name(n):
        return re.sub(r"[^\w\u4e00-\u9fa5]", "", n or "").lower()

    def quality(s):
        return (1 if s["url"].startswith("https") else 0, -len(s["url"]))

    seen_url, best, skipped_adult = set(), {}, 0
    for s in items:
        url = s["url"]
        if url in seen_url:
            continue
        if EXCLUDE_ADULT and ADULT_PAT.search(s["name"]):
            skipped_adult += 1
            continue
        seen_url.add(url)
        key = norm_name(s["name"]) or url
        if key not in best or quality(s) > quality(best[key]):
            best[key] = s

    sources = [
        {
            "name": s["name"],
            "url": s["url"],
            "detail": s["detail"],
            "isAdult": bool(ADULT_PAT.search(s["name"])),
        }
        for s in best.values()
    ]

    sources.sort(key=lambda x: x["name"])

    result = {
        "name": "自动同步源（群晖）",
        "version": 2,
        "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "sources": sources,
    }
    if LIVE_URL:
        result["liveSources"] = [{"name": "IPTV 国内频道", "url": LIVE_URL}]

    os.makedirs(PUBLIC_DIR, exist_ok=True)
    tmp = OUT_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    os.replace(tmp, OUT_JSON)

    log(
        "完成：解析 %d 个，写入 %d 个，过滤成人/重复 %d 个"
        % (len(items), len(sources), skipped_adult)
    )
    return 0


if __name__ == "__main__":
    code = main()
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("[%s] exit=%d\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), code))
    except Exception:
        pass
    sys.exit(code)
#（注：内容由AI生成）
