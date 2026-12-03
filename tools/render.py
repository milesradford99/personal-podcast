#!/usr/bin/env python3
"""把 episodes/<id>/episode.json 渲染成带章节的 MP3，并更新 RSS 与网页播放器数据。

用法：
  python tools/render.py                 # 渲染所有未发布的集，生成到 build/
  python tools/render.py --publish       # 渲染后上传到 GitHub Release，并更新 docs/
  python tools/render.py --tts dummy     # 不联网，用静音代替语音（测试管线用）

本地已配好音的集（episodes/<id>/audio.json，由 tools/local_publish.py 写入）不再合成，
直接按其中的 Release 地址、时长和章节登记到 docs/。

依赖：ffmpeg、edge-tts、mutagen；--publish 还需要 gh CLI（GitHub Actions 里自带），
或者环境变量 GH_TOKEN / GITHUB_TOKEN（没有 gh 时直接调 GitHub API）。
"""
import argparse
import asyncio
import email.utils
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import wave
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "podcast.json").read_text(encoding="utf-8"))
DOCS = ROOT / "docs"
BUILD = ROOT / "build"
EPISODES_DIR = ROOT / "episodes"
INDEX_FILE = DOCS / "episodes.json"
RATE = 24000
# 句间停顿（秒）。每句合成后首尾静音会裁掉，只留约 0.04 + 0.12 秒，实际听到的停顿再多这么一点。
# podcast.json 的 "pauses" 可以覆盖其中任意一项；稿子里单句写 "gap" 仍然优先。
PAUSES = {
    "sentence": 0.25,       # 同一个人，句号、感叹号之后
    "question": 0.3,        # 同一个人，问号之后
    "clause": 0.15,         # 同一个人，分号之后（或一行以逗号收尾、下一行接着说）
    "line": 0.35,           # 同一个人，换了一行（相当于换段）
    "turn": 0.3,            # 换人说话
    "turn_question": 0.4,   # 换人，且上一句是问句：留出“想一下”的时间
    "interrupt": 0.05,      # 换人，上一句以破折号收尾（被打断）
    "chapter": 1.2,         # 换章
    **CONFIG.get("pauses", {}),
}
CHAPTER_GAP = PAUSES["chapter"]
# 裁掉每句自带的首尾静音，停顿才能精确控制（抢话、思考停顿才有效果）。
# 句尾多留一点（0.12 秒）再淡出，免得收尾的轻声被切得太硬，听着像和下一句连读。
TRIM = ("silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.04,areverse,"
        "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.12,"
        "afade=t=in:d=0.04,areverse")
PRONOUNCE_FILE = ROOT / "pronounce.json"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,80}$")


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def wav_seconds(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def write_silence(path, seconds):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"\x00\x00" * int(RATE * seconds))


async def tts_edge(text, voice, rate, pitch, out_mp3):
    import edge_tts

    last = None
    for attempt in range(4):
        try:
            await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out_mp3))
            if out_mp3.stat().st_size > 0:
                return
        except Exception as e:  # 网络抖动或限流，退避重试
            last = e
        await asyncio.sleep(2 * (attempt + 1))
    raise RuntimeError(f"edge-tts 失败：{last}")


QWEN_DIR = ROOT / "build" / "qwen" / "out"


def qwen_sampling():
    """Qwen3-TTS 采样参数，podcast.json 的 qwen.sampling 可覆盖。
    库默认 temperature 0.9，每句都是一次随机抽样，偶尔抽成另一个人的声音；默认调低到 0.7。"""
    return {"temperature": 0.7, "subtalker_temperature": 0.7, **CONFIG.get("qwen", {}).get("sampling", {})}


