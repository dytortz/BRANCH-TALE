"""D7：只解析 urlencoded 表单，不引入 python-multipart。

作者端没有文件上传，`application/x-www-form-urlencoded` 用标准库就够：
parse_qs 负责 %xx 与 '+' 解码，keep_blank_values 保留空字段（清空正文要用）。
"""
from __future__ import annotations

from urllib.parse import parse_qs

from starlette.requests import Request


async def read_form(request: Request) -> dict[str, str]:
    body = await request.body()
    parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    out: dict[str, str] = {}
    for key, values in parsed.items():
        value = values[-1].replace("\r\n", "\n").strip()
        out[key] = value
    return out