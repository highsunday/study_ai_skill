# PRD：AI 輔助學習 Skill 系統

> 狀態：定稿 v1.1（依 grill-me 訪談結論撰寫，2026-06-02；5 項開放決策已拍板）

---

## 1. 背景與目標

把「讀一本書並真正學會」這件事，拆解成一系列可被 **Codex / Claude Code** 調用的 skill。
使用者準備素材（目前以 EPUB 為主），系統協助：

1. 將素材轉成**逐章原文 markdown**。
2. AI **理解全書**，產生一份可重用的「書籍地圖」。
3. 透過兩種學習模式釐清概念。
4. 把釐清/學到的概念，沉澱成**一個概念一個筆記**的乾淨 markdown，可導入 Notion。

**核心理念**：筆記由使用者主動釐清後才產生，不預先把全書灌成知識庫。系統負責「導讀 + 釐清 + 沉澱」，使用者保有學習主導權。

---

## 2. 設計決策摘要（訪談共識）

| 維度 | 決策 |
|---|---|
| 執行環境 | **Claude Code 與 Codex 對等支援** → skill 以平台中立 markdown 指令撰寫，需要計算的部分內附 script |
| EPUB 轉換 | 納入系統，**做成一個 skill** |
| skill 切分 | **4 個原子 skill + 2 個入口 skill** |
| 「理解素材」產物 | 產生持久的**書籍地圖**（每章摘要 + 主題/概念索引） |
| 專案範圍 | **多本書**，按書分子資料夾 |
| 模式一「關鍵問題」 | **導讀問題清單**（幫使用者聚焦，再由使用者主動提問） |
| 筆記粒度 | **一個概念一個筆記** |
| 模式二 | **規畫層 + 導回逐章**（複用模式一原子 skill） |
| 狀態銜接 | `sessions/` **持久狀態檔**；Q&A 落檔供「寫筆記」使用 |
| 筆記格式 | **純乾淨 markdown，不加 frontmatter**；初版**不做概念間互連** |
| 轉換實作 | skill **內附固定 Python script**（標準庫，agent 負責執行與檢查） |
| 語言 | 地圖/大綱/問題/筆記一律**繁體中文** |
| 進度顆粒度 | 追蹤到**概念層級**（哪些概念已成筆記） |
| 模式二範圍 | 目標可**跨多本書**選章 |
| 檔名 | 章節與概念筆記用**中文檔名** |

---

## 3. 使用者與情境

- **使用者**：想透過 AI 有系統地讀完一本書、並留下可複習筆記的學習者（即本專案作者）。
- **執行者**：Codex 或 Claude Code agent，依 skill 指令操作檔案、與使用者對話。

**兩種進入情境**

- **情境 A（逐章精讀）**：「我要一章一章把這本書讀懂。」
- **情境 B（目標導向）**：「我帶著一個問題/目標，幫我規畫該讀哪些章，再帶我讀。」

---

## 4. 系統架構

### 4.1 資料夾結構

```
codex_for_learning/
├─ sources/                     # 原始素材（.epub 等）
├─ books/
│  └─ <book-slug>/
│     ├─ chapters/              # 逐章原文 markdown：01-章節標題.md, 02-...
│     ├─ chapters_original/     # （僅翻譯書籍時）翻譯前的原文備份
│     ├─ map.md                 # 書籍地圖（理解產物）
│     └─ sessions/              # 該書的跨 skill 持久狀態
│        ├─ progress.md         #   進度：讀到哪章、各章/各概念狀態
│        └─ qa/                 #   每章 Q&A log：ch01.md, ch02.md ...
├─ plans/
│  └─ <目標-slug>/              # 模式二課程規畫（可跨多本書）
│     └─ plan.md
├─ notes/
│  └─ <book-slug>/              # 最終概念筆記，一個概念一個檔
│     └─ 概念名.md
└─ skills/                      # 6 個 skill（平台中立 markdown + 內附 script）
```

- `<book-slug>`：由書名產生的 kebab-case 短代號（例：`our-dollar`）。
- 章節檔名：`NN-<章節標題>.md`，`NN` 為兩位數序號（對應 spine/toc 順序），標題用**中文**。
- 概念筆記檔名直接用**中文概念名**（例：`notes/our-dollar/鑄幣稅.md`）。
- 模式二的課程規畫放在頂層 `plans/<目標-slug>/plan.md`，可引用多本書的章節。

### 4.2 跨 skill 狀態約定

- 所有 skill **啟動時先讀** `books/<slug>/sessions/progress.md` 取得當前脈絡。
- `progress.md` 記錄：當前 book-slug、目前章節、各章狀態（未讀/已導讀/已釐清），以及**概念層級**狀態（每個釐清過的概念是否已成筆記）、最後更新時間。
- 「提問釐清」skill 把該章 Q&A 追加寫入 `sessions/qa/chNN.md`，供「寫筆記」取用。
- 狀態檔皆為人類可讀 markdown，使用者可手動編輯。

---

## 5. Skill 規格

### 原子 skill

#### S1. `epub-to-markdown`（轉換）
- **觸發**：使用者提供 `sources/*.epub`，要求轉成章節 markdown。
- **實作**：skill 內附 `convert.py`（僅用 Python 標準庫：`zipfile` + `xml`/`html.parser`）。
  - 解 zip → 讀 `content.opf` 的 spine 與 `toc.ncx`/nav → 依章節切分 → 清成 markdown。
- **行為**：
  1. agent 執行 `convert.py <epub> books/<slug>/chapters/`。
  2. 產生 `chapters/NN-<slug>.md`；產出後 agent 抽查章數、標題、亂碼，回報摘要給使用者確認。