async def synth_line(i, line, voices, tmp, backend, sem, ep_id=None):
    spk = voices.get(line["speaker"]) or next(iter(voices.values()))
    wav = tmp / f"l{i:05d}.wav"
    if backend == "files":  # Kaggle GPU 上用 Qwen3-TTS 合成好的逐句音频
        src = QWEN_DIR / ep_id / f"t{i:04d}.wav"
        run(["ffmpeg", "-y", "-i", str(src), "-af", TRIM, "-ac", "1", "-ar", str(RATE), str(wav)])
        return wav
    if backend == "dummy":
        write_silence(wav, max(0.6, len(line["text"]) / 4.2))  # 约 4.2 字/秒
        return wav
    mp3 = tmp / f"l{i:05d}.mp3"
    async with sem:
        await tts_edge(line["text"], spk["voice"], line.get("rate") or spk.get("rate", "+0%"),
                       line.get("pitch") or spk.get("pitch", "+0Hz"), mp3)
    run(["ffmpeg", "-y", "-i", str(mp3), "-af", TRIM, "-ac", "1", "-ar", str(RATE), str(wav)])
    return wav


# 句末标点（可带后引号、后括号）。省略号不算句末：它表示犹豫，留给模型自己处理。
SENT_RE = re.compile(r".+?(?:[。？！；?!;]+[”’」』）)]*|$)", re.S)
LATIN_START = re.compile(r"^[\s\"“'‘（(]*[A-Za-z]")


def split_sentences(text):
    """按句末标点切开。英文开头的句子并回前一句：Qwen 克隆在英文开头的句子上容易变声。"""
    out = []
    for m in SENT_RE.finditer(text):
        s = m.group(0).strip()
        if not s:
            continue
        if out and LATIN_START.match(s):
            out[-1] += s
        else:
            out.append(s)
    return out or [text]


def _tail(text):
    t = text.rstrip("”’」』）) ")
    return t[-1:] if t else ""


_pron_cache = {}


def pronounce_map(ep=None):
    """读音词典：pronounce.json 的 words（全局）加上 episode.json 的 pronounce（本集），本集优先。"""
    if "global" not in _pron_cache:
        data = json.loads(PRONOUNCE_FILE.read_text(encoding="utf-8")) if PRONOUNCE_FILE.exists() else {}
        _pron_cache["global"] = data
    words = dict(_pron_cache["global"].get("words", {}))
    words.update((ep or {}).get("pronounce", {}))
    return words


def known_letters():
    pronounce_map()
    return set(_pron_cache["global"].get("letters", []))


def apply_pronounce(text, words):
    """只在送去合成前替换，稿子本身不改。最长的词先匹配；英文词按整词匹配、区分大小写。"""
    if not words:
        return text
    keys = sorted(words, key=len, reverse=True)
    pat = "|".join(
        (r"(?<![A-Za-z0-9_])" + re.escape(k) + r"(?![A-Za-z0-9_])") if re.search(r"[A-Za-z0-9]", k) else re.escape(k)
        for k in keys)
    return re.sub(pat, lambda m: words[m.group(0)], text)


def merge_turns(ep):
    """把稿子拆成逐句合成的单元，并算好每句之前的停顿（item["pause"]，秒）。

    以前同一个人连续的几句合成一次，句号处停多久全由模型决定，实测只有 0.05 到 0.2 秒，
    听着像两句连读。现在按句末标点切开逐句合成，停顿由 PAUSES 精确控制。
    返回 [(章节序号, line)]，line["text"] 是替换过读音词典的合成文本，line["script"] 是原文。"""
    words = pronounce_map(ep)
    flat = []
    for ci, ch in enumerate(ep["chapters"]):
        for line in ch["lines"]:
            text = line.get("text", "").strip()
            if not text:
                continue
            for k, sent in enumerate(split_sentences(text)):
                prev = flat[-1][1] if flat else None
                if prev is None:
                    pause = None
                elif flat[-1][0] != ci:
                    pause = PAUSES["chapter"]
                elif k == 0 and "gap" in line:  # 脚本可指定停顿：抢话用 0.05，思考用 0.8
                    pause = line["gap"]
                else:
                    end = _tail(prev["script"])
                    if prev["speaker"] != line["speaker"]:
                        pause = (PAUSES["turn_question"] if end in "？?" else
                                 PAUSES["interrupt"] if end in "—-" else PAUSES["turn"])
                    elif k == 0:
                        pause = max(PAUSES["line"], PAUSES["question"]) if end in "？?" else PAUSES["line"]
                    else:
                        pause = (PAUSES["question"] if end in "？?" else
                                 PAUSES["clause"] if end in "；;，,、：:" else PAUSES["sentence"])
                flat.append((ci, dict(line, text=apply_pronounce(sent, words), script=sent, pause=pause)))
    return flat


