"""配音试音：同一段旁白用多个候选音色各读一遍，自动检查并生成试听页。

在 GitHub Actions 上运行（需要仓库密钥 OPENAI_API_KEY），产出：
  out/voices/<编号>.mp3         试音音频（流程会上传到 Release “voice-samples”）
  data/voice_report.json        各音色的客观指标
  web/voices.html               试听页（发布后在 /voices.html）

客观指标（只能辅助，音色好不好听要靠耳朵）：
  忠实度  用 whisper-1 把音频转回文字，与原稿逐字比对，读错、漏读、多读都会拉低
  多出字  转写比原稿多出的字数比例，模型擅自加话时会升高
  语速    每分钟汉字数，纪录片旁白通常在 200～260
  停顿    0.35 秒以上的停顿次数
  响度    EBU R128 综合响度（LUFS）
"""
import difflib
import html
import json
import os
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "web"))
import tts  # noqa: E402
OUT = ROOT / "out" / "voices"
OUT.mkdir(parents=True, exist_ok=True)
CFG = tts.load_cfg()
STORY = json.loads((ROOT / "web" / "story.json").read_text(encoding="utf-8"))

CANDIDATES = [
    # (编号, 模型, 音色, 说明)；男声 / 女声只是大致听感
    ("mini-cedar", "gpt-4o-mini-tts", "cedar", "官方推荐的高质量音色，男声"),
    ("mini-marin", "gpt-4o-mini-tts", "marin", "官方推荐的高质量音色，女声"),
    ("mini-onyx", "gpt-4o-mini-tts", "onyx", "低沉男声"),
    ("mini-ash", "gpt-4o-mini-tts", "ash", "男声"),
    ("mini-ballad", "gpt-4o-mini-tts", "ballad", "男声"),
    ("mini-echo", "gpt-4o-mini-tts", "echo", "男声"),
    ("mini-verse", "gpt-4o-mini-tts", "verse", "男声"),
    ("mini-fable", "gpt-4o-mini-tts", "fable", "男声"),
    ("mini-alloy", "gpt-4o-mini-tts", "alloy", "中性"),
    ("mini-sage", "gpt-4o-mini-tts", "sage", "女声"),
    ("mini-coral", "gpt-4o-mini-tts", "coral", "女声"),
    ("mini-nova", "gpt-4o-mini-tts", "nova", "女声"),
    ("mini-shimmer", "gpt-4o-mini-tts", "shimmer", "女声"),
    ("rt-cedar", "gpt-realtime-2.1-mini", "cedar", "新一代实时模型（2027-01-06 后唯一可用），男声"),
    ("rt-ash", "gpt-realtime-2.1-mini", "ash", "新一代实时模型，男声"),
    ("rt-marin", "gpt-realtime-2.1-mini", "marin", "新一代实时模型，女声"),
    ("rt-sage", "gpt-realtime-2.1-mini", "sage", "新一代实时模型，女声"),
]


# 第 1 轮：全部音色海选；第 2 轮（决选）：第 1 轮综合分前几名 + 实时模型，换三段新文字，AI 听感评三次取平均
ROUND = 2
FINALISTS = [
    ("final-verse", "gpt-4o-mini-tts", "verse", "第 1 轮综合第 1"),
    ("final-echo", "gpt-4o-mini-tts", "echo", "第 1 轮综合第 2"),
    ("final-marin", "gpt-4o-mini-tts", "marin", "第 1 轮综合第 3，官方推荐"),
    ("final-cedar", "gpt-4o-mini-tts", "cedar", "第 1 轮综合第 4，官方推荐"),
    ("final-rt-cedar", "gpt-realtime-2.1-mini", "cedar", "实时模型中最好；2027-01-06 后补录只能用它"),
]
JUDGE_TIMES = 3 if ROUND == 2 else 1


def pick_text():
    segs = [(f"c{ci:02d}_s{si:02d}", s["text"]) for ci, c in enumerate(STORY["chapters"], 1) for si, s in enumerate(c["segs"], 1)]
    find = lambda kw: next(t for k, t in segs if kw in t)
    if ROUND == 2:  # 战役、人名地名密集、数字多的段落
        return [find("鄱阳湖决战"), find("号称五十万"), find("宦官郑和率领")]
    return [segs[0][1], find("十岁的万历皇帝即位"), find("煤山")]


PARTS = pick_text()
TEXT = "".join(PARTS)
HAN = lambda s: [c for c in s if "\u4e00" <= c <= "\u9fff"]

