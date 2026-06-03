---
name: translate-chapters
description: 把 books/{slug}/chapters/ 的章節原文翻譯成目標語言（預設繁體中文），原地覆蓋、原文備份到 chapters_original/。當 epub 轉出的章節不是使用者的語言（例如英文書）時使用，接在 epub-to-markdown 之後、build-book-map 之前。翻譯由你（執行者）親自完成，一字不漏。
---

# translate-chapters

把章節 markdown 翻成**目標語言**（預設繁體中文），讓後續學習流程都在使用者的語言上進行。
翻譯是語言工作，**由你親自完成**；機械步驟（備份、語言偵測、超長分塊）交給 `helper.py`。

## 何時使用
- `chapters/` 的內容不是使用者要讀的語言（如英文原版書）。
- 先 `epub-to-markdown`，翻譯後再 `build-book-map`（讓地圖／筆記都是目標語言）。
- 若 `detect` 顯示章節已是目標語言（如中文書），**不需要翻**，直接跳到 build-book-map。

## 翻譯指令（核心——逐章/逐塊翻譯時嚴格遵守）
> 請將所有內容**一字不漏**地翻譯成「目標語言」（預設繁體中文），並確保對該語言讀者讀起來通順自然。
> **人名保持原文**；專有名詞採原文與譯名對照（以不影響可讀性為主）。
> 保留原 markdown 結構：標題層級（`#`/`##`…）、段落、清單、引用、圖片連結 `![..](image/..)` 一律原樣保留，只翻文字。
> **絕對不要遺漏任何一句話，不要摘要、不要省略、不要只翻一部分。** 必須是完整全文。

關於長度：使用者的要求是「完整、不省略」。當一章很長、單次輸出可能被截斷時，採**內部分塊**翻譯——把連續段落分成數塊、逐塊套用上述指令翻譯，再**依序無縫串接成完整全文**寫回。最終產出仍是一整篇、一句不漏；分塊只是避免被截斷的手段，不是省略的藉口。

## 步驟

1. **確認目標語言與範圍**
   - 預設目標語言＝繁體中文；若使用者另指定則用其指定。
   - 跑 `detect` 判斷哪些章節需要翻：
     ```bash
     python3 skills/translate-chapters/helper.py detect books/<slug>/chapters/*.md
     ```
   - 已是目標語言的章節跳過。與使用者確認是否包含長輔文（如「注釋」可能上萬字）。

2. **備份原文**（翻譯前必做，保護原文、可安全重跑）
   ```bash
   python3 skills/translate-chapters/helper.py backup books/<slug>/chapters/
   ```
   原文複製到 `books/<slug>/chapters_original/`。**之後一律從 `chapters_original/` 讀原文**，把譯文寫回 `chapters/`。

3. **逐章翻譯**（對每個需翻的章節）
   - 先看是否需分塊：
     ```bash
     python3 skills/translate-chapters/helper.py chunks "books/<slug>/chapters_original/NN-標題.md"
     ```
   - 單塊：一次讀原文、套用「翻譯指令」翻完整章，寫回 `chapters/NN-標題.md`（覆蓋）。
   - 多塊：依 `chunks` 給的段落範圍逐塊翻譯，**每塊都翻、不跳段**，依序串接成完整全文後寫回同一檔。先寫第一塊、後續用 append/Edit 接上，確保不遺漏也不被截斷。
   - 檔名維持不變（檔名是穩定識別碼）；章節內的 `# 標題` 會隨內文一起翻成目標語言。

4. **回報**：翻了哪幾章、目標語言、原文備份位置；提醒 `_index.md` 與 `progress.md` 的顯示標題仍為原文（檔名未變），若需要可一併在地化。建議下一步 `build-book-map`。

## 注意
- `helper.py` 只依賴 Python 標準庫。
- 翻譯**不可**用 script 自動完成（機器翻譯品質不符要求）；script 只做備份/偵測/分塊。
- 冪等性：`backup` 不覆蓋既有原文備份；重翻某章時從 `chapters_original/` 讀、覆蓋 `chapters/`。
- 圖片在 `chapters/image/`，翻譯不動圖檔，只保留章節內的相對連結。
