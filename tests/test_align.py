"""检查 gen_audio.align：识别结果有错字、数字读法不同、繁体时，时间仍能落在合理位置。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'web'))
from gen_audio import align

text = '1572年，十岁的万历皇帝即位，首辅张居正主持朝政。他推行考成法。'
# 模拟识别：数字读成汉字、“历”识别成繁体“曆”、标点不同，每个字 0.25 秒
heard = '一五七二年十岁的万曆皇帝即位首辅张居正主持朝政他推行考成法'
words = [(c, i * 0.25, i * 0.25 + 0.25) for i, c in enumerate(heard)]
t, ratio = align(text, words, duration=len(heard) * 0.25 + 0.3)
assert len(t) == len(text) + 1
assert all(b >= a for a, b in zip(t, t[1:])), '时间必须单调不减'
i = text.index('张居正'); j = heard.index('张居正')
assert abs(t[i] - j * 0.25) < 0.01, (t[i], j * 0.25)
k = text.index('考成法'); assert abs(t[k] - heard.index('考成法') * 0.25) < 0.01
assert 0.8 < ratio < 1.0, ratio
assert t[-1] >= t[-2]
print('align ok, 对上', f'{ratio:.0%}', '张居正 @', t[i], 's')
