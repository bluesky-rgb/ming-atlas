"""把一段旁白读成 mp3。gen_audio.py 和 tools/voice_audition.py 共用。

支持两种 OpenAI 接口：
  gpt-4o-mini-tts       语音接口 /v1/audio/speech（OpenAI 计划 2027-01-06 停用）
  gpt-realtime-*        实时接口（WebSocket），停用后的官方替代
配置在 web/voice.json：model、voice、instructions。
"""
import asyncio
import base64
import json
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


def clean_key():
    """去掉密钥首尾的空白、换行和引号（粘贴时常带进来，会导致请求头无效）。"""
    k = os.environ.get("OPENAI_API_KEY", "")
    c = k.strip().strip('"').strip("'").strip()
    if c != k:
        os.environ["OPENAI_API_KEY"] = c
        print("提示：OPENAI_API_KEY 首尾带有空白或引号，已自动去掉。")
    return c


def redact(text):
    """错误信息里可能带出密钥，写日志或报告前先抹掉。"""
    import re
    k = os.environ.get("OPENAI_API_KEY", "")
    text = str(text)
    if k:
        text = text.replace(k, "sk-***")
    return re.sub(r"sk-[A-Za-z0-9_\-]{6,}", "sk-***", text)


def load_cfg(path=None):
    return json.loads(Path(path or HERE / "voice.json").read_text(encoding="utf-8"))


def speak(client, cfg, text, path, voice=None, model=None):
    """生成 path（.mp3）。返回实时接口收到的事件统计（便于排查），语音接口返回 None。"""
    for a, b in (cfg.get("pron") or {}).items():  # 读音替换，只影响送去朗读的文字
        text = text.replace(a, b)
    model = model or cfg["model"]
    voice = voice or cfg["voice"]
    path = Path(path)
    tmp = path.with_name(path.stem + ".part.mp3")
    info = None
    if model.startswith("gpt-realtime"):
        info = asyncio.run(_realtime(model, voice, cfg["instructions"], text, tmp))
    else:
        with client.audio.speech.with_streaming_response.create(
            model=model, voice=voice, input=text, instructions=cfg["instructions"], response_format="mp3"
        ) as r:
            r.stream_to_file(tmp)
    tmp.replace(path)
    return info


async def _realtime(model, voice, style, text, out):
    import websockets
    url = f"wss://api.openai.com/v1/realtime?model={model}"
    headers = {"Authorization": f"Bearer {clean_key()}"}
    pcm, kinds = bytearray(), {}
    try:
        conn = websockets.connect(url, additional_headers=headers, max_size=None)
    except TypeError:  # 旧版 websockets 参数名不同
        conn = websockets.connect(url, extra_headers=headers, max_size=None)
    async with conn as ws:
        await ws.send(json.dumps({"type": "session.update", "session": {
            "type": "realtime",
            "output_modalities": ["audio"],
            "audio": {"output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": voice}},
            "instructions": "你是朗读引擎，不是对话助手。用户发来的每一段中文旁白，你都只把它逐字读出来："
                            "不增加、不删减、不改动任何一个字，不回答、不评论、不解释，读完即停。" + style,
        }}))
        await ws.send(json.dumps({"type": "conversation.item.create", "item": {
            "type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}}))
        await ws.send(json.dumps({"type": "response.create"}))
        while True:
            ev = json.loads(await asyncio.wait_for(ws.recv(), timeout=120))
            t = ev.get("type", "")
            kinds[t] = kinds.get(t, 0) + 1
            if t in ("response.output_audio.delta", "response.audio.delta"):
                pcm += base64.b64decode(ev["delta"])
            elif t == "error":
                raise RuntimeError(json.dumps(ev, ensure_ascii=False)[:500])
            elif t == "response.done":
                resp = ev.get("response", {})
                if resp.get("status") not in (None, "completed"):
                    raise RuntimeError(f"response.done status={resp.get('status')} {json.dumps(resp.get('status_details'), ensure_ascii=False)[:300]}")
                break
    if not pcm:
        raise RuntimeError(f"没有收到音频，事件：{kinds}")
    raw = out.with_suffix(".pcm")
    raw.write_bytes(bytes(pcm))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(raw),
                    "-c:a", "libmp3lame", "-b:a", "128k", str(out)], check=True)
    raw.unlink()
    return kinds


def normalize(path, lufs=-16):
    """统一响度（EBU R128），各段音量一致，手机外放也清楚。没有 ffmpeg 时跳过。"""
    if not shutil.which("ffmpeg"):
        return False
    path = Path(path)
    tmp = path.with_name(path.stem + ".norm.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
                    "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11", "-ar", "24000", "-ac", "1",
                    "-c:a", "libmp3lame", "-b:a", "128k", str(tmp)], check=True)
    tmp.replace(path)
    return True


def pinyin_check(script, heard):
    """按拼音比对原稿和识别结果，返回 (忠实度, 多出比例, 差异列表)；没装 pypinyin 时返回 None。"""
    try:
        from pypinyin import lazy_pinyin
    except ImportError:
        return None
    import difflib
    num = set("〇零一二两三四五六七八九十百千万亿")
    han = lambda t: [c for c in t if "\u4e00" <= c <= "\u9fff" and c not in num]
    ca, cb = han(script), han(heard)
    a, b = lazy_pinyin("".join(ca)), lazy_pinyin("".join(cb))
    if not a:
        return 1.0, 0.0, []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    matched = sum(m.size for m in sm.get_matching_blocks())
    diffs = [f"{''.join(ca[i1:i2]) or '∅'}→{''.join(cb[j1:j2]) or '∅'}" for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"]
    return matched / len(a), max(0, len(b) - matched) / len(a), diffs[:10]
