# taipei-events 雙北活動

收集臺北市、新北市的展覽、市集、節慶、演唱會、親子活動與景點，
每天自動更新網站，並在台北時間中午 12:05 用 Telegram 推播一則日報。

- 網站：https://wendelinxin.github.io/taipei-events/
- 全部使用免費服務：GitHub Pages（網站）＋ GitHub Actions（每日排程）

## 資料來源

| 來源 | 內容 |
|---|---|
| 臺北旅遊網 Open API | 臺北活動展演、景點 |
| 臺北市資料大平臺：臺北市立動物園行事曆 | 動物園活動（每週場次已合併為一筆） |
| 新北市資料開放平臺 | 文化局藝文活動、市府近期活動、客家文化活動、觀光景點 |
| 文化部藝文資訊平台 | 音樂、親子、展覽、演唱會等（只取雙北場次） |

## 運作方式

1. `scripts/build.py` 抓取所有來源 → 統一格式 → 產生摘要、判斷類別與行政區 → 去除重複
2. 用 `data/seen.json` 記錄每筆活動第一次出現的日期，判斷「今日新增」
   （第一次執行只建立基準，不算新增）
3. 結果寫到 `site/data/*.json`，部署到 GitHub Pages
4. `scripts/notify.py` 組出日報，等到台北 12:05 送到 Telegram

某個來源抓取失敗時會沿用前一天的資料，並在推播最後註明。

GitHub 的排程不保證準時，負載高時可能整次被跳過，所以 workflow 設了 4 個排程
（台北 11:20、11:47、12:13、12:41）。推播成功後記在 `data/state.json`，
後面的排程看到當天已推播就直接略過，一天只會收到一則。

## 第一次設定（只需要做一次）

### 1. 開啟 GitHub Pages
repo 的 **Settings → Pages → Build and deployment → Source** 選 **GitHub Actions**。

### 2. 建立 Telegram Bot
1. 在 Telegram 找 **@BotFather**，傳 `/newbot`，依指示取名，取得 **Bot Token**。
2. 找到你的新 Bot，傳一句 `/start`。
3. 用瀏覽器開 `https://api.telegram.org/bot<你的Token>/getUpdates`，
   找到 `"chat":{"id":123456789` 這串數字，就是 **Chat ID**。

### 3. 把 Token 放進 repo secrets
**Settings → Secrets and variables → Actions → New repository secret**，新增兩個：

| 名稱 | 值 |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Bot Token |
| `TELEGRAM_CHAT_ID` | Chat ID |

Token 只存在 GitHub secrets，不會出現在程式碼或網站上。

### 4. 手動測試一次
**Actions → 每日更新與推播 → Run workflow**，勾選「要推播 Telegram 嗎？」，幾分鐘後應該會收到訊息。

### 5. 用 cron-job.org 準時觸發（建議）

GitHub 排程常延遲好幾個小時，所以改由免費的 cron-job.org 每天 11:50 觸發，
workflow 會等到 12:05 推播。GitHub 自己的排程保留為備援，當天已推過就自動略過。

**(1) 建立 GitHub Token**（只給這個 repo、只能觸發 Actions）
1. GitHub 右上頭像 → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token
2. Token name：`cron-job taipei-events`；Expiration：選 1 年（到期要重建）
3. Repository access：**Only select repositories** → `taipei-events`
4. Permissions → Repository permissions → **Actions：Read and write**（其他都不用）
5. 產生後複製 Token（只會顯示一次）

**(2) 在 cron-job.org 建立排程**
1. 到 https://cron-job.org 註冊並登入 → Create cronjob
2. URL：`https://api.github.com/repos/WendelinXin/taipei-events/actions/workflows/daily.yml/dispatches`
3. Execution schedule：Custom → 每天 **11:50**，Time zone 選 **Asia/Taipei**
4. Advanced：
   - Request method：**POST**
   - Headers：
     - `Authorization`：`Bearer 你的Token`
     - `Accept`：`application/vnd.github+json`
     - `Content-Type`：`application/json`
   - Request body：`{"ref":"main","inputs":{"notify":"true","wait":"true"}}`
5. 儲存後按 **Test run**，回應 **204** 就成功（會真的跑一次，當天沒推過的話會推播）

## 網站快捷鍵

| 按鍵 | 功能 |
|---|---|
| `/` | 跳到搜尋框 |
| `j` / `k` | 下一筆／上一筆 |
| `c` | 複製選取項目的資訊＋連結 |
| `l` | 只複製連結 |
| `o` | 開啟原始網頁 |
| `Enter` | 展開／收合完整說明 |
| `1` / `2` | 切換活動／景點 |
| `Esc` | 清除篩選 |
| `?` | 顯示快捷鍵說明 |

篩選條件會寫進網址，可以存成書籤（例如「本週末新北親子」）。

## 本機開發

```bash
pip install -r requirements.txt
python -m pytest -q              # 單元測試（不需連網）
python scripts/build.py          # 抓資料
python scripts/notify.py --dry-run   # 預覽推播訊息
cd site && python -m http.server 8000  # 開 http://localhost:8000 看網站
```

## 調整

- 類別判斷的關鍵字：`scripts/common.py` 的 `_KEYWORD_RULES`
- 推播列出筆數：`scripts/notify.py` 的 `MAX_NEW`、`MAX_WEEKEND`
- 推播時間：`.github/workflows/daily.yml` 的 cron 與 `--wait-until`
