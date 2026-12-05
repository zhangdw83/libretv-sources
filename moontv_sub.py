#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 LibreTV 格式的 sources.json 转成 MoonTV 订阅文件 moontv-sub.txt。

MoonTV 后台的「配置订阅」会请求该文件，把正文直接交给 bs58.decode()，
因此正文必须是纯 base58、不能带任何换行或空白（结尾换行也会导致解码失败）。
"""

import json
import sys

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58encode(data: bytes) -> str:
    n = int.from_bytes(data, "big")
    out = ""
    while n > 0:
        n, r = divmod(n, 58)
        out = ALPHABET[r] + out
    pad = 0
    for b in data:
        if b == 0:
            pad += 1
        else:
            break
    return ALPHABET[0] * pad + out


def build_config(data: dict) -> dict:
    api_site = {}
    idx = 0
    for item in data.get("sources", []):
        if item.get("isAdult"):
            continue
        idx += 1
        entry = {"api": item["url"], "name": item["name"]}
        if item.get("detail"):
            entry["detail"] = item["detail"]
        api_site["s%02d" % idx] = entry
    return {"cache_time": 7200, "api_site": api_site}


def main() -> int:
    src = sys.argv[1] if len(sys.argv) > 1 else "sources.json"
    dst = sys.argv[2] if len(sys.argv) > 2 else "moontv-sub.txt"

    with open(src, "r", encoding="utf-8") as f:
        data = json.load(f)

    config = build_config(data)
    text = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
    encoded = b58encode(text.encode("utf-8"))

    # newline="" 保证在 Windows / Linux 上都不写入结尾换行
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write(encoded)

    raw = open(dst, "rb").read()
    if b"\n" in raw or b"\r" in raw:
        raise SystemExit("错误：%s 含换行，MoonTV 会解码失败" % dst)

    print(
        "已生成 %s：%d 个点播源，base58 长度 %d 字符，%d 字节，无换行"
        % (dst, len(config["api_site"]), len(encoded), len(raw))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