# 中文 TTS 容易读错的多音字（技术稿里常见的那些）。lint 只列出含这些字的词，提醒试听时留意。
POLYPHONES = "调重行长传处空降差转载曾背称藏率散角校卡供冲倒折朝"
POLY_SECOND = "行率"  # 这几个字多在词尾（运行、执行、效率），取它和前一个字
CAPS_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Z][A-Z0-9]{2,}(?![A-Za-z0-9_])")


def lint(ep):
    """朗读稿里容易读错的地方（只提醒，不拦）"""
    out, words, letters = [], pronounce_map(ep), known_letters()
    caps, poly = {}, {}
    for ch in ep["chapters"]:
        for line in ch["lines"]:
            t = line.get("text", "")
            for m in re.findall(r"(?<![A-Za-z])\d[\d.,%]*", t):
                out.append(f"阿拉伯数字「{m}」：{t[:20]}")
            for m in re.findall(r"(?<![A-Za-z])[A-Za-z](?![A-Za-z0-9-])", t):
                out.append(f"单个字母「{m}」：{t[:20]}")
            if LATIN_START.match(t):
                out.append(f"英文开头（Qwen 克隆在这种句子上容易变声，前面加几个中文字）：{t[:20]}")
            else:
                for s in [x.strip() for x in SENT_RE.findall(t)][1:]:
                    if LATIN_START.match(s):
                        out.append(f"句中有英文开头的句子（会和上一句合在一起合成，句间停顿变短）：{s[:20]}")
            if len(t) > 80:
                out.append(f"句子太长（{len(t)} 字）：{t[:20]}")
            for m in CAPS_RE.findall(t):
                if m not in words and m not in letters:
                    caps[m] = caps.get(m, 0) + 1
            said = apply_pronounce(t, words)
            for m in re.finditer(f"[{POLYPHONES}]", said):
                w = said[m.start() - 1:m.end()] if m.group(0) in POLY_SECOND and m.start() else said[m.start():m.end() + 1]
                if re.fullmatch(r"[\u4e00-\u9fff]+", w):
                    poly[w] = poly.get(w, 0) + 1
    for m, n in caps.items():
        out.append(f"全大写单词「{m}」×{n} 会被逐个字母读：要整词读就在 pronounce.json 的 words 里写读法"
                   f"（如 \"QUIC\": \"quick\"），确实按字母读就加进 letters")
    if poly:
        top = sorted(poly.items(), key=lambda x: -x[1])
        out.append("多音字（试听时留意，读错的在 pronounce.json 里换同音字）：" +
                   "、".join(f"{w}×{n}" if n > 1 else w for w, n in top[:40]) + ("…" if len(top) > 40 else ""))
    return out