- **輸出**：`books/<slug>/chapters/*.md`，並在 `progress.md` 初始化各章為「未讀」。

#### S1.5 `translate-chapters`（翻譯，僅非目標語言書籍）
- **觸發**：`chapters/` 不是使用者要讀的語言（如英文原版書）。接在 S1 之後、S2 之前。
- **實作**：翻譯由 agent 親自完成（機器翻譯品質不符要求）；`helper.py`（標準庫）負責備份、語言偵測（CJK/拉丁比例）、超長分塊、漏譯驗收。
- **行為**：偵測需翻章節 → 備份原文到 `chapters_original/` → 逐章翻譯（超長章節內部分塊翻再無縫串接，確保一字不漏）→ `verify` 比對段落數驗收。
- **翻譯要求**：一字不漏、通順、人名保原文、專有名詞原文/譯名對照、保留 markdown 結構與圖片連結。
- **輸出**：原地覆蓋 `chapters/`（變目標語言），原文留 `chapters_original/`。通用支援任意目標語言，預設繁體中文。

#### S2. `build-book-map`（理解 → 書籍地圖）
- **觸發**：章節 markdown 就緒後。
- **行為**：逐章掃讀，為每章產出「一段摘要」+ 列出該章涉及的主題/概念。彙整成全書概念索引（概念 → 出現章節）。
- **輸出**：`books/<slug>/map.md`，含：書名、章節清單、每章摘要、全書概念索引。
- **用途**：模式二靠它篩章/排序；模式一靠它做導讀。

#### S3. `clarify`（提問釐清）
- **觸發**：使用者針對某章主動提問。
- **行為**：agent 依該章原文 + 地圖回答，進行多輪對話釐清概念；過程中可反問確認理解。
- **輸出**：把這一章的 Q&A 追加寫入 `sessions/qa/chNN.md`（問題、解答、釐清的概念名）。更新 `progress.md` 該章為「已釐清」。

#### S4. `write-note`（寫筆記）
- **觸發**：使用者說「把某概念寫成筆記」。
- **行為**：以**單一概念**為單位，綜合該章原文、地圖、`sessions/qa/chNN.md`，寫成一份自足、好讀的概念筆記。
  - 純乾淨 markdown，**不加 frontmatter**。
  - 正文第一行為概念標題（`# 概念名`）。
  - 結尾以一行輕量標註來源（例：`> 來源：《書名》第 N 章`），方便回溯但不污染 Notion 導入。
  - 初版**不做概念間互連**（各筆記自足獨立）。
- **輸出**：`notes/<book-slug>/概念名.md`。更新 `progress.md`（標記該概念已成筆記）。

### 入口 skill

#### E1. `study-chapter`（模式一：逐章精讀）
端到端編排：
1. 讀 `progress.md` 決定/詢問當前章節。
2. 依 `map.md` + 該章原文，產出**章節大綱**與**導讀問題清單**（值得搞懂的問題）。
3. 邀請使用者針對不懂的主動提問 → 內部調用 `clarify`。
4. 釐清後提示使用者可調用 `write-note` 沉澱概念。
5. 更新進度，引導至下一章。

#### E2. `plan-course`（模式二：目標導向）
1. 與使用者對話**釐清目標/問題**。
2. 掃讀**所有已建地圖的書**（可跨多本書），用各 `map.md` **篩選並排序**相關章節，產出課程規畫（讀哪些書的哪些章、順序、每章要抓什麼）。
3. 寫入 `plans/<目標-slug>/plan.md`（引用 `<book-slug>` + 章節）。
4. **導回** `study-chapter`，依規畫順序逐章進行（複用 S2–S4），跨書時自動切換對應書的 `chapters/` 與 `sessions/`。

---

## 6. 端到端流程

> 若書籍非目標語言，`epub-to-markdown` 後先插入 `translate-chapters`，再進 `build-book-map`。

**情境 A**
`epub-to-markdown` →（必要時 `translate-chapters`）→ `build-book-map` → `study-chapter`（內含 `clarify`）→ `write-note` → 下一章…

**情境 B**
`epub-to-markdown` →（必要時 `translate-chapters`）→ `build-book-map` → `plan-course` → （依規畫）`study-chapter` → `clarify` → `write-note` …

---

## 7. 技術約束

- skill 本體為平台中立 markdown 指令；Claude Code 與 Codex 皆可解讀。需各自的 skill manifest 時，提供對照的薄包裝，核心指令共用。
- 計算密集/需確定性的步驟（EPUB 解析）一律走內附 script，agent 只負責執行與驗收。
- 轉換 script 僅依賴 Python 標準庫，避免額外安裝。
- 所有中間產物與狀態為人類可讀 markdown，可手動修正。

---

## 8. 非目標（本版不做）

- 不預先把全書灌成完整知識庫（違反「使用者主導」理念）。
- 不做 AI 出題/測驗模式（關鍵問題僅為導讀）。
- 不做 Notion 雙向同步或 API 寫入；只產出可被 Notion 導入的 markdown。
- 不支援 EPUB 以外格式的轉換（PDF/網頁留待後續）。

---

## 9. 已定案決策（原開放項）

1. **語言**：地圖、大綱、導讀問題、筆記一律**繁體中文**。
2. **概念筆記互連**：初版**不做**，各筆記自足獨立。
3. **進度顆粒度**：`progress.md` 記錄到**概念層級**（哪些概念已成筆記）。
4. **跨書目標**：模式二**可跨多本書**選章，規畫存於頂層 `plans/`。
5. **檔名**：章節與概念筆記皆用**中文檔名**。
