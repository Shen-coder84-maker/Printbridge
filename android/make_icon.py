#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
生成应用图标（仓库不存放二进制图片）。
产出：android/app/src/main/res/drawable/ic_app.png
依赖：pip install pillow
"""
import os

from PIL import Image, ImageDraw

S = 512
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "app", "src", "main", "res", "drawable", "ic_app.png")


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # 圆角渐变底
    grad = Image.new("RGB", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / S
        r = int(0x2F + (0x5A - 0x2F) * t)
        g = int(0x6D + (0xA0 - 0x6D) * t)
        b = int(0xF6 + (0xFF - 0xF6) * t)
        gd.line([(0, y), (S, y)], fill=(r, g, b))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.22), fill=255)
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    w = S
    # 打印机机身 + 进纸 + 出纸 + 纸上的字线
    d.rounded_rectangle([w * 0.20, w * 0.34, w * 0.80, w * 0.62], radius=int(w * 0.06),
                        fill=(255, 255, 255, 255))
    d.rounded_rectangle([w * 0.28, w * 0.20, w * 0.72, w * 0.38], radius=int(w * 0.03),
                        fill=(255, 255, 255, 235))
    d.rounded_rectangle([w * 0.28, w * 0.54, w * 0.72, w * 0.80], radius=int(w * 0.03),
                        fill=(255, 255, 255, 255))
    for i, yy in enumerate([0.60, 0.67, 0.74]):
        d.rounded_rectangle([w * 0.34, w * yy, w * (0.66 - i * 0.06), w * (yy + 0.028)],
                            radius=int(w * 0.012), fill=(0x2F, 0x6D, 0xF6, 255))

    img.save(OUT)
    print("图标已生成：", OUT, img.size)


if __name__ == "__main__":
    main()