async def render_episode(ep, backend):
    voices = CONFIG["voices"]
    tmp = Path(tempfile.mkdtemp(prefix="ep-"))
    try:
        flat = merge_turns(ep)
        sem = asyncio.Semaphore(4)
        wavs = await asyncio.gather(*[
            synth_line(i, line, voices, tmp, backend, sem, ep["id"]) for i, (_, line) in enumerate(flat)
        ])
        gaps = {}

        def gap_file(sec):
            sec = round(max(0.0, min(3.0, float(sec))), 2)
            if sec not in gaps:
                gaps[sec] = tmp / f"gap_{int(sec * 100)}.wav"
                write_silence(gaps[sec], sec)
            return gaps[sec]

        parts, starts, t = [], {}, 0.0
        for (ci, line), wav in zip(flat, wavs):
            if line["pause"] is not None:
                g = gap_file(line["pause"])
                parts.append(g)
                t += wav_seconds(g)
            if ci not in starts:
                starts[ci] = t
            parts.append(wav)
            t += wav_seconds(wav)
        total = t

        listing = tmp / "list.txt"
        listing.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
        BUILD.mkdir(exist_ok=True)
        out = BUILD / f"{ep['id']}.mp3"
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
             "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-ac", "1",
             "-b:a", "64k", str(out)])

        chapters = []
        ordered = sorted(starts.items())
        for n, (ci, st) in enumerate(ordered):
            end = ordered[n + 1][1] if n + 1 < len(ordered) else total
            chapters.append({"title": ep["chapters"][ci]["title"],
                             "startTime": round(st, 2), "endTime": round(end, 2)})
        embed_chapters(out, ep, chapters)
        return out, total, chapters
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def embed_chapters(mp3, ep, chapters):
    from mutagen.id3 import CHAP, CTOC, CTOCFlags, ID3, TALB, TIT2, TPE1, ID3NoHeaderError

    try:
        tags = ID3(str(mp3))
    except ID3NoHeaderError:
        tags = ID3()
    tags.add(TIT2(encoding=3, text=ep["title"]))
    tags.add(TALB(encoding=3, text=CONFIG["title"]))
    tags.add(TPE1(encoding=3, text=CONFIG["author"]))
    ids = []
    for i, c in enumerate(chapters):
        cid = f"ch{i}"
        ids.append(cid)
        tags.add(CHAP(element_id=cid, start_time=int(c["startTime"] * 1000),
                      end_time=int(c["endTime"] * 1000),
                      sub_frames=[TIT2(encoding=3, text=c["title"])]))
    tags.add(CTOC(element_id="toc", flags=CTOCFlags.TOP_LEVEL | CTOCFlags.ORDERED,
                  child_element_ids=ids, sub_frames=[TIT2(encoding=3, text="目录")]))
    tags.save(str(mp3))


def load_index():
    return json.loads(INDEX_FILE.read_text(encoding="utf-8")) if INDEX_FILE.exists() else []


def save_index(items):
    INDEX_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def publish_release(ep, mp3):
    """把 MP3 传到 Release ep-<id>（已存在就覆盖同名附件），返回下载地址。"""
    tag = f"ep-{ep['id']}"
    repo = CONFIG["repo"]
    if shutil.which("gh"):
        exists = subprocess.run(["gh", "release", "view", tag, "--repo", repo],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        if exists:
            run(["gh", "release", "upload", tag, str(mp3), "--clobber", "--repo", repo])
        else:
            run(["gh", "release", "create", tag, str(mp3), "--repo", repo,
                 "--title", ep["title"], "--notes", ep.get("description", "")])
    else:
        _publish_release_api(repo, tag, ep, mp3)
    return f"https://github.com/{repo}/releases/download/{tag}/{mp3.name}"


def _gh_api(method, url, token, data=None, content_type="application/json"):
    if data is not None and content_type == "application/json":
        data = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "Content-Type": content_type})
    with urllib.request.urlopen(req, timeout=600) as r:
        body = r.read()
        return json.loads(body) if body else None


def _publish_release_api(repo, tag, ep, mp3):
    """没有 gh CLI 时用 GitHub REST API 上传（需要 GH_TOKEN 或 GITHUB_TOKEN，权限 Contents 读写）。"""
    import os
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("上传 Release 需要 gh CLI，或者设置环境变量 GH_TOKEN（仓库 Contents 读写权限）")
    api = f"https://api.github.com/repos/{repo}"
    try:
        rel = _gh_api("GET", f"{api}/releases/tags/{tag}", token)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        rel = _gh_api("POST", f"{api}/releases", token,
                      {"tag_name": tag, "name": ep["title"], "body": ep.get("description", "")})
    for a in rel.get("assets", []):
        if a["name"] == mp3.name:
            _gh_api("DELETE", f"{api}/releases/assets/{a['id']}", token)
    upload = f"https://uploads.github.com/repos/{repo}/releases/{rel['id']}/assets?name={urllib.parse.quote(mp3.name)}"
    _gh_api("POST", upload, token, mp3.read_bytes(), content_type="audio/mpeg")


