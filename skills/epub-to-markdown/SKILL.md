---
name: epub-to-markdown
description: 把一本 EPUB 轉成逐章原文 markdown，建立 books/<slug>/chapters/ 與章節索引，並初始化學習進度。當使用者提供 .epub 或說「把這本書轉成 markdown / 開始讀某本書」時使用。這是所有學習流程的第一步。
---

# epub-to-markdown

把 `sources/` 裡的 EPUB 轉成**逐章原文 markdown**，作為後續所有學習 skill 的素材來源。
切章與文字轉換由內附的 `convert.py`（純 Python 標準庫）負責，你（執行者）負責決定書本代號、執行、**驗收品質**、初始化進度檔，並把結果回報給使用者。

## 何時使用
- 使用者提供一個 `.epub`，或說「把這本書轉成 markdown」「我要開始讀《X》」。
- 這是 pipeline 的起點，後面接 `build-book-map`。

## 產出物
```
books/<book-slug>/
├─ chapters/
│  ├─ NN-章節標題.md      # 逐章原文（27 正文章 + 序/誌謝/注釋等輔文）
│  ├─ image/...           # 正文引用的圖檔（連結保持有效）
│  └─ _index.md           # 章節結構索引（含「第N部」分組），build-book-map 的依據
└─ sessions/
   └─ progress.md         # 學習進度（本 skill 初始化）
```

## 步驟

1. **確認素材與決定 book-slug**
   - 確認 EPUB 在 `sources/`。
   - 決定一個簡短的英文 kebab-case `book-slug`（例：《Our Dollar, Your Problem》→ `our-dollar`）。若使用者沒指定，依書名提議一個並沿用。

2. **執行轉換**
   ```bash
   python3 skills/epub-to-markdown/convert.py sources/<book>.epub books/<book-slug>/chapters/
   ```
   - 選用參數 `--min-words=N`：低於 N 字且非「第N章/部」的頁面會被當雜項略過（預設 50）。切章把該留的內容濾掉時才需調整。

3. **驗收切章品質**（重要——你要實際看，不能只看 script 回報成功）
   - 讀 `chapters/_index.md`，確認：章節數合理、「第N部」分組正確、沒有把正文誤判成輔文或漏章。
   - 抽看 1–2 個章節檔開頭，確認：標題正確、是繁體中文正文、無亂碼、段落完整、圖片連結指向已複製的 `image/`。
   - 若發現切章異常（例如多章黏在一檔、或正文被略過），調整 `--min-words` 重跑，或回報問題與使用者討論。**不要在品質有問題時就往下走。**

4. **初始化進度檔** `books/<book-slug>/sessions/progress.md`
   - 依 `_index.md` 列出所有正文章與輔文，每章狀態初始為「未讀」。
   - 模板：
     ```markdown
     # 學習進度：<書名>

     - book-slug: <book-slug>
     - 來源: sources/<book>.epub
     - 目前章節: （尚未開始）
     - 最後更新: <YYYY-MM-DD>

     ## 章節狀態
     狀態：未讀 / 已導讀 / 已釐清

     | 序 | 章節 | 狀態 |
     |----|------|------|
     | 03 | 第一章 主導貨幣的形成 | 未讀 |
     | …  | …    | 未讀 |

     ## 已成筆記的概念
     （概念層級進度；由 write-note 追加）
     - 尚無
     ```

5. **回報摘要**給使用者：book-slug、共幾正文章/輔文、分幾部、圖片數、進度檔位置，並建議下一步執行 `build-book-map`。

## 注意
- 章節**檔名含半形空格**（如 `03-第一章 主導貨幣的形成.md`）。在 shell 引用時務必加引號；在 markdown 連結中把空格寫成 `%20`（`_index.md` 已自動處理）。
- `convert.py` 只依賴 Python 標準庫，無需安裝任何套件。
- 轉換是冪等的：重跑會覆蓋 `chapters/`。重跑前若已開始學習，注意別覆蓋掉 `sessions/`（本 skill 不動 sessions 既有內容，只在缺少時建立 progress.md）。
