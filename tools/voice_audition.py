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
    # (编号, 模型, 音色, 说明)
    ("mini-cedar", "gpt-4o-mini-tts", "cedar", "官方推荐的高质量音色之一，男声"),
    ("mini-marin", "gpt-4o-mini-tts", "marin", "官方推荐的高质量音色之一，女声"),
    ("mini-onyx", "gpt-4o-mini-tts", "onyx", "低沉男声"),
    ("mini-ash", "gpt-4o-mini-tts", "ash", "男声"),
    ("mini-echo", "gpt-4o-mini-tts", "echo", "男声"),
    ("mini-sage", "gpt-4o-mini-tts", "sage", "女声"),
    ("mini-coral", "gpt-4o-mini-tts", "coral", "女声"),
    ("mini-nova", "gpt-4o-mini-tts", "nova", "女声"),
    ("rt-cedar", "gpt-realtime-2.1-mini", "cedar", "新一代实时模型（2027 年 1 月 6 日后唯一可用的接口），男声"),
    ("rt-marin", "gpt-realtime-2.1-mini", "marin", "新一代实时模型，女声"),
]


def pick_text():
    segs = [(f"c{ci:02d}_s{si:02d}", s["text"]) for ci, c in enumerate(STORY["chapters"], 1) for si, s in enumerate(c["segs"], 1)]
    find = lambda kw: next(t for k, t in segs if kw in t)
    parts = [segs[0][1], find("十岁的万历皇帝即位"), find("煤山")]
    return parts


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


def fidelity(client, path):
    with open(path, "rb") as f:
        r = client.audio.transcriptions.create(model="whisper-1", file=f, language="zh", response_format="json")
    heard = r.text
    a, b = HAN(TEXT), HAN(heard)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    matched = sum(m.size for m in sm.get_matching_blocks())
    diffs = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "equal" and len(diffs) < 12:
            diffs.append(f"{''.join(a[i1:i2]) or '∅'}→{''.join(b[j1:j2]) or '∅'}")
    return {"faithful": round(matched / len(a), 3), "extra": round(max(0, len(b) - matched) / len(a), 3),
            "heard": heard, "diffs": diffs}


def main():
    from openai import OpenAI
    tts.clean_key()
    client = OpenAI()
    results = []
    for cid, model, voice, note in CANDIDATES:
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
        r["pass"] = r["faithful"] >= 0.97 and r["extra"] <= 0.02 and 190 <= (r["rate"] or 0) <= 280
    report = {"text": TEXT, "parts": PARTS, "instructions": CFG["instructions"],
              "generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "results": results}
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "voice_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "data" / "voice_audition.log").write_text("\n".join(log_lines), encoding="utf-8")
    write_page(report)


def write_page(rep):
    e = html.escape
    rows = []
    for r in rep["results"]:
        if "error" in r:
            rows.append(f"<tr class='bad'><td><b>{e(r['voice'])}</b><small>{e(r['model'])}</small></td><td colspan='5'>生成失败：{e(r['error'][:160])}</td></tr>")
            continue
        tag = "<span class='ok'>客观指标通过</span>" if r.get("pass") else "<span class='warn'>有问题，见差异</span>"
        rows.append(f"""<tr><td><b>{e(r['voice'])}</b><small>{e(r['model'])}</small><small>{e(r['note'])}</small>{tag}</td>
<td><audio controls preload="none" src="voices/{e(r['id'])}.mp3"></audio></td>
<td>{r['faithful']:.1%}<small>多出 {r['extra']:.1%}</small></td><td>{r['rate']}<small>字/分</small></td>
<td>{r['pauses']}<small>最长 {r['longest_pause']}s</small></td><td>{r['lufs']}<small>LUFS</small></td></tr>
<tr class='df'><td colspan='6'>识别差异：{e('；'.join(r['diffs']) or '无')}</td></tr>""")
    page = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>配音试音 · 明朝兴衰图鉴</title><style>
@font-face{{font-family:"Ming Serif";src:url(fonts/ming-serif-500.woff) format("woff");font-weight:400 500}}
@font-face{{font-family:"Ming Serif";src:url(fonts/ming-serif-700.woff) format("woff");font-weight:600 900}}
body{{margin:0;background:#1d1613;color:#efe4cf;font-family:"Ming Serif","Noto Serif SC","Songti SC",serif;line-height:1.7}}
main{{max-width:1080px;margin:0 auto;padding:28px 18px 60px}}h1{{margin:0;font-size:30px;letter-spacing:.1em}}h2{{color:#c9a25a;font-size:17px;margin:26px 0 8px;letter-spacing:.1em}}
p,li{{color:#d9c8aa;font-size:15px}}.txt{{background:#2a201b;border-left:3px solid #c9a25a;padding:10px 14px;font-size:15px}}
table{{width:100%;border-collapse:collapse;margin-top:8px}}td{{border-top:1px solid #4a3a30;padding:10px 8px;vertical-align:middle;font-size:15px}}
td small{{display:block;color:#b9a88f;font-size:12.5px}}td b{{font-size:18px}}audio{{width:100%;min-width:220px}}
tr.df td{{border-top:0;padding-top:0;color:#8f7f6a;font-size:13px}}tr.bad td{{color:#e08b7d}}
.ok,.warn{{display:inline-block;margin-top:4px;font-size:12px;padding:0 8px;border-radius:2px}}.ok{{background:#2f4a2a;color:#cfe8c2}}.warn{{background:#5a1f18;color:#f2c9b8}}
@media(max-width:700px){{table,tbody,tr,td{{display:block}}td{{border:0;padding:4px 0}}tr{{border-top:1px solid #4a3a30;padding:10px 0}}tr.df{{border:0}}}}
a{{color:#c9a25a}}</style></head><body><main>
<h1>配音试音</h1><p>同一段旁白，用不同音色各读一遍。请戴耳机听，挑一个最像纪录片旁白、听着最舒服的。生成时间：{e(rep['generated'])}</p>
<h2>试读的文字</h2><div class="txt">{''.join(f'<p>{e(x)}</p>' for x in rep['parts'])}</div>
<h2>朗读要求</h2><div class="txt"><p>{e(rep['instructions'])}</p></div>
<h2>候选音色</h2><table>{''.join(rows)}</table>
<h2>指标怎么看</h2><ul>
<li><b>忠实度</b>：把音频用语音识别转回文字，再和原稿逐字比对。低于 97% 通常说明有读错、漏读的字，看下面的“识别差异”就知道错在哪（识别本身也可能出错，比如把数字写成阿拉伯数字，这类不算读错）。</li>
<li><b>多出</b>：转写比原稿多出的字。实时模型偶尔会擅自加话，这一项高就不能用。</li>
<li><b>语速</b>：每分钟读多少个汉字。纪录片旁白一般在 200～260。</li>
<li><b>停顿</b>：0.35 秒以上的停顿次数，太少显得赶，太多显得拖。</li>
<li><b>响度</b>：原始音频的响度。试听文件和正式配音都已统一调到 -16 LUFS，所以听起来音量一致，不会因为声音大而显得更好。</li></ul>
<p><a href="./">← 回到明朝兴衰图鉴</a></p></main></body></html>"""
    (ROOT / "web" / "voices.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