def _abs(url, site):
    """播客 App 只认绝对地址：相对路径按站点根目录补全。"""
    return url if re.match(r"^https?://", url) else site + url.lstrip("/")


def _hms(sec):
    d = int(sec)
    return f"{d // 3600:02d}:{d % 3600 // 60:02d}:{d % 60:02d}"


def build_feed(items):
    site = CONFIG["site_url"].rstrip("/") + "/"
    cover = f"{site}cover.png"
    items = sorted(items, key=lambda x: x["seq"])
    latest = max((it["published_at"] for it in items), default=None)
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" '
        'xmlns:podcast="https://podcastindex.org/namespace/1.0" '
        'xmlns:atom="http://www.w3.org/2005/Atom" '
        'xmlns:content="http://purl.org/rss/1.0/modules/content/">',
        "<channel>",
        f"<title>{escape(CONFIG['title'])}</title>",
        f"<link>{escape(site)}</link>",
        f'<atom:link href="{escape(site)}feed.xml" rel="self" type="application/rss+xml"/>',
        f"<description>{escape(CONFIG['description'])}</description>",
        f"<itunes:summary>{escape(CONFIG['description'])}</itunes:summary>",
        f"<language>{CONFIG.get('language', 'zh-cn')}</language>",
        f"<copyright>© {datetime.now(timezone.utc).year} {escape(CONFIG['author'])}</copyright>",
        f"<itunes:author>{escape(CONFIG['author'])}</itunes:author>",
        f"<itunes:owner><itunes:name>{escape(CONFIG['author'])}</itunes:name></itunes:owner>",
        f'<itunes:category text="{escape(CONFIG.get("category", "Technology"))}"/>',
        "<itunes:type>serial</itunes:type>",
        "<itunes:explicit>false</itunes:explicit>",
        f'<itunes:image href="{escape(cover)}"/>',
        f"<image><url>{escape(cover)}</url><title>{escape(CONFIG['title'])}</title>"
        f"<link>{escape(site)}</link></image>",
        "<generator>personal-podcast/tools/render.py</generator>",
    ]
    if latest:
        out.append(f"<lastBuildDate>{email.utils.format_datetime(datetime.fromisoformat(latest))}</lastBuildDate>")
    for it in items:
        pub = email.utils.format_datetime(datetime.fromisoformat(it["published_at"]))
        desc = it.get("description", "")
        # 节目说明里附上章节和参考资料，不支持章节的 App 也能看到
        notes = [f"<p>{escape(desc)}</p>"] if desc else []
        if it.get("chapters"):
            notes.append("<p>章节</p><ul>" + "".join(
                f"<li>{_hms(c['startTime'])} {escape(c['title'])}</li>" for c in it["chapters"]) + "</ul>")
        if it.get("sources"):
            notes.append("<p>参考</p><ul>" + "".join(
                f'<li><a href="{escape(s["url"])}">{escape(s["title"])}</a></li>'
                for s in it["sources"] if s.get("url")) + "</ul>")
        out += [
            "<item>",
            f"<title>{escape(it['title'])}</title>",
            f"<link>{escape(site)}#{escape(it['id'])}</link>",
            f"<description>{escape(desc)}</description>",
            f"<content:encoded><![CDATA[{''.join(notes).replace(']]>', ']]]]><![CDATA[>')}]]></content:encoded>",
            f"<guid isPermaLink=\"false\">{escape(it['id'])}</guid>",
            f"<pubDate>{pub}</pubDate>",
            f'<enclosure url="{escape(_abs(it["url"], site))}" length="{it["bytes"]}" type="audio/mpeg"/>',
            f"<itunes:duration>{_hms(it['duration'])}</itunes:duration>",
            f"<itunes:episode>{it['seq']}</itunes:episode>",
            "<itunes:episodeType>full</itunes:episodeType>",
            f'<itunes:image href="{escape(cover)}"/>',
            f'<podcast:chapters url="{escape(site)}chapters/{escape(it["id"])}.json" '
            'type="application/json+chapters"/>',
            "</item>",
        ]
    out += ["</channel>", "</rss>"]
    (DOCS / "feed.xml").write_text("\n".join(out) + "\n", encoding="utf-8")


