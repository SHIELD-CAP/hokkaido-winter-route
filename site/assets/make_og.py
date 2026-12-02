#!/usr/bin/env python3
"""生成分享卡片图 og.png（1200×630）：链接发到社交软件时显示的那张图，写着页面名称和制作者。
用法：python3 assets/make_og.py（需要 Pillow 和 Noto Sans CJK 字体）。build.py 把 assets/og.png 复制进 dist/。"""
import pathlib
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
FONT_DIR = '/usr/share/fonts/opentype/noto/'
SC = 2   # Noto Sans CJK 字体集里简体中文的序号


def font(weight, size):
    return ImageFont.truetype(FONT_DIR + f'NotoSansCJK-{weight}.ttc', size, index=SC)


img = Image.new('RGB', (W, H), '#f3f4f6')
d = ImageDraw.Draw(img)
# 上方一条深蓝色带，下方留白：在浅色和深色的聊天背景里都看得清
d.rectangle([0, 0, W, 14], fill='#185fa5')
x0 = 72
d.text((x0, 78), '北海道冬季路线出行参考', font=font('Bold', 72), fill='#1f2328')
d.text((x0, 182), '札幌出发的一日游（旭山动物园、美瑛、白金青池）', font=font('Medium', 34), fill='#4b545d')
d.text((x0, 230), '小樽—札幌—新千岁机场', font=font('Medium', 34), fill='#4b545d')
d.text((x0, 300), '按气象厅和数值模式的公开数据，打开时实时判级', font=font('Regular', 30), fill='#4b545d')
# 四个等级的色块（和网页上的颜色一致）
lv = [('#111111', '交通瘫痪'), ('#d93025', '不宜出行'), ('#e37400', '要注意'), ('#188038', '没有触发规则')]
x = x0
for c, t in lv:
    d.rounded_rectangle([x, 372, x + 34, 406], radius=8, fill=c)
    d.text((x + 46, 368), t, font=font('Medium', 28), fill='#4b545d')
    x += 46 + d.textlength(t, font=font('Medium', 28)) + 40
# 署名
d.line([x0, 470, W - x0, 470], fill='#dfe3e8', width=2)
lab = font('Medium', 30)
d.text((x0, 540), '制作', font=lab, fill='#66707a', anchor='ls')
d.text((x0 + d.textlength('制作', font=lab) + 18, 540), 'Mockingjay', font=font('Bold', 46), fill='#185fa5', anchor='ls')
d.text((x0, 590), 'hokkaido-winter-route.netlify.app', font=lab, fill='#4b545d', anchor='ls')
out = pathlib.Path(__file__).with_name('og.png')
img.save(out, optimize=True)
print(out, out.stat().st_size, 'bytes')