log_lines = []


def log(*a):
    line = tts.redact(" ".join(str(x) for x in a))
    print(line, flush=True)
    log_lines.append(line)


def ffmetrics(path):
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                               capture_output=True, text=True).stdout.strip() or 0)
    sd = subprocess.run(["ffmpeg", "-i", str(path), "-af", "silencedetect=noise=-38dB:d=0.35", "-f", "null", "-"],
                        capture_output=True, text=True).stderr
    pauses = [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", sd)]
    eb = subprocess.run(["ffmpeg", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", eb)
    peak = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", eb)
    return {"duration": round(dur, 1), "pauses": len(pauses), "longest_pause": round(max(pauses), 2) if pauses else 0,
            "lufs": float(lufs[-1]) if lufs else None, "peak": float(peak[-1]) if peak else None}


NUM = set("〇零一二两三四五六七八九十百千万亿0123456789")


def pinyin_seq(text):
    """去掉标点和数字后转成不带声调的拼音。识别结果常把同音字、繁体字、阿拉伯数字写得和原稿不同，比拼音才公平。"""
    from pypinyin import lazy_pinyin
    chars = [c for c in text if "一" <= c <= "鿿" and c not in NUM]
    return chars, lazy_pinyin("".join(chars))


def fidelity(client, path):
    with open(path, "rb") as f:
        r = client.audio.transcriptions.create(model="gpt-4o-transcribe", file=f, language="zh", response_format="json")
    heard = r.text
    ca, a = pinyin_seq(TEXT)
    cb, b = pinyin_seq(heard)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    matched = sum(m.size for m in sm.get_matching_blocks())
    diffs = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "equal" and len(diffs) < 12:
            diffs.append(f"{''.join(ca[i1:i2]) or '∅'}({' '.join(a[i1:i2])})→{''.join(cb[j1:j2]) or '∅'}({' '.join(b[j1:j2])})")
    return {"faithful": round(matched / len(a), 3), "extra": round(max(0, len(b) - matched) / len(a), 3),
            "heard": heard, "diffs": diffs}


JUDGE = """你是资深的中文纪录片配音导演。下面是一段中文历史纪录片旁白的试音，原稿如下：
「{text}」
请认真听音频，从以下方面打分（1～10 分，10 分最好），只输出一个 JSON 对象，不要输出其他文字：
{{"mandarin": 普通话标准度（声调、字音是否准确）,
 "accent": 外国口音或翻译腔的程度（10 = 完全没有，1 = 很重）,
 "natural": 音色是否自然、不怪异、不机械,
 "rhythm": 节奏、停顿、语速是否得当,
 "fit": 是否适合庄重的历史纪录片旁白,
 "misread": ["读错或读得含糊的字词，最多 8 个，没有就给空数组"],
 "comment": "一句话评价，30 字以内"}}"""


def judge(client, path):
    import base64
    data = base64.b64encode(path.read_bytes()).decode()
    r = client.chat.completions.create(
        model="gpt-audio-1.5", modalities=["text"],
        messages=[{"role": "user", "content": [
            {"type": "text", "text": JUDGE.format(text=TEXT)},
            {"type": "input_audio", "input_audio": {"data": data, "format": "mp3"}}]}])
    txt = r.choices[0].message.content or ""
    m = re.search(r"\{.*\}", txt, re.S)
    j = json.loads(m.group(0))
    keys = ["mandarin", "accent", "natural", "rhythm", "fit"]
    j["avg"] = round(sum(float(j[k]) for k in keys) / len(keys), 1)
    return j


def main():
    from openai import OpenAI
    tts.clean_key()
    client = OpenAI()
    results = []
    for cid, model, voice, note in (FINALISTS if ROUND == 2 else CANDIDATES):
        path = OUT / f"{cid}.mp3"
        res = {"id": cid, "model": model, "voice": voice, "note": note}
        log(f"== {cid}: {model} / {voice}")
        try:
            t0 = time.time()
            kinds = tts.speak(client, CFG, TEXT, path, voice=voice, model=model)
            if kinds:
                log("   实时接口事件：", kinds)
            res["gen_seconds"] = round(time.time() - t0, 1)
            res.update(ffmetrics(path))  # 响度是原始值
            tts.normalize(path)          # 试听前统一响度，避免“声音大就显得好”
            res["rate"] = round(len(HAN(TEXT)) / (res["duration"] / 60)) if res["duration"] else None
            res.update(fidelity(client, path))
            try:
                js = []
                for _ in range(JUDGE_TIMES):
                    try:
                        js.append(judge(client, path))
                    except Exception as e:  # 单次解析失败不影响其他次
                        log("   AI 听感一次失败：", tts.redact(e))
                if not js:
                    raise RuntimeError("AI 听感全部失败")
                keys = ["mandarin", "accent", "natural", "rhythm", "fit", "avg"]
                res["judge"] = {k: round(sum(float(j[k]) for j in js) / len(js), 1) for k in keys}
                res["judge"]["misread"] = sorted({w for j in js for w in (j.get("misread") or [])})
                res["judge"]["comment"] = " / ".join(j.get("comment", "") for j in js)
                res["judge"]["times"] = len(js)
                log(f"   AI 听感（{len(js)} 次平均）：{res['judge']}")
            except Exception as e:
                res["judge_error"] = tts.redact(f"{type(e).__name__}: {e}")[:300]
                log("   AI 听感失败：", res["judge_error"])
            log(f"   忠实度 {res['faithful']:.1%}  多出 {res['extra']:.1%}  时长 {res['duration']}s  语速 {res['rate']}字/分  停顿 {res['pauses']}  响度 {res['lufs']} LUFS")
            if res["diffs"]:
                log("   差异：", "；".join(res["diffs"]))
        except Exception as e:
            res["error"] = tts.redact(f"{type(e).__name__}: {e}")[:600]
            log("   失败：", res["error"])
            log(traceback.format_exc()[-1500:])  # log() 会抹掉密钥
        results.append(res)

    ok = [r for r in results if "error" not in r]
    # 客观初筛：忠实度 ≥ 97%、没有擅自加话、语速在 190～280 之间
    for r in ok:
        jg = r.get("judge") or {}
        r["pass"] = (r["faithful"] >= 0.96 and r["extra"] <= 0.04 and 170 <= (r["rate"] or 0) <= 270
                     and float(jg.get("accent", 0)) >= 7 and float(jg.get("mandarin", 0)) >= 7)
        # 综合分：AI 听感均分（满分 10）占 60%，读音忠实度占 40%
        r["score"] = round(0.6 * float(jg.get("avg", 0)) + 0.4 * 10 * r["faithful"], 2)
    results.sort(key=lambda r: -(r.get("score") or -1))
    report = {"round": ROUND, "text": TEXT, "parts": PARTS, "instructions": CFG["instructions"],
              "generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "results": results}
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "voice_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "data" / "voice_audition.log").write_text("\n".join(log_lines), encoding="utf-8")
    write_page(report)


def table_rows(results, e):
    rows = []
    for r in results:
        if "error" in r:
            rows.append(f"<tr class='bad'><td><b>{e(r['voice'])}</b><small>{e(r['model'])}</small></td><td colspan='5'>生成失败：{e(r['error'][:160])}</td></tr>")
            continue
        tag = "<span class='ok'>各项通过</span>" if r.get("pass") else "<span class='warn'>有短板，见下方</span>"
        jg = r.get("judge") or {}
        jtxt = (f"{jg.get('avg')}<small>普通话 {jg.get('mandarin')} · 无口音 {jg.get('accent')} · 自然 {jg.get('natural')} · 节奏 {jg.get('rhythm')} · 适配 {jg.get('fit')}</small><small>{e(str(jg.get('comment','')))}</small>"
                if jg else f"—<small>{e(r.get('judge_error',''))}</small>")
        mis = "、".join(map(str, jg.get("misread", []) or [])) if jg else ""
        rows.append(f"""<tr><td><b>{e(r['voice'])}</b><small>{e(r['model'])}</small><small>{e(r['note'])}</small>{tag}</td>
<td><audio controls preload="none" src="voices/{e(r['id'])}.mp3"></audio></td>
<td>{jtxt}</td><td>{r['faithful']:.1%}<small>多出 {r['extra']:.1%}</small></td><td>{r['rate']}<small>字/分</small></td>
<td>{r['pauses']}<small>最长 {r['longest_pause']}s</small></td></tr>
<tr class='df'><td colspan='6'>综合 {r.get('score')} 分 · AI 听出的问题字：{e(mis or '无')} · 拼音比对差异：{e('；'.join(r['diffs']) or '无')}</td></tr>""")
    return rows


HEAD = '<tr class="hd"><td>音色</td><td>试听</td><td>AI 听感</td><td>读音忠实度</td><td>语速</td><td>停顿</td></tr>'


def write_page(rep, round1=None, chosen=None):
    e = html.escape
    rows = table_rows(rep["results"], e)
    page = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>配音试音 · 明朝兴衰图鉴</title><style>
@font-face{{font-family:"Ming Serif";src:url(fonts/ming-serif-500.woff) format("woff");font-weight:400 500}}
@font-face{{font-family:"Ming Serif";src:url(fonts/ming-serif-700.woff) format("woff");font-weight:600 900}}
body{{margin:0;background:#1d1613;color:#efe4cf;font-family:"Ming Serif","Noto Serif SC","Songti SC",serif;line-height:1.7}}
main{{max-width:1080px;margin:0 auto;padding:28px 18px 60px}}h1{{margin:0;font-size:30px;letter-spacing:.1em}}h2{{color:#c9a25a;font-size:17px;margin:26px 0 8px;letter-spacing:.1em}}
p,li{{color:#d9c8aa;font-size:15px}}.txt{{background:#2a201b;border-left:3px solid #c9a25a;padding:10px 14px;font-size:15px}}
table{{width:100%;border-collapse:collapse;margin-top:8px}}td{{border-top:1px solid #4a3a30;padding:10px 8px;vertical-align:middle;font-size:15px}}
td small{{display:block;color:#b9a88f;font-size:12.5px}}td b{{font-size:18px}}audio{{width:100%;min-width:220px}}
tr.hd td{{color:#c9a25a;font-size:13px}}tr.df td{{border-top:0;padding-top:0;color:#8f7f6a;font-size:13px}}tr.bad td{{color:#e08b7d}}
.ok,.warn{{display:inline-block;margin-top:4px;font-size:12px;padding:0 8px;border-radius:2px}}.ok{{background:#2f4a2a;color:#cfe8c2}}.warn{{background:#5a1f18;color:#f2c9b8}}
@media(max-width:700px){{table,tbody,tr,td{{display:block}}td{{border:0;padding:4px 0}}tr{{border-top:1px solid #4a3a30;padding:10px 0}}tr.df{{border:0}}}}
a{{color:#c9a25a}}</style></head><body><main>
<h1>配音试音{'（决选）' if rep.get('round') == 2 else ''}</h1><p>同一段旁白，用不同音色各读一遍。{'这是决选轮：第 1 轮 17 个音色里综合分最高的几个，换了三段更难读的文字，AI 听感评三次取平均。' if rep.get('round') == 2 else ''}请戴耳机听，挑一个最像纪录片旁白、听着最舒服的。生成时间：{e(rep['generated'])}</p>
<h2>试读的文字</h2><div class="txt">{''.join(f'<p>{e(x)}</p>' for x in rep['parts'])}</div>
<h2>朗读要求</h2><div class="txt"><p>{e(rep['instructions'])}</p></div>
{f'<div class="txt"><p><b>已选定：{e(chosen)}</b>。正式配音用它生成。想换成别的音色，告诉我名字即可，会自动全部重录。</p></div>' if chosen else ''}
<h2>候选音色（按综合分排序）</h2><table>{HEAD}{''.join(rows)}</table>
{f"<h2>第 1 轮海选（17 个音色，另一段文字）</h2><table>{HEAD}{''.join(table_rows(round1['results'], e))}</table>" if round1 else ''}
<h2>指标怎么看</h2><ul>
<li><b>AI 听感</b>：让能“听”音频的模型 gpt-audio-1.5 扮演配音导演，按普通话标准度、有无外国口音、音色是否自然、节奏、是否适合纪录片打分。它是参考，最终以你的耳朵为准。</li>
<li><b>读音忠实度</b>：用 gpt-4o-transcribe 把音频转回文字，转成拼音后和原稿逐字比对（比拼音是为了不把识别时写成同音字、繁体字算作读错）。低于 96% 通常有读错或漏读，看下方“拼音比对差异”。</li>
<li><b>多出</b>：转写比原稿多出的字。实时模型偶尔会擅自加话，这一项高就不能用。</li>
<li><b>语速</b>：每分钟读多少个汉字。纪录片旁白一般在 200～260。</li>
<li><b>停顿</b>：0.35 秒以上的停顿次数，太少显得赶，太多显得拖。</li>
<li><b>音量</b>：试听文件和正式配音都统一调到 -16 LUFS，不会因为声音大而显得更好。</li></ul>
<p><a href="./">← 回到明朝兴衰图鉴</a></p></main></body></html>"""
    (ROOT / "web" / "voices.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
