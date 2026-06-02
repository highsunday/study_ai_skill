#!/usr/bin/env python3
"""EPUB → 逐章 markdown 轉換器。

僅依賴 Python 標準庫。依 EPUB 的 spine 順序輸出章節，標題取自 toc.ncx
（找不到時退回內文標題）。每個 spine 項目輸出一個 markdown 檔，檔名為
``NN-章節標題.md``（NN 為兩位數序號）。

用法:
    python3 convert.py <book.epub> <out_chapters_dir> [--manifest]

  <out_chapters_dir>  章節 markdown 輸出目錄（通常是 books/<slug>/chapters/）
  --manifest          額外輸出一份 _manifest.tsv（序號/標題/來源檔/字數），
                      供 agent 驗收切章品質。
"""
from __future__ import annotations

import os
import re
import sys
import zipfile
from html.parser import HTMLParser
from urllib.parse import unquote
from xml.etree import ElementTree as ET


# ---------- EPUB 容器解析 ----------

def _ns(tag: str) -> str:
    """去掉 XML namespace，只留 local name。"""
    return tag.rsplit("}", 1)[-1]


def find_opf_path(zf: zipfile.ZipFile) -> str:
    data = zf.read("META-INF/container.xml")
    root = ET.fromstring(data)
    for el in root.iter():
        if _ns(el.tag) == "rootfile":
            return el.attrib["full-path"]
    raise RuntimeError("container.xml 找不到 rootfile")


def parse_opf(zf: zipfile.ZipFile, opf_path: str):
    """回傳 (base_dir, spine_hrefs, manifest_id_to_href)。"""
    root = ET.fromstring(zf.read(opf_path))
    base = os.path.dirname(opf_path)

    id_to_href = {}
    for el in root.iter():
        if _ns(el.tag) == "item":
            id_to_href[el.attrib["id"]] = el.attrib["href"]

    spine = []
    for el in root.iter():
        if _ns(el.tag) == "itemref":
            idref = el.attrib["idref"]
            if idref in id_to_href:
                spine.append((idref, id_to_href[idref]))
    return base, spine, id_to_href


def parse_toc(zf: zipfile.ZipFile, base: str, id_to_href: dict):
    """回傳 {href_without_anchor: title}。優先 toc.ncx，退回 nav。"""
    titles: dict[str, str] = {}
    candidates = [h for h in id_to_href.values() if h.endswith(".ncx")]
    candidates += [h for h in id_to_href.values() if "toc" in h.lower() and h.endswith((".xhtml", ".html"))]
    for href in candidates:
        path = os.path.normpath(os.path.join(base, href))
        try:
            raw = zf.read(path)
        except KeyError:
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        if href.endswith(".ncx"):
            for nav in root.iter():
                if _ns(nav.tag) != "navPoint":
                    continue
                label = src = None
                for ch in nav.iter():
                    if _ns(ch.tag) == "text" and label is None:
                        label = (ch.text or "").strip()
                    if _ns(ch.tag) == "content" and src is None:
                        src = ch.attrib.get("src")
                if label and src:
                    key = unquote(src.split("#", 1)[0])
                    titles.setdefault(os.path.basename(key), label)
        if titles:
            break
    return titles


# ---------- XHTML → markdown ----------

_BLOCK = {"p", "div", "section", "article", "header", "footer",
          "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote",
          "tr", "br", "figure", "figcaption"}
_SKIP = {"script", "style", "head"}


