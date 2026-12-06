"""
为《明朝兴衰图鉴》批量生成旁白音频（OpenAI 文字转语音），并记录每个字的读出时间。

用法：
  1. pip install openai
  2. 设置密钥（不要写进网页或代码里）：
       macOS / Linux:  export OPENAI_API_KEY="sk-..."
       Windows:        setx OPENAI_API_KEY "sk-..."   （设置后重开终端）
  3. 把本脚本和 story.json 放在同一个文件夹，运行：
       python gen_audio.py                 # 生成全部段落（当前 87 段）和时间表
       python gen_audio.py --voice marin   # 换音色
       python gen_audio.py --only c05      # 只生成第 5 章
       python gen_audio.py --force         # 旁白改稿后全部重新生成
       python gen_audio.py --timing-only   # 已有 mp3，只补做时间表
  4. 在网页右下角“配音”里选“导入配音文件”，把 audio 文件夹里的
     全部 mp3 和 timing.json 一起多选导入。

时间表的作用：生成每段音频后，再用语音识别（whisper-1）听一遍，得到每个字是第几秒读出的，
存进 audio/timing.json。网页按它高亮字幕和文稿，字和声音就能对齐。
没有时间表也能播放，只是高亮按字数平均推进，会和声音有些偏差。

已存在的文件会跳过，中途失败可以直接重跑。
"""
import argparse
import difflib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tts  # noqa: E402


PUNCT = set("，。、；：？！“”‘’（）《》〈〉—…·「」『』【】,.;:?!\"'()[]-~ 　\n\t")


def align(text, words, duration=None):
    """把识别出的词时间对齐到原稿的每个字。

    text:  原稿（一段旁白）
    words: [(词, 开始秒, 结束秒), ...]，来自语音识别
    返回长度为 len(text)+1 的列表：第 i 项是第 i 个字开始读的秒数，最后一项是读完的时刻。
    以及原稿中被识别对上的字所占比例。
    """
    heard, heard_t = [], []
    for w, a, b in words:
        cs = [c for c in w if c not in PUNCT]
        for i, c in enumerate(cs):
            heard.append(c)
            heard_t.append(a + (b - a) * i / max(1, len(cs)))
    pos = [i for i, c in enumerate(text) if c not in PUNCT]
    mine = [text[i] for i in pos]
    times = [None] * (len(text) + 1)
    sm = difflib.SequenceMatcher(None, mine, heard, autojunk=False)
    matched = 0
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            times[pos[a + k]] = heard_t[b + k]
        matched += size
    start = words[0][1] if words else 0.0
    end = words[-1][2] if words else (duration or 0.0)
    if times[0] is None:
        times[0] = start
    times[-1] = max(end, duration or 0.0) if duration else end
    # 没对上的字（标点、读法不同的数字等）在前后已知时刻之间按字数插值
    known = [i for i, t in enumerate(times) if t is not None]
    for x, y in zip(known, known[1:]):
        for i in range(x + 1, y):
            times[i] = times[x] + (times[y] - times[x]) * (i - x) / (y - x)
    for i in range(1, len(times)):  # 保证不倒退
        times[i] = max(times[i], times[i - 1])
    return [round(t, 2) for t in times], (matched / len(mine) if mine else 1.0)


def transcribe(client, path, text):
    with open(path, "rb") as f:
        r = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            language="zh",
            prompt=text,  # 给出原稿，识别结果更接近原文用字
            response_format="verbose_json",
            timestamp_granularities=["word"],
        )
    words = [(w.word, float(w.start), float(w.end)) for w in (r.words or [])]
    return words, float(getattr(r, "duration", 0) or 0)


