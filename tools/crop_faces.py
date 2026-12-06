"""从全身坐像里裁出头像（圆形头像用），位置为人工标定的脸部中心（占画高的比例）。"""
from pathlib import Path
from PIL import Image
D = Path(__file__).resolve().parent.parent / 'web' / 'img' / 'emperors'
FACE = {'洪武': .30, '永乐': .225, '洪熙': .19, '宣德': .195, '正统': .245, '成化': .25, '弘治': .31,
        '正德': .25, '嘉靖': .32, '隆庆': .26, '万历': .29, '泰昌': .25, '天启': .345}
SIDE = {'天启': .115}
for k, fy in FACE.items():
    im = Image.open(D / f'{k}.jpg'); w, h = im.size; s = SIDE.get(k, .15) * h; cx = w / 2; cy = fy * h
    im.crop((int(cx - s / 2), int(cy - s * .5), int(cx + s / 2), int(cy + s * .5))).resize((160, 160), Image.LANCZOS).save(D / f'{k}_face.jpg', quality=86)
print('ok')
