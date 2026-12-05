"""
为《明朝兴衰图鉴》批量生成旁白音频（OpenAI 文字转语音）。

用法：
  1. pip install openai
  2. 设置密钥（不要写进网页或代码里）：
       macOS / Linux:  export OPENAI_API_KEY="sk-..."
       Windows:        setx OPENAI_API_KEY "sk-..."   （设置后重开终端）
  3. 把本脚本和 story.json 放在同一个文件夹，运行：
       python gen_audio.py                 # 生成全部段落（当前 87 段）
       python gen_audio.py --voice marin   # 换音色
       python gen_audio.py --only c05      # 只生成第 5 章
       python gen_audio.py --force         # 旁白改稿后全部重新生成
  4. 生成的 audio/c01_s01.mp3 …… 在网页右下角“配音”里选“导入配音文件”，一次多选全部 mp3 即可。

已存在的文件会跳过，中途失败可以直接重跑。
"""
import argparse
import json
import sys
import time
from pathlib import Path

from openai import OpenAI

INSTRUCTIONS = (
    "用标准普通话朗读，像历史纪录片的旁白：沉稳、清晰、有画面感。"
    "语速中等偏慢，句与句之间稍作停顿；年份和数字读得清楚；"
    "引号里的原话略微加重语气，但不要夸张表演。"
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", default="story.json")
    ap.add_argument("--out", default="audio")
    ap.add_argument("--model", default="gpt-4o-mini-tts")
    ap.add_argument("--voice", default="cedar", help="如 alloy / ash / ballad / coral / echo / sage / shimmer / verse / marin / cedar")
    ap.add_argument("--only", default="", help="只生成文件名以此开头的段落，例如 c05 或 c05_s02")
    ap.add_argument("--force", action="store_true", help="旁白改稿后使用：覆盖已存在的音频重新生成")
    args = ap.parse_args()

    story = json.loads(Path(args.story).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.mkdir(exist_ok=True)
    client = OpenAI()  # 自动读取环境变量 OPENAI_API_KEY

    jobs = []
    for ci, ch in enumerate(story["chapters"], 1):
        for si, seg in enumerate(ch["segs"], 1):
            name = f"c{ci:02d}_s{si:02d}"
            if name.startswith(args.only):
                jobs.append((name, seg["text"]))

    total_chars = sum(len(t) for _, t in jobs)
    print(f"共 {len(jobs)} 段，{total_chars} 字，输出到 {out.resolve()}")

    for n, (name, text) in enumerate(jobs, 1):
        path = out / f"{name}.mp3"
        if path.exists() and path.stat().st_size > 1000 and not args.force:
            print(f"[{n}/{len(jobs)}] {name} 已存在，跳过")
            continue
        for attempt in range(1, 4):
            try:
                tmp = path.with_suffix(".part")
                with client.audio.speech.with_streaming_response.create(
                    model=args.model,
                    voice=args.voice,
                    input=text,
                    instructions=INSTRUCTIONS,
                    response_format="mp3",
                ) as resp:
                    resp.stream_to_file(tmp)
                tmp.replace(path)
                print(f"[{n}/{len(jobs)}] {name} ✓ {text[:18]}…")
                break
            except Exception as e:  # 网络抖动或限流时重试
                print(f"[{n}/{len(jobs)}] {name} 第 {attempt} 次失败：{e}", file=sys.stderr)
                time.sleep(3 * attempt)
        else:
            print(f"{name} 生成失败，稍后重跑脚本即可补齐。", file=sys.stderr)


if __name__ == "__main__":
    main()