class _MdParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._buf: list[str] = []
        self._skip_depth = 0
        self._list_stack: list[str] = []

    def _flush(self, prefix: str = ""):
        text = re.sub(r"[ \t]+", " ", "".join(self._buf)).strip()
        self._buf = []
        if text:
            self.out.append(prefix + text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in _SKIP:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in ("ul", "ol"):
            self._flush()
            self._list_stack.append(tag)
        elif tag == "li":
            self._flush()
        elif re.fullmatch(r"h[1-6]", tag):
            self._flush()
        elif tag == "br":
            self._buf.append("\n")
        elif tag == "img":
            src = a.get("src", "")
            alt = a.get("alt", "").strip() or "圖片"
            self._buf.append(f"![{alt}]({src})")
        elif tag in ("strong", "b"):
            self._buf.append("**")
        elif tag in ("em", "i"):
            self._buf.append("*")
        elif tag == "blockquote":
            self._flush()

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if re.fullmatch(r"h[1-6]", tag):
            level = int(tag[1])
            self._flush(prefix="#" * level + " ")
        elif tag == "li":
            self._flush(prefix="- ")
        elif tag in ("ul", "ol"):
            if self._list_stack:
                self._list_stack.pop()
        elif tag == "blockquote":
            self._flush(prefix="> ")
        elif tag in ("strong", "b"):
            self._buf.append("**")
        elif tag in ("em", "i"):
            self._buf.append("*")
        elif tag in _BLOCK:
            self._flush()

    def handle_data(self, data):
        if self._skip_depth:
            return
        self._buf.append(data)

    def close(self):
        super().close()
        self._flush()
        return self.out


def xhtml_to_md(raw: bytes) -> tuple[str, str | None]:
    """回傳 (markdown_body, first_heading_text)。"""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", "replace")
    p = _MdParser()
    p.feed(text)
    lines = p.close()
    first_heading = None
    for ln in lines:
        m = re.match(r"#{1,6}\s+(.*)", ln)
        if m:
            first_heading = m.group(1).strip()
            break
    body = "\n\n".join(lines).strip() + "\n"
    return body, first_heading


# ---------- 檔名 ----------

_BAD = re.compile(r'[\\/:*?"<>|\n\t]+')


def safe_filename(title: str) -> str:
    title = _BAD.sub(" ", title).strip()
    title = re.sub(r"\s+", " ", title)
    return title[:80] if len(title) > 80 else title


# ---------- 結構分類 ----------

# 支援中文（第N部/第N章）與英文（Part I / I. / Chapter 3 / 3.）編號
_PART_RE = re.compile(r"^(第[一二三四五六七八九十百零]+部|Part\s+[\dIVXLCDM]|[IVXLCDM]{1,5}\.\s)")
_CHAP_RE = re.compile(r"^(第[一二三四五六七八九十百零]+章|Chapter\s+\d|\d+\.\s)")


def classify(title: str, words: int, min_words: int) -> str:
    """part（部/篇）/ chapter（正文章）/ aux（序、附錄、索引等）/ skip（雜項）。"""
    if _PART_RE.match(title):
        return "part"
    if _CHAP_RE.match(title):
        return "chapter"
    if words >= min_words:
        return "aux"
    return "skip"


# ---------- 主流程 ----------

def convert(epub_path: str, out_dir: str, min_words: int = 50,
            write_index: bool = True) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    with zipfile.ZipFile(epub_path) as zf:
        opf_path = find_opf_path(zf)
        base, spine, id_to_href = parse_opf(zf, opf_path)
        titles = parse_toc(zf, base, id_to_href)

        rows = []  # 完整 spine 對照（含 skip/part），供 index 與驗收
        emitted = []  # 實際輸出的章節
        images: set[str] = set()  # 被正文引用、待複製的圖檔（相對 base）
        seq = 0
        current_part = None

        def emit(kind, title, href_clean, body):
            nonlocal seq
            seq += 1
            fname = f"{seq:02d}-{safe_filename(title)}.md"
            content = body if body.lstrip().startswith("#") else f"# {title}\n\n{body}"
            with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as f:
                f.write(content)
            for m in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", body):
                images.add(m.lstrip("./"))
            return fname

        for idref, href in spine:
            href_clean = unquote(href.split("#", 1)[0])
            path = os.path.normpath(os.path.join(base, href_clean))
            try:
                raw = zf.read(path)
            except KeyError:
                continue
            body, first_heading = xhtml_to_md(raw)
            title = titles.get(os.path.basename(href_clean)) or first_heading or idref
            words = len(re.sub(r"\s+", "", re.sub(r"[#>*\-!\[\]()]", "", body)))
            kind = classify(title, words, min_words)

            if kind == "part":
                current_part = title
                # 有實質內容的「部/篇」頁（如英文書的 Part 導言）照常輸出，
                # 避免遺失內容；空白分隔頁（如中文書）只作分組、不輸出。
                fname = emit("part", title, href_clean, body) if words >= min_words else None
                row = {"kind": "part", "part": current_part, "title": title,
                       "src": href_clean, "file": fname, "words": words}
                rows.append(row)
                if fname:
                    emitted.append(row)
                continue
            if kind == "skip":
                rows.append({"kind": kind, "part": current_part, "title": title,
                             "src": href_clean, "file": None, "words": words})
                continue

            fname = emit(kind, title, href_clean, body)
            row = {"kind": kind, "part": current_part if kind == "chapter" else None,
                   "title": title, "src": href_clean, "file": fname, "words": words}
            rows.append(row)
            emitted.append(row)

        # 複製被引用的圖檔，維持章節內相對連結有效
        copied = 0
        for img in images:
            img_path = os.path.normpath(os.path.join(base, img))
            try:
                data = zf.read(img_path)
            except KeyError:
                continue
            dest = os.path.join(out_dir, img)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
            copied += 1

    if write_index:
        _write_index(out_dir, rows)
    return {"rows": rows, "emitted": emitted, "out_dir": out_dir,
            "images_copied": copied}


def _write_index(out_dir: str, rows: list[dict]):
    """輸出人類可讀、agent 可解析的結構索引。"""
    lines = ["# 章節索引", "",
             "> 由 epub-to-markdown 自動產生。`build-book-map` 以此為書本結構依據。", ""]
    cur_part = "__none__"
    for r in rows:
        if r["kind"] == "skip":
            continue
        if r["kind"] == "part":
            lines.append("")
            lines.append(f"## {r['title']}")
            cur_part = r["title"]
            if r["file"]:  # 有內容的部/篇導言，列出可讀連結
                href = r["file"].replace(" ", "%20")
                lines.append(f"- [篇前言] [{r['title']}]({href}) — {r['words']} 字")
            continue
        tag = "正文" if r["kind"] == "chapter" else "輔文"
        href = r["file"].replace(" ", "%20")
        lines.append(f"- [{tag}] [{r['title']}]({href}) — {r['words']} 字")
    lines.append("")
    with open(os.path.join(out_dir, "_index.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = {a for a in argv[1:] if a.startswith("--")}
    if len(args) < 2:
        print(__doc__)
        return 2
    epub_path, out_dir = args[0], args[1]
    if not os.path.isfile(epub_path):
        print(f"找不到 epub：{epub_path}", file=sys.stderr)
        return 1
    min_words = 50
    for fl in flags:
        if fl.startswith("--min-words="):
            min_words = int(fl.split("=", 1)[1])
    res = convert(epub_path, out_dir, min_words=min_words)
    emitted, rows = res["emitted"], res["rows"]
    chapters = [r for r in emitted if r["kind"] == "chapter"]
    aux = [r for r in emitted if r["kind"] == "aux"]
    part_files = [r for r in emitted if r["kind"] == "part"]
    skipped = [r for r in rows if r["kind"] == "skip"]
    parts = [r for r in rows if r["kind"] == "part"]
    print(f"輸出 {len(emitted)} 個檔案（{len(chapters)} 正文章 + "
          f"{len(part_files)} 篇導言 + {len(aux)} 輔文）→ {out_dir}")
    print(f"分組 {len(parts)} 部/篇；略過 {len(skipped)} 個雜項頁（封面/分隔/圖頁）；"
          f"複製 {res.get('images_copied', 0)} 張圖")
    for r in emitted:
        tag = {"chapter": "章", "part": "篇", "aux": "輔"}[r["kind"]]
        print(f"  [{tag}] {r['words']:>6} 字  {r['file']}")
    if skipped:
        print("略過：", ", ".join(s["title"] for s in skipped))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
