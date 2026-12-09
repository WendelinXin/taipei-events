/* 雙北活動網站主程式：載入資料、篩選、渲染卡片、快捷鍵與複製。
 * 不使用任何框架，直接操作 DOM；篩選條件同步到網址，方便存成書籤。
 */
(() => {
  "use strict";

  // ===== 常數與狀態 =====
  const EVENT_CATEGORIES = ["展覽", "市集", "節慶", "演唱會", "親子", "音樂表演", "其他活動"];
  const TAIPEI = ["中正區", "大同區", "中山區", "松山區", "大安區", "萬華區", "信義區", "士林區", "北投區", "內湖區", "南港區", "文山區"];
  const NTPC = ["板橋區", "三重區", "中和區", "永和區", "新莊區", "新店區", "樹林區", "鶯歌區", "三峽區", "淡水區", "汐止區", "瑞芳區", "土城區", "蘆洲區", "五股區", "泰山區", "林口區", "深坑區", "石碇區", "坪林區", "三芝區", "石門區", "八里區", "平溪區", "雙溪區", "貢寮區", "金山區", "萬里區", "烏來區"];
  const PAGE_SIZE = 60; // 每次渲染幾張卡片，避免一次塞上千個節點

  const state = {
    tab: "events",       // events | attractions
    q: "",               // 關鍵字
    range: "all",        // all | today | weekend | 7 | 30 | custom
    from: "", to: "",    // 自訂日期區間
    city: "",            // "" | 臺北市 | 新北市
    districts: new Set(),
    cats: new Set(),
    onlyNew: false,
  };
  const data = { events: [], attractions: [], date: "", generated: "" };
  let filtered = [];     // 目前篩選結果
  let shown = 0;         // 已渲染的筆數
  let selected = -1;     // 鍵盤選取的索引（在 filtered 裡）

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  // ===== 日期工具（一律以台北時間計算「今天」） =====
  function todayTPE() {
    // en-CA 格式剛好是 YYYY-MM-DD
    return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Taipei" }).format(new Date());
  }
  function addDays(iso, n) {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }
  function weekday(iso) { return new Date(iso + "T00:00:00Z").getUTCDay(); } // 0=週日
  function fmtDate(iso) { return iso ? iso.replaceAll("-", "/") : ""; }
  function rangeText(ev) {
    if (!ev.end || ev.end === ev.start) return fmtDate(ev.start);
    return `${fmtDate(ev.start)} – ${fmtDate(ev.end)}`;
  }

  /** 依目前日期篩選設定算出 [起, 訖]；全部則回傳 null。 */
  function dateWindow() {
    const t = todayTPE();
    switch (state.range) {
      case "today": return [t, t];
      case "7": return [t, addDays(t, 6)];
      case "30": return [t, addDays(t, 29)];
      case "weekend": {
        const wd = weekday(t);
        if (wd === 0) return [addDays(t, -1), t];         // 今天週日 → 昨天週六到今天
        const sat = addDays(t, (6 - wd + 7) % 7);
        return [sat, addDays(sat, 1)];
      }
      case "custom": return [state.from || t, state.to || "9999-12-31"];
      default: return null;
    }
  }

  // ===== 篩選 =====
  function matchesKeyword(item) {
    if (!state.q) return true;
    // 多個關鍵字以空白分隔，全部都要符合（AND）
    const hay = item._hay;
    return state.q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => hay.includes(w));
  }

  function applyFilters() {
    const list = state.tab === "events" ? data.events : data.attractions;
    const win = state.tab === "events" ? dateWindow() : null;
    filtered = list.filter((it) => {
      if (state.city && it.city !== state.city) return false;
      if (state.districts.size && !state.districts.has(it.district || "未分區")) return false;
      if (state.cats.size) {
        const cats = state.tab === "events" ? it.categories : it.tags;
        if (!cats.some((c) => state.cats.has(c))) return false;
      }
      if (state.tab === "events") {
        if (state.onlyNew && !it.is_new) return false;
        if (win && !(it.start <= win[1] && (it.end || it.start) >= win[0])) return false;
      }
      return matchesKeyword(it);
    });
    shown = 0;
    selected = -1;
    $("#list").innerHTML = "";
    renderMore();
    updateMeta();
    syncUrl();
  }

  // ===== 渲染 =====
  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function eventCard(ev, idx) {
    const badges = ev.categories.map((c) => `<span class="badge">${esc(c)}</span>`).join("");
    const isNew = ev.is_new ? '<span class="badge new">今日新增</span>' : "";
    const place = [ev.district, ev.venue].filter(Boolean).join("｜");
    const time = ev.time ? `（${esc(ev.time)}）` : "";
    const sources = ev.sources.map((s) => `<a class="src" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>`).join(" · ");
    return `
      <article class="card" data-idx="${idx}" id="card-${idx}">
        <div class="card-head">${isNew}${badges}</div>
        <h3>${esc(ev.title)}</h3>
        <div class="info">📅 ${rangeText(ev)}${time}</div>
        ${place ? `<div class="info">📍 ${esc(place)}</div>` : ""}
        ${ev.summary ? `<p class="summary" title="點一下展開完整說明">${esc(ev.summary)}</p>` : ""}
        <div class="full" hidden>${esc(ev.description)}</div>
        <div class="card-actions">
          <button class="copy" data-act="copy">複製</button>
          <a href="${esc(ev.url)}" target="_blank" rel="noopener">開啟活動頁</a>
          <span class="src">${sources}</span>
        </div>
      </article>`;
  }

  function attractionCard(a, idx) {
    const tags = a.tags.slice(0, 4).map((t) => `<span class="badge">${esc(t)}</span>`).join("");
    const place = [a.city, a.district].filter(Boolean).join(" ");
    return `
      <article class="card" data-idx="${idx}" id="card-${idx}">
        <div class="card-head">${tags}</div>
        <h3>${esc(a.name)}</h3>
        <div class="info">📍 ${esc(place)}${a.address ? "｜" + esc(a.address) : ""}</div>
        ${a.open_time ? `<div class="info">🕘 ${esc(a.open_time.split("\n")[0])}</div>` : ""}
        ${a.ticket ? `<div class="info">🎫 ${esc(a.ticket.split("\n")[0])}</div>` : ""}
        ${a.summary ? `<p class="summary" title="點一下展開完整說明">${esc(a.summary)}</p>` : ""}
        <div class="full" hidden>${esc(a.description)}</div>
        <div class="card-actions">
          <button class="copy" data-act="copy">複製</button>
          ${a.url ? `<a href="${esc(a.url)}" target="_blank" rel="noopener">開啟網頁</a>` : ""}
        </div>
      </article>`;
  }

  /** 再多渲染一頁卡片（「顯示更多」或鍵盤移到底時呼叫）。 */
  function renderMore() {
    const next = filtered.slice(shown, shown + PAGE_SIZE);
    const render = state.tab === "events" ? eventCard : attractionCard;
    $("#list").insertAdjacentHTML("beforeend", next.map((it, i) => render(it, shown + i)).join(""));
    shown += next.length;
    $("#more-btn").hidden = shown >= filtered.length;
    $("#empty").hidden = filtered.length > 0;
  }

  function updateMeta() {
    const label = state.tab === "events" ? "筆活動" : "個景點";
    $("#count").textContent = `共 ${filtered.length} ${label}`;
    $("#updated").textContent = data.generated ? `資料更新：${data.generated.slice(0, 16).replace("T", " ")}` : "";
  }

  // ===== 篩選 UI =====
  function renderCategoryChips() {
    let cats;
    if (state.tab === "events") {
      cats = EVENT_CATEGORIES;
    } else {
      // 景點標籤很多，只列出最常見的 12 個
      const count = {};
      data.attractions.forEach((a) => a.tags.forEach((t) => (count[t] = (count[t] || 0) + 1)));
      cats = Object.entries(count).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([t]) => t);
    }
    $("#cat-chips").innerHTML = cats.map((c) => `<button data-cat="${esc(c)}" class="${state.cats.has(c) ? "on" : ""}">${esc(c)}</button>`).join("");
  }

  function renderDistricts() {
    const list = state.city === "臺北市" ? TAIPEI : state.city === "新北市" ? NTPC : [...TAIPEI, ...NTPC];
    // 切換城市時，移除不屬於該城市的已選行政區
    [...state.districts].forEach((d) => { if (!list.includes(d) && d !== "未分區") state.districts.delete(d); });
    $("#district-list").innerHTML = [...list, "未分區"].map((d) =>
      `<label><input type="checkbox" value="${d}" ${state.districts.has(d) ? "checked" : ""}> ${d}</label>`).join("");
    $("#district-summary").textContent = state.districts.size ? `行政區：${[...state.districts].join("、")}` : "行政區：全部";
  }

  function syncFilterUI() {
    $("#q").value = state.q;
    $$("#date-chips button").forEach((b) => b.classList.toggle("on", b.dataset.range === state.range));
    $("#custom-range").hidden = state.range !== "custom";
    $("#from").value = state.from;
    $("#to").value = state.to;
    $$("#city-chips button").forEach((b) => b.classList.toggle("on", b.dataset.city === state.city));
    $("#only-new").checked = state.onlyNew;
    $$(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === state.tab)));
    $$("[data-only=events]").forEach((el) => (el.hidden = state.tab !== "events"));
    renderCategoryChips();
    renderDistricts();
  }

  // ===== 網址同步：?tab=&q=&range=&from=&to=&city=&dist=&cat=&new=1 =====
  function syncUrl() {
    const p = new URLSearchParams();
    if (state.tab !== "events") p.set("tab", state.tab);
    if (state.q) p.set("q", state.q);
    if (state.range !== "all") p.set("range", state.range);
    if (state.range === "custom") { if (state.from) p.set("from", state.from); if (state.to) p.set("to", state.to); }
    if (state.city) p.set("city", state.city);
    if (state.districts.size) p.set("dist", [...state.districts].join(","));
    if (state.cats.size) p.set("cat", [...state.cats].join(","));
    if (state.onlyNew) p.set("new", "1");
    const qs = p.toString();
    history.replaceState(null, "", location.pathname + (qs ? "?" + qs : "") + location.hash);
  }

  function readUrl() {
    const p = new URLSearchParams(location.search);
    state.tab = p.get("tab") === "attractions" ? "attractions" : "events";
    state.q = p.get("q") || "";
    state.range = p.get("range") || "all";
    state.from = p.get("from") || "";
    state.to = p.get("to") || "";
    state.city = p.get("city") || "";
    state.districts = new Set((p.get("dist") || "").split(",").filter(Boolean));
    state.cats = new Set((p.get("cat") || "").split(",").filter(Boolean));
    state.onlyNew = p.get("new") === "1";
  }

  function clearFilters() {
    Object.assign(state, { q: "", range: "all", from: "", to: "", city: "", onlyNew: false });
    state.districts.clear();
    state.cats.clear();
    syncFilterUI();
    applyFilters();
  }

  // ===== 複製 =====
  function pageLink(item) {
    // 本站深層連結：#e=活動id，開啟後會捲到該卡片
    return `${location.origin}${location.pathname}#e=${encodeURIComponent(item.id)}`;
  }

  function copyText(item) {
    if (state.tab === "events") {
      const cat = item.categories[0] || "活動";
      const place = [item.city, item.district].filter(Boolean).join("") + (item.venue ? `｜${item.venue}` : "");
      return [
        `【${cat}】${item.title}`,
        `📅 ${rangeText(item)}${item.time ? `（${item.time}）` : ""}`,
        place ? `📍 ${place}` : "",
        item.summary ? `📝 ${item.summary}` : "",
        `🔗 活動頁：${item.url}`,
        `🔗 本站：${pageLink(item)}`,
      ].filter(Boolean).join("\n");
    }
    return [
      `【景點】${item.name}`,
      `📍 ${[item.city, item.district].filter(Boolean).join("")}${item.address ? `｜${item.address}` : ""}`,
      item.open_time ? `🕘 ${item.open_time.split("\n")[0]}` : "",
      item.summary ? `📝 ${item.summary}` : "",
      item.url ? `🔗 網頁：${item.url}` : "",
      `🔗 本站：${pageLink(item)}`,
    ].filter(Boolean).join("\n");
  }

  async function copy(text, msg) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // 舊瀏覽器或非 HTTPS 時的備援做法
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    toast(msg);
  }

  let toastTimer;
  function toast(msg) {
    const el = $("#toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (el.hidden = true), 1600);
  }

  // ===== 鍵盤選取 =====
  function select(idx) {
    if (!filtered.length) return;
    idx = Math.max(0, Math.min(filtered.length - 1, idx));
    while (idx >= shown) renderMore(); // 選到尚未渲染的項目時先補渲染
    $$(".card.selected").forEach((c) => c.classList.remove("selected"));
    selected = idx;
    const card = $(`#card-${idx}`);
    card.classList.add("selected");
    card.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function toggleFull(card) {
    const full = card.querySelector(".full");
    const summary = card.querySelector(".summary");
    const text = full ? full.textContent.trim() : "";
    // 完整說明跟摘要一樣（說明本來就很短）時不需要展開
    if (!text || (summary && text === summary.textContent.trim())) return;
    full.hidden = !full.hidden;
  }

  // ===== 事件綁定 =====
  function bindEvents() {
    let typing;
    $("#q").addEventListener("input", (e) => {
      clearTimeout(typing);
      typing = setTimeout(() => { state.q = e.target.value.trim(); applyFilters(); }, 150); // 打字時稍微延遲再篩選
    });

    $(".tabs").addEventListener("click", (e) => {
      const tab = e.target.dataset.tab;
      if (tab) switchTab(tab);
    });

    $("#date-chips").addEventListener("click", (e) => {
      const r = e.target.dataset.range;
      if (!r) return;
      state.range = r;
      syncFilterUI();
      applyFilters();
    });
    $("#from").addEventListener("change", (e) => { state.from = e.target.value; applyFilters(); });
    $("#to").addEventListener("change", (e) => { state.to = e.target.value; applyFilters(); });

    $("#city-chips").addEventListener("click", (e) => {
      if (e.target.dataset.city === undefined) return;
      state.city = e.target.dataset.city;
      syncFilterUI();
      applyFilters();
    });
    $("#district-list").addEventListener("change", (e) => {
      e.target.checked ? state.districts.add(e.target.value) : state.districts.delete(e.target.value);
      renderDistricts();
      applyFilters();
    });
    $("#cat-chips").addEventListener("click", (e) => {
      const c = e.target.dataset.cat;
      if (!c) return;
      state.cats.has(c) ? state.cats.delete(c) : state.cats.add(c);
      e.target.classList.toggle("on");
      applyFilters();
    });
    $("#only-new").addEventListener("change", (e) => { state.onlyNew = e.target.checked; applyFilters(); });
    $("#clear-btn").addEventListener("click", clearFilters);
    $("#more-btn").addEventListener("click", renderMore);
    $("#help-btn").addEventListener("click", () => $("#help").showModal());
    $("#filter-toggle").addEventListener("click", () => {
      const open = $(".filters").classList.toggle("open");
      $("#filter-toggle").setAttribute("aria-expanded", String(open));
    });

    // 卡片上的點擊：複製按鈕、點摘要展開、點卡片設為選取
    $("#list").addEventListener("click", (e) => {
      const card = e.target.closest(".card");
      if (!card) return;
      const idx = Number(card.dataset.idx);
      if (e.target.dataset.act === "copy") {
        copy(copyText(filtered[idx]), "已複製活動資訊與連結");
      } else if (e.target.classList.contains("summary")) {
        toggleFull(card);
      }
      if (e.target.tagName !== "A") select(idx);
    });

    document.addEventListener("keydown", onKey);
  }

  function onKey(e) {
    const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
    if (e.key === "Escape") {
      if (inInput) document.activeElement.blur();
      else if ($("#help").open) return; // 交給 dialog 自己關閉
      else clearFilters();
      return;
    }
    if (inInput || e.ctrlKey || e.metaKey || e.altKey) return; // 打字中或組合鍵不攔截
    const item = filtered[selected];
    switch (e.key) {
      case "/": e.preventDefault(); $("#q").focus(); $("#q").select(); break;
      case "j": select(selected + 1); break;
      case "k": select(selected <= 0 ? 0 : selected - 1); break;
      case "c": if (item) copy(copyText(item), "已複製資訊與連結"); else toast("先用 j / k 選一筆"); break;
      case "l": if (item) copy(item.url || pageLink(item), "已複製連結"); else toast("先用 j / k 選一筆"); break;
      case "o": if (item && item.url) window.open(item.url, "_blank", "noopener"); break;
      case "Enter": if (item) toggleFull($(`#card-${selected}`)); break;
      case "1": switchTab("events"); break;
      case "2": switchTab("attractions"); break;
      case "?": $("#help").showModal(); break;
    }
  }

  function switchTab(tab) {
    if (tab === state.tab) return;
    state.tab = tab;
    state.cats.clear(); // 兩個分頁的類別不同，切換時清空
    syncFilterUI();
    applyFilters();
  }

  /** 處理 #e=id 深層連結：找到該項目並捲過去。 */
  function openDeepLink() {
    const m = location.hash.match(/^#e=(.+)$/);
    if (!m) return;
    const id = decodeURIComponent(m[1]);
    const isAttr = data.attractions.some((a) => a.id === id);
    if (isAttr && state.tab !== "attractions") switchTab("attractions");
    let idx = filtered.findIndex((it) => it.id === id);
    if (idx < 0) { clearFilters(); idx = filtered.findIndex((it) => it.id === id); } // 被篩掉時先清除篩選
    if (idx >= 0) {
      select(idx);
      toggleFull($(`#card-${idx}`));
    } else {
      toast("這筆活動已結束或已下架");
    }
  }

  // ===== 啟動 =====
  async function init() {
    readUrl();
    try {
      const [ev, at] = await Promise.all([
        fetch("data/events.json", { cache: "no-cache" }).then((r) => r.json()),
        fetch("data/attractions.json", { cache: "no-cache" }).then((r) => r.json()),
      ]);
      data.events = ev.events;
      data.attractions = at.attractions;
      data.generated = ev.generated_at;
    } catch (err) {
      $("#empty").hidden = false;
      $("#empty").textContent = "資料載入失敗，請稍後再試。";
      return;
    }
    // 預先組好搜尋用字串（小寫），篩選時不用每次重組
    data.events.forEach((e) => (e._hay = [e.title, e.summary, e.description, e.venue, e.address, e.district, e.categories.join(" ")].join(" ").toLowerCase()));
    data.attractions.forEach((a) => (a._hay = [a.name, a.summary, a.description, a.address, a.district, a.tags.join(" ")].join(" ").toLowerCase()));
    bindEvents();
    syncFilterUI();
    applyFilters();
    openDeepLink();
    window.addEventListener("hashchange", openDeepLink);
  }

  init();
})();