def retry(label, fn):
    for attempt in range(1, 4):
        try:
            return fn()
        except Exception as e:  # 网络抖动或限流时重试
            print(f"{label} 第 {attempt} 次失败：{tts.redact(e)}", file=sys.stderr)
            time.sleep(3 * attempt)
    print(f"{label} 失败，稍后重跑脚本即可补齐。", file=sys.stderr)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", default="story.json")
    ap.add_argument("--out", default="audio")
    ap.add_argument("--config", default="voice.json", help="音色配置：model、voice、instructions")
    ap.add_argument("--voice", default="", help="临时换音色（默认用 voice.json 里的）")
    ap.add_argument("--only", default="", help="只处理文件名以此开头的段落，例如 c05 或 c05_s02")
    ap.add_argument("--force", action="store_true", help="旁白改稿后使用：覆盖已存在的音频和时间重新生成")
    ap.add_argument("--no-timing", action="store_true", help="不做时间表（省一点识别费用）")
    ap.add_argument("--timing-only", action="store_true", help="不生成音频，只给已有的 mp3 补做时间表")
    args = ap.parse_args()

    from openai import OpenAI

    story = json.loads(Path(args.story).read_text(encoding="utf-8"))
    cfg = tts.load_cfg(args.config)
    if args.voice:
        cfg["voice"] = args.voice
    sig = f'{cfg["model"]}|{cfg["voice"]}|{cfg["instructions"]}' 
    out = Path(args.out)
    out.mkdir(exist_ok=True)
    tpath = out / "timing.json"
    timing = json.loads(tpath.read_text(encoding="utf-8")) if tpath.exists() else {}
    if timing and timing.get("_voice") != sig and not args.timing_only:  # 旧配音没有记录或音色变了
        print("音色或朗读要求变了，全部重新配音。")
        args.force = True
    timing["_voice"] = sig
    tts.clean_key()
    client = OpenAI()  # 自动读取环境变量 OPENAI_API_KEY

    jobs = []
    for ci, ch in enumerate(story["chapters"], 1):
        for si, seg in enumerate(ch["segs"], 1):
            name = f"c{ci:02d}_s{si:02d}"
            if name.startswith(args.only):
                jobs.append((name, seg["text"]))

    print(f"音色：{cfg['model']} / {cfg['voice']}")
    print(f"共 {len(jobs)} 段，{sum(len(t) for _, t in jobs)} 字，输出到 {out.resolve()}")
    low, suspect = [], []
    for n, (name, text) in enumerate(jobs, 1):
        tag = f"[{n}/{len(jobs)}] {name}"
        path = out / f"{name}.mp3"
        have = path.exists() and path.stat().st_size > 1000
        old = timing.get(name)
        changed = bool(old) and old.get("text") != text  # 时间表里记的原稿和现在不同 → 这段改过稿，配音也要重做
        made = False
        if not args.timing_only and (args.force or not have or changed):
            def speak():
                tts.speak(client, cfg, text, path)
                tts.normalize(path)  # 统一响度到 -16 LUFS（需要 ffmpeg，没有则跳过）
                return True
            made = bool(retry(f"{tag} 配音", speak))
            if made:
                print(f"{tag} 配音 ✓ {text[:18]}…")
        elif have:
            print(f"{tag} 配音已存在，跳过")
        if changed and not made and not args.timing_only:
            continue  # 改过稿但配音没重做成功：保留旧时间表，下次重跑再补

        if args.no_timing or not path.exists():
            continue
        entry = timing.get(name)
        if entry and entry.get("text") == text and not made and not args.force:
            continue  # 原稿和音频都没变，时间表沿用
        res = retry(f"{tag} 识别", lambda: transcribe(client, path, text))
        if not res:
            continue
        words, duration = res
        # 质量把关：按拼音比对原稿和识别结果，读错、漏读或擅自加话时重录，最多再录 2 次，取最好的一版
        chk = tts.pinyin_check(text, "".join(w for w, _, _ in words))
        if chk and made and not args.timing_only:
            best = (chk[0] - chk[1], path.read_bytes(), words, duration, chk)
            tries = 0
            while (chk[0] < 0.97 or chk[1] > 0.03) and tries < 2:
                tries += 1
                print(f"{tag} 读音忠实度 {chk[0]:.1%}、多出 {chk[1]:.1%}（{'；'.join(chk[2][:4])}），重录第 {tries} 次")
                if not retry(f"{tag} 重录", speak):
                    break
                r2 = retry(f"{tag} 识别", lambda: transcribe(client, path, text))
                if not r2:
                    break
                words, duration = r2
                chk = tts.pinyin_check(text, "".join(w for w, _, _ in words))
                if chk[0] - chk[1] > best[0]:
                    best = (chk[0] - chk[1], path.read_bytes(), words, duration, chk)
            if best[1] != path.read_bytes():
                path.write_bytes(best[1])
            _, _, words, duration, chk = best
        times, ratio = align(text, words, duration)
        timing[name] = {"text": text, "t": times}
        if chk:
            timing[name]["q"] = round(chk[0], 3)
            if chk[0] < 0.97 or chk[1] > 0.03:
                suspect.append(f"{name}（{chk[0]:.0%}：{'；'.join(chk[2][:3])}）")
        tpath.write_text(json.dumps(timing, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{tag} 时间表 ✓ 对上 {ratio:.0%}" + (f"，读音忠实度 {chk[0]:.1%}" if chk else ""))
        if ratio < 0.6:
            low.append(name)

    if suspect:
        print("以下段落重录后仍可能有读错或多读，建议人工听一下：", "；".join(suspect))
        (out / "suspect.txt").write_text("\n".join(suspect), encoding="utf-8")
    if low:
        print("以下段落识别结果和原稿差别较大，高亮可能不准，可以试试 --only 某段 --force 重新生成：", " ".join(low))
    print(f"完成。把 {out}/ 里的 mp3 和 timing.json 一起导入网页。")


if __name__ == "__main__":
    main()
