#!/usr/bin/env python3
"""translate-chapters 的輔助工具（確定性部分，純標準庫）。

翻譯本身由 agent 親自完成；本工具只負責不該交給 LLM 的機械步驟：
備份原文、語言偵測、超長章節分塊、譯後漏譯驗收。

子命令:
    backup  <chapters_dir>
        把章節 .md（排除 _index.md）複製到 <chapters_dir>/../chapters_original/。
        已存在的檔不覆蓋——保護原文，可安全重跑。

    detect  <file> [file ...]
        統計每檔的 CJK 與拉丁字母比例，輔助判斷「是否已是目標語言／需不需要翻」。

    chunks  <file> [--max-chars=N]
        把檔案依空行分段、貪婪打包成不超過 N 字（預設 3500）的連續塊，
        印出每塊的段落行號範圍與字數。供 agent 對超長章節分塊翻譯後無縫拼接。

    verify  <original_file> <translated_file>
        比對段落數與長度，標示可能的漏譯（譯文段落數明顯少於原文時警告）。
"""
from __future__ import annotations

import os
import re
import shutil
import sys


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _paragraphs(text: str) -> list[str]:
    """依空行切段，去除前後空白的空段。"""
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


# ---------- backup ----------

def cmd_backup(chapters_dir: str) -> int:
    chapters_dir = chapters_dir.rstrip("/")
    parent = os.path.dirname(chapters_dir)
    dest = os.path.join(parent, "chapters_original")
    os.makedirs(dest, exist_ok=True)
    copied = skipped = 0
    for name in sorted(os.listdir(chapters_dir)):
        if not name.endswith(".md") or name == "_index.md":
            continue
        d = os.path.join(dest, name)
        if os.path.exists(d):
            skipped += 1
            continue
        shutil.copy2(os.path.join(chapters_dir, name), d)
        copied += 1
    print(f"備份原文 → {dest}：複製 {copied} 檔，已存在略過 {skipped} 檔")
    if skipped and not copied:
        print("（原文先前已備份；chapters/ 內若已是譯文，請從 chapters_original/ 讀原文。）")
    return 0


# ---------- detect ----------

def _ratios(text: str) -> tuple[float, float, int]:
    body = re.sub(r"[#>*\-!\[\]()`|]", "", text)
    cjk = len(re.findall(r"[一-鿿㐀-䶿]", body))
    latin = len(re.findall(r"[A-Za-z]", body))
    total = len(re.sub(r"\s", "", body)) or 1
    return cjk / total, latin / total, total


def cmd_detect(files: list[str]) -> int:
    for path in files:
        cjk, latin, total = _ratios(_read(path))
        guess = "中文為主" if cjk >= 0.30 else ("西文為主" if latin >= 0.30 else "混合/其他")
        print(f"{os.path.basename(path):40} CJK {cjk:5.0%}  Latin {latin:5.0%}  "
              f"({total} 字) → {guess}")
    return 0


# ---------- chunks ----------

def cmd_chunks(path: str, max_chars: int) -> int:
    text = _read(path)
    paras = _paragraphs(text)
    blocks: list[list[int]] = []
    cur: list[int] = []
    cur_len = 0
    for i, p in enumerate(paras):
        plen = len(p)
        if cur and cur_len + plen > max_chars:
            blocks.append(cur)
            cur, cur_len = [], 0
        cur.append(i)
        cur_len += plen
    if cur:
        blocks.append(cur)

    print(f"{os.path.basename(path)}：{len(paras)} 段，切成 {len(blocks)} 塊"
          f"（上限 {max_chars} 字/塊）")
    if len(blocks) == 1:
        print("  → 可一次翻完，無需分塊。")
    for bi, b in enumerate(blocks, 1):
        chars = sum(len(paras[i]) for i in b)
        print(f"  塊 {bi}: 段 {b[0]+1}–{b[-1]+1}（{len(b)} 段，約 {chars} 字）")
    print("提示：逐塊翻譯後，依序串接成完整全文寫回，務必每塊都翻、不跳段。")
    return 0


# ---------- verify ----------

def cmd_verify(orig: str, trans: str) -> int:
    po, pt = _paragraphs(_read(orig)), _paragraphs(_read(trans))
    no, nt = len(po), len(pt)
    print(f"原文段數 {no}　譯文段數 {nt}")
    warn = False
    if nt < no * 0.9:
        print(f"⚠ 譯文段落明顯偏少（< 原文 90%），可能漏譯整段，請逐段核對。")
        warn = True
    elif nt < no:
        print(f"△ 譯文段落略少於原文（差 {no - nt} 段），確認是否為合理合併。")
    # 標示原文有內容、譯文對應位置疑似空缺的尾段
    if nt < no:
        for i in range(nt, no):
            head = re.sub(r"\s+", " ", po[i])[:40]
            print(f"   未對應原文段 {i+1}: {head}…")
    if not warn and nt >= no:
        print("✓ 段落數無缺漏跡象（仍建議抽段核對人名／專有名詞與通順度）。")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, rest = argv[1], argv[2:]
    flags = {a for a in rest if a.startswith("--")}
    pos = [a for a in rest if not a.startswith("--")]
    if cmd == "backup" and pos:
        return cmd_backup(pos[0])
    if cmd == "detect" and pos:
        return cmd_detect(pos)
    if cmd == "chunks" and pos:
        mc = 3500
        for fl in flags:
            if fl.startswith("--max-chars="):
                mc = int(fl.split("=", 1)[1])
        return cmd_chunks(pos[0], mc)
    if cmd == "verify" and len(pos) >= 2:
        return cmd_verify(pos[0], pos[1])
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