def prerendered(ep_id):
    """本地模式写入的 episodes/<id>/audio.json：{url, bytes, duration, chapters, ...}"""
    f = EPISODES_DIR / ep_id / "audio.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def register(index, ep, url, size, total, chapters):
    """写章节 JSON，把这一集登记（或更新）到 docs/episodes.json，返回新的列表。"""
    (DOCS / "chapters").mkdir(parents=True, exist_ok=True)
    (DOCS / "chapters" / f"{ep['id']}.json").write_text(
        json.dumps({"version": "1.2.0", "chapters": chapters}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    prev = next((it for it in index if it["id"] == ep["id"]), None)
    index = [it for it in index if it["id"] != ep["id"]]
    seq = ep.get("seq") or (prev or {}).get("seq") or (max([i["seq"] for i in index], default=0) + 1)
    index.append({
        "id": ep["id"],
        "seq": seq,
        "title": ep["title"],
        "description": ep.get("description", ""),
        "format": ep.get("format", ""),
        "sources": ep.get("sources", []),
        "url": url,
        "bytes": size,
        "duration": round(total, 1),
        "chapters": chapters,
        "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    index.sort(key=lambda x: x["seq"])
    save_index(index)
    return index


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--tts", choices=["edge", "dummy", "files"], default=None,
                    help="默认看 podcast.json 的 engine：edge 用 edge-tts，qwen 用 Kaggle 取回的逐句音频")
    ap.add_argument("--only", help="只渲染指定 id")
    ap.add_argument("--lint", action="store_true", help="只检查朗读稿，不渲染")
    args = ap.parse_args()

    if args.lint:
        n = 0
        for f in sorted(EPISODES_DIR.glob("*/episode.json")):
            ep = json.loads(f.read_text(encoding="utf-8"))
            if args.only and ep.get("id") != args.only:
                continue
            for w in lint(ep):
                print(f"{ep.get('id')}：{w}")
                n += 1
        print(f"共 {n} 处提醒")
        return

    if args.tts is None:
        args.tts = "files" if CONFIG.get("engine") == "qwen" else "edge"
    index = load_index()
    # 本地重新配音过的集（audio.json 和已登记的音频对不上）也要重新登记
    done = {it["id"] for it in index
            if not (prerendered(it["id"]) and prerendered(it["id"])["bytes"] != it.get("bytes"))}
    todo = []
    for f in sorted(EPISODES_DIR.glob("*/episode.json")):
        ep = json.loads(f.read_text(encoding="utf-8"))
        if not ID_RE.match(ep.get("id", "")):
            sys.exit(f"{f}: id 只能用小写字母、数字和连字符")
        if args.only and ep["id"] != args.only:
            continue
        if ep["id"] in done and not args.only:
            continue
        todo.append(ep)

    if not todo:
        print("没有待渲染的集。")
    for ep in todo:
        pre = prerendered(ep["id"])
        if pre:  # 本地已经配好音并上传了 Release，只登记，不合成
            print(f"登记本地配好的 {ep['id']} …", flush=True)
            url, size, total, chapters = pre["url"], pre["bytes"], pre["duration"], pre["chapters"]
            sha = hashlib.sha256((EPISODES_DIR / ep["id"] / "episode.json").read_bytes()).hexdigest()
            if pre.get("script_sha256") and pre["script_sha256"] != sha:
                print("  提醒：配音之后 episode.json 又改过，音频是旧稿。要更新音频请在本地重新运行 local_publish.py --only "
                      + ep["id"])
        else:
            print(f"渲染 {ep['id']} …", flush=True)
            for w in lint(ep):
                print("  提醒：" + w)
            mp3, total, chapters = asyncio.run(render_episode(ep, args.tts))
            url = publish_release(ep, mp3) if args.publish else mp3.name
            size = mp3.stat().st_size
        index = register(index, ep, url, size, total, chapters)
        print(f"  完成：{total / 60:.1f} 分钟，{len(chapters)} 章")
    build_feed(index)


if __name__ == "__main__":
    main()
