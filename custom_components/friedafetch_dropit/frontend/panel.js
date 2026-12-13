/* Frieda Drop It – where the requests to the data brokers stand (no build step, no dependencies). */

const ICON_URL = new URL("icon.svg", import.meta.url).href;
const VERSION_QUERY = new URL(import.meta.url).search;
const { I18N } = await import(`./i18n.js${VERSION_QUERY}`);

// Frieda's design library, served by Frieda itself, so every Frieda panel looks and behaves the same.
const UI_API = 5;
const SETUP_HREF = "/config/integrations/dashboard/add?domain=friedafetch_dropit"; // Home Assistant's "add" dialog
let W = null;
try {
  W = await import(`/friedafetch_static/ui.js${VERSION_QUERY}`);
  if ((W.UI_API ?? 0) < UI_API) W = null;
} catch (err) {
  W = null; // Frieda too old or not loaded: the panel shows a hint instead
}
const plain = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const { esc, fmt, fmtDate, fmtDateTime, fmtNum, ico } = W || { esc: plain, fmt: String, fmtDate: String, fmtDateTime: String, fmtNum: String, ico: () => "" };

const REFRESH_MS = 30000;
const OPEN = ["sent", "remind", "reminded"];
const TODO = ["answered", "overdue", "action", "form", "failed"];
const STATUS_ICON = {
  new: "circle-outline",
  queued: "tray-full",
  sent: "email-fast-outline",
  remind: "bell-ring-outline",
  reminded: "bell-check-outline",
  overdue: "alert-octagon-outline",
  answered: "email-open-outline",
  action: "account-alert-outline",
  form: "form-select",
  failed: "email-off-outline",
  done: "check-decagram-outline",
  excluded: "cancel",
};
const STATUS_TONE = {
  queued: "info",
  sent: "info",
  remind: "warn",
  reminded: "warn",
  overdue: "err",
  answered: "ok",
  action: "warn",
  form: "warn",
  failed: "err",
  done: "ok",
};
const SEGMENTS = {
  all: () => true,
  open: (r) => OPEN.includes(r.status) || r.status === "queued",
  todo: (r) => TODO.includes(r.status),
  done: (r) => r.status === "done",
  new: (r) => r.status === "new",
};

const STYLE = `
  .content { max-width: 1100px; }
  .hero { display: flex; gap: 16px; align-items: center; flex-wrap: wrap; }
  .hero .grow { flex: 1; }
  .hero p { margin: 0; }
  .note { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border-radius: 10px; margin: 0 0 12px; font-size: 14px; }
  .note ha-icon { --mdc-icon-size: 20px; flex: none; margin-top: 1px; }
  .note.test { background: color-mix(in srgb, var(--info-color, #039be5) 12%, transparent); color: var(--frieda-text-info); }
  .note.warn { background: color-mix(in srgb, var(--warning-color, #ffa600) 14%, transparent); color: var(--frieda-text-warn); }
  .st { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; font-size: 13px; }
  .st ha-icon { --mdc-icon-size: 16px; }
  .st.t-ok { color: var(--frieda-text-ok); }
  .st.t-warn { color: var(--frieda-text-warn); }
  .st.t-err { color: var(--frieda-text-err); }
  .st.t-info { color: var(--frieda-text-info); }
  .st.t-muted { color: var(--secondary-text-color); }
  .mode { font-size: 12px; padding: 2px 10px; border-radius: 10px; margin-right: 8px; }
  .mode.test { background: color-mix(in srgb, var(--info-color, #039be5) 16%, transparent); color: var(--frieda-text-info); }
  .mode.live { background: color-mix(in srgb, var(--success-color, #43a047) 16%, transparent); color: var(--frieda-text-ok); }
  .facts { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; font-size: 13px; margin: 0 0 10px; }
  .facts dt { color: var(--secondary-text-color); }
  .facts dd { margin: 0; overflow-wrap: anywhere; }
  .acts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  .acts button, .acts a.btn { font-size: 13px; }
  .acts ha-icon, .hero ha-icon, .modal-actions ha-icon { --mdc-icon-size: 18px; }
  a.btn { display: inline-flex; align-items: center; gap: 6px; padding: 6px 14px 6px 10px; border-radius: 6px; text-decoration: none; }
  a.btn.secondary { color: var(--primary-color); border: 1px solid var(--primary-color); }
  .acts details.menu { align-self: center; position: relative; }
  .catalog .pend { margin-top: 14px; padding: 14px; border-radius: 12px; background: color-mix(in srgb, var(--primary-color) 7%, transparent); }
  .catalog details.cl { margin-top: 10px; font-size: 13px; }
  .catalog details.cl summary { cursor: pointer; color: var(--primary-color); }
  .catalog details.cl ul { margin: 6px 0 0; padding-left: 18px; max-height: 220px; overflow: auto; }
  .catalog details.cl li { padding: 2px 0; overflow-wrap: anywhere; }
  .catalog a { color: var(--primary-color); }
  .tpl .tplsel { display: flex; flex-wrap: wrap; gap: 10px; }
  .send .row { display: flex; flex-wrap: wrap; gap: 18px 28px; align-items: end; margin-top: 4px; }
  .send .fld { display: grid; gap: 6px; font-size: 13px; color: var(--secondary-text-color); }
  .send input[type=number] { font: inherit; font-size: 15px; color: var(--primary-text-color); background: var(--secondary-background-color, #f0f0f0); border: 1px solid transparent; border-radius: 10px; padding: 9px 12px; width: 110px; box-sizing: border-box; }
  .send input[type=number]:focus { outline: none; border-color: var(--primary-color); }
  .send .opt { display: flex; align-items: center; gap: 10px; font-size: 14px; color: var(--primary-text-color); min-height: 40px; cursor: pointer; }
  .tpl .fld { display: grid; gap: 6px; margin-top: 14px; font-size: 13px; color: var(--secondary-text-color); }
  .tpl input[data-tpl], .tpl textarea[data-tpl] { font: inherit; font-size: 14px; color: var(--primary-text-color); background: var(--secondary-background-color, #f0f0f0); border: 1px solid transparent; border-radius: 10px; padding: 10px 12px; box-sizing: border-box; width: 100%; }
  .tpl textarea[data-tpl] { resize: vertical; min-height: 320px; line-height: 1.55; }
  .tpl input[data-tpl]:focus, .tpl textarea[data-tpl]:focus { outline: none; border-color: var(--primary-color); }
  .tpl .phs { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 10px; }
  .tpl .phs .lbl { font-size: 13px; color: var(--secondary-text-color); margin-right: 4px; }
  .tpl button.chip.ph { display: inline-flex; align-items: center; gap: 6px; background: var(--secondary-background-color, #f0f0f0); color: var(--primary-text-color); border: none; border-radius: 16px; padding: 4px 10px; font-size: 12.5px; min-height: 0; cursor: pointer; }
  .tpl button.chip.ph code { font-size: 12px; color: var(--primary-color); }
  .tpl button.chip.ph span { color: var(--secondary-text-color); }
  .acts details.menu .menu-list { left: 0; right: auto; }
  details.menu .menu-list.up { top: auto; bottom: calc(100% + 4px); }
  .hist { list-style: none; padding: 0; margin: 4px 0 0; font-size: 13px; }
  .hist li { display: flex; gap: 10px; padding: 2px 0; }
  .hist .when { color: var(--secondary-text-color); min-width: 92px; }
  .upcoming { list-style: none; padding: 0; margin: 0; font-size: 14px; }
  .upcoming li { display: flex; gap: 10px; padding: 6px 0; border-top: 1px solid var(--divider-color); }
  .upcoming li:first-child { border-top: none; }
  .upcoming .grow { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .upcoming .when { color: var(--secondary-text-color); font-size: 13px; white-space: nowrap; }
  .sug { display: flex; gap: 10px; align-items: flex-start; margin: 12px 0 4px; padding: 10px 12px; border-radius: 10px; background: color-mix(in srgb, var(--primary-color) 10%, transparent); font-size: 13.5px; }
  .sug > ha-icon { color: var(--primary-color); flex: none; --mdc-icon-size: 20px; }
  .sug p { margin: 2px 0 0; color: var(--secondary-text-color); font-size: 13px; }
  .sug .acts { margin-top: 8px; }
  .modal.letter { width: min(680px, calc(100vw - 32px)); max-height: calc(100vh - 48px); display: flex; flex-direction: column; }
  .modal.letter pre { white-space: pre-wrap; font: 13px/1.5 var(--ha-font-family-body, inherit); background: var(--secondary-background-color); padding: 12px; border-radius: 8px; overflow: auto; margin: 8px 0 0; flex: 1; }
  .modal.letter .meta { font-size: 13px; display: grid; grid-template-columns: max-content 1fr; gap: 2px 10px; }
  .modal.letter .meta dt { color: var(--secondary-text-color); }
  .modal.letter .meta dd { margin: 0; overflow-wrap: anywhere; }
  .donutrow { display: flex; gap: 16px; align-items: center; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 13px; }
  .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
`;

class DropItPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    // a menu in the last rows of a table would open below the table's scroll box and be cut off: open it upwards
    this.shadowRoot.addEventListener(
      "toggle",
      (ev) => {
        const d = ev.target;
        const list = d instanceof HTMLDetailsElement && d.open ? d.querySelector(".menu-list") : null;
        if (!list) return;
        list.classList.remove("up");
        const clip = d.closest(".scroll")?.getBoundingClientRect();
        const bottom = Math.min(clip ? clip.bottom : Infinity, window.innerHeight);
        const r = list.getBoundingClientRect();
        if (r.bottom > bottom && d.getBoundingClientRect().top - r.height - 8 > (clip ? clip.top : 0)) list.classList.add("up");
      },
      true,
    );
    this._s = { loaded: false, data: null, error: null, busy: false, open: null, letter: null, confirm: null };
    this._f = { q: "", seg: "all", region: "" };
    this._pages = {};
    this._t = { list: null, loading: false, kind: "erasure", lang: "de", drafts: {}, error: null, field: "body" }; // letter templates
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._start();
  }

  get t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2);
    return I18N[lang] || I18N.en;
  }

  connectedCallback() {
    // Home Assistant may create this element and set hass/narrow before the module has finished loading (it awaits
    // its texts and Frieda UI). Those values then sit on the element as plain properties and hide the setters, so
    // the panel would never start. Hand them to the setters now.
    for (const prop of ["narrow", "hass"]) {
      if (Object.prototype.hasOwnProperty.call(this, prop)) {
        const value = this[prop];
        delete this[prop];
        this[prop] = value;
      }
    }
    this._onDocClick = (ev) => {
      const menu = this.shadowRoot.querySelector("details.menu[open]");
      if (menu && !ev.composedPath().includes(menu)) menu.removeAttribute("open");
    };
    document.addEventListener("click", this._onDocClick);
    this._onVisible = () => {
      if (document.visibilityState === "visible" && this._hass) this._load();
    };
    document.addEventListener("visibilitychange", this._onVisible);
    if (this._hass && !this._timer) this._start();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
    document.removeEventListener("click", this._onDocClick);
    document.removeEventListener("visibilitychange", this._onVisible);
  }

  set narrow(value) {
    this._narrow = value;
  }

  get narrow() {
    return this._narrow;
  }

  async _start() {
    if (this._starting) return;
    this._starting = true;
    try {
      await this._boot();
    } finally {
      this._starting = false;
    }
  }

  async _boot() {
    if (!W) {
      this.shadowRoot.innerHTML = `<p style="padding:16px">${plain(this.t.noFrieda)}</p>`;
      return;
    }
    if (!this._layout) {
      this._layout = new W.Layout("friedafetch-dropit", [], {});
      try {
        await this._layout.load(this._hass);
      } catch (err) {
        /* default layout */
      }
    }
    clearInterval(this._timer);
    this._timer = setInterval(() => this._load(), REFRESH_MS);
    await this._load();
  }

  _ws(msg) {
    // the account chosen in the panel (one Drop It entry per Frieda account), remembered per user
    const entry = this._s.entry || this._layout?.opt("account", "entry", null) || this._s.data?.entry_id;
    return this._hass.callWS(entry ? { entry_id: entry, ...msg } : msg);
  }

  async _load() {
    try {
      this._s.data = await this._ws({ type: "friedafetch_dropit/state" });
      this._s.entry = this._s.data.entry_id; // a remembered account that is gone falls back to the first one
      this._s.error = null;
    } catch (err) {
      this._s.error = err?.message || String(err);
    }
    this._s.loaded = true;
    this._render();
  }

  async _do(msg, done) {
    this._s.busy = true;
    this._render();
    try {
      const res = await this._ws(msg);
      if (done) done(res);
      await this._load();
    } catch (err) {
      this._s.error = err?.message || String(err);
    }
    this._s.busy = false;
    this._render();
  }

  _row(id) {
    return (this._s.data?.rows || []).find((r) => r.id === id);
  }

  // ---------------------------------------------------------------- pieces
  _status(r) {
    const t = this.t;
    const tone = STATUS_TONE[r.status] || "muted";
    if (r.ack && ["sent", "remind", "reminded"].includes(r.status)) return `<span class="st t-${tone}">${ico("email-check-outline")}${esc(t.st_ack)}</span>`;
    return `<span class="st t-${tone}">${ico(STATUS_ICON[r.status] || "circle-outline")}${esc(t[`st_${r.status}`] || r.status)}</span>`;
  }

  _date(r) {
    const t = this.t;
    switch (r.status) {
      case "sent":
        return fmt(t.dueOn, fmtDate(r.due_at));
      case "reminded":
        return fmt(t.reminderDue, fmtDate(r.reminder_due));
      case "answered":
        return fmtDate(r.reply?.date);
      case "done":
        return fmtDate(r.done_at);
      case "queued":
        return fmtDate(r.queued_at);
      default:
        return r.sent_at ? fmtDate(r.sent_at) : "–";
    }
  }

  // the accounts as Frieda UI's switcher (as in Frieda and Frieda Postfach), with Frieda accounts not set up yet
  _accounts() {
    const d = this._s.data;
    if (!d || !W.accountBar) return "";
    const pending = W.navigate ? (d.available || []).map((x) => ({ id: x.entry_id, name: x.name, provider: x.provider })) : [];
    if ((d.entries || []).length < 2 && !pending.length) return "";
    const list = d.entries.map((e) => ({ id: e.entry_id, name: e.name || e.label, provider: e.provider }));
    const cur = d.entries.find((e) => e.entry_id === d.entry_id);
    const facts = cur?.address ? [{ icon: "email-outline", text: cur.address }] : [];
    return W.accountBar(list, d.entry_id, facts, this.t.accountsLabel, pending, SETUP_HREF, this.t.accountSetUp);
  }

  _notes() {
    const t = this.t;
    const s = this._s.data.summary;
    const out = [];
    if (!s.live) out.push(`<div class="note test">${ico("flask-outline")}<span>${esc(fmt(t.testHint, this._s.data.own_address || "–"))}</span></div>`);
    if (s.blocked) {
      const text = s.blocked === "paused" ? fmt(t.blocked_paused, fmtDateTime(s.paused_until)) : t[`blocked_${s.blocked}`] || s.blocked;
      out.push(`<div class="note warn" data-announce>${ico("alert-outline")}<span>${esc(text)}${s.last_error && s.blocked === "paused" ? ` (${esc(s.last_error)})` : ""}</span></div>`);
    }
    return out.join("");
  }

  _overview() {
    const t = this.t;
    const d = this._s.data;
    const s = d.summary;
    const c = s.counts;
    const parts = [
      { value: s.open, color: "var(--info-color, #039be5)", label: t.kOpen },
      { value: s.todo, color: "var(--warning-color, #ffa600)", label: t.kTodo },
      { value: s.done, color: "var(--success-color, #43a047)", label: t.kDone },
      { value: s.queued, color: "color-mix(in srgb, var(--primary-color) 45%, transparent)", label: t.kQueued },
      { value: c.new, color: "var(--divider-color, #ccc)", label: t.st_new },
    ];
    const stat = (k, v, sub = "") => `<div class="stat"><div class="k">${esc(k)}</div><div class="v">${esc(fmtNum(v))}</div>${sub ? `<div class="s">${esc(sub)}</div>` : ""}</div>`;
    const legend = parts.map((p) => `<span><i style="background:${p.color}"></i>${esc(p.label)} ${esc(fmtNum(p.value))}</span>`).join("");
    // what goes out next (in the server's order) and which answers are due next: two different things
    const byId = new Map((d.rows || []).map((r) => [r.id, r]));
    const queue = (s.queue_next || []).map((id) => byId.get(id)).filter(Boolean);
    const waitNote = s.waiting && queue.length ? `<p class="muted" style="margin:0 0 8px;font-size:13px">${esc(t[`qwait_${s.waiting}`] || "")}</p>` : "";
    const queued = queue.length
      ? `${waitNote}<ul class="upcoming">${queue
          .map(
            (r, i) =>
              `<li><span class="st t-info">${ico(r.status === "remind" ? "bell-outline" : "email-fast-outline")}${esc(r.status === "remind" ? t.qReminder : t.qRequest)}</span><span class="grow">${esc(r.name)}</span><span class="when">${esc(i === 0 && !s.waiting ? t.qFirst : `#${i + 1}`)}</span></li>`,
          )
          .join("")}</ul>${s.queued > queue.length ? `<p class="muted" style="margin:8px 0 0;font-size:13px">${esc(fmt(t.qMore, fmtNum(s.queued - queue.length)))}</p>` : ""}`
      : `<p class="muted">${esc(t.queueEmpty)}</p>`;
    const upcoming = (d.rows || [])
      .filter((r) => r.status === "sent" || r.status === "reminded")
      .map((r) => ({ r, at: r.status === "sent" ? r.due_at : r.reminder_due }))
      .sort((a, b) => String(a.at).localeCompare(String(b.at)))
      .slice(0, 5);
    const next = upcoming.length
      ? `<ul class="upcoming">${upcoming
          .map(({ r, at }) => `<li><span class="grow">${esc(r.name)}</span><span class="when">${esc(fmt(r.status === "sent" ? t.dueAnswer : t.dueReminder, fmtDate(at)))}</span></li>`)
          .join("")}</ul>`
      : `<p class="muted">${esc(t.nextEmpty)}</p>`;
    return `
      <section class="widget w-full"><div class="card">
        <div class="chead"><h2>${esc(t.status)}</h2><span class="muted">${esc(fmt(t.inScope, fmtNum(s.in_scope)))}</span></div>
        <div class="donutrow">${W.donut(parts, { size: 88, center: fmtNum(s.in_scope) })}<div class="legend">${legend}</div></div>
        <div class="stats" style="margin-top:14px">${stat(t.kOpen, s.open)}${stat(t.kTodo, s.todo)}${stat(t.kDone, s.done)}${stat(t.kToday, s.sent_today, `/ ${s.daily_limit}`)}</div>
      </div></section>
      <section class="widget w-half"><div class="card">
        <div class="chead"><h2>${esc(t.startRound)}</h2></div>
        <p class="muted" style="margin:0 0 12px">${esc(fmt(t.startRoundHint, s.daily_limit, s.send_hours[0], s.send_hours[1]))}</p>
        <div class="acts"><button class="ib" data-action="round" ${this._s.busy ? "disabled" : ""}>${ico("paw")}${esc(t.startRound)}</button>
          <button class="secondary ib" data-action="scan" ${this._s.busy ? "disabled" : ""}>${ico("email-search-outline")}${esc(t.scanNow)}</button></div>
        <p class="muted" style="margin:10px 0 0;font-size:12px">${esc(fmt(t.lastScan, s.last_scan ? fmtDateTime(s.last_scan) : "–"))} · ${esc(fmt(t.catalog, s.catalog))}</p>
      </div></section>
      <section class="widget w-half"><div class="card"><div class="chead"><h2>${esc(t.queueTitle)}</h2><span class="muted">${esc(fmtNum(s.queued))}</span></div>${queued}</div></section>
      <section class="widget w-half"><div class="card"><div class="chead"><h2>${esc(t.next)}</h2></div>${next}</div></section>`;
  }

  _brokers() {
    const t = this.t;
    const rows = this._s.data.rows || [];
    const f = this._f;
    const q = f.q.trim().toLowerCase();
    const segCount = (k) => rows.filter((r) => SEGMENTS[k](r) && (!f.region || r.region === f.region)).length;
    const seg = (k, icon, label) =>
      `<button class="seg ${f.seg === k ? "on" : ""}" data-action="seg" data-v="${k}" aria-pressed="${f.seg === k}">${ico(icon)}${esc(label)}<span class="n">${segCount(k)}</span></button>`;
    const opt = (v, l) => `<option value="${v}" ${f.region === v ? "selected" : ""}>${esc(l)}</option>`;
    const visible = rows.filter((r) => SEGMENTS[f.seg](r) && (!f.region || r.region === f.region));
    const body = visible.map((r) => this._tableRow(r, q && !`${r.name} ${r.email} ${r.web}`.toLowerCase().includes(q))).join("");
    const shown = visible.filter((r) => !q || `${r.name} ${r.email} ${r.web}`.toLowerCase().includes(q)).length;
    return `<section class="widget w-full"><div class="card">
      <div class="chead"><h2>${esc(t.tabBrokers)}</h2><span class="muted">${esc(fmt(t.countOf, fmtNum(shown), fmtNum(rows.length)))}</span></div>
      <div class="tbar">
        <label class="search">${ico("magnify")}<input type="search" data-filter="q" value="${esc(f.q)}" placeholder="${esc(t.search)}" aria-label="${esc(t.search)}"></label>
        <select class="fsel" data-filter="region" aria-label="${esc(t.allRegions)}">${opt("", t.allRegions)}${opt("eu", t.region_eu)}${opt("us", t.region_us)}</select>
        <div class="segs" role="group">${seg("all", "format-list-bulleted", t.segAll)}${seg("open", "email-fast-outline", t.segOpen)}${seg("todo", "clipboard-text-clock-outline", t.segTodo)}${seg("done", "check-decagram-outline", t.segDone)}${seg("new", "circle-outline", t.segNew)}</div>
      </div>
      ${shown ? `<div class="scroll"><table class="dtable stack" data-table="brokers"><thead><tr><th>${esc(t.colName)}</th><th class="c-region">${esc(t.colRegion)}</th><th>${esc(t.colStatus)}</th><th class="num">${esc(t.colDate)}</th></tr></thead><tbody>${body}</tbody></table></div>${W.pagerSlot("brokers")}` : `<p class="muted">${esc(t.noMatch)}</p>`}
    </div></section>`;
  }

  // one company in the tables of Firmen and Aufgaben: name, second column, status, date; click opens the details
  // tint: in Firmen the few rows that need the user stand out; in Aufgaben every row is one, so none is tinted
  _tableRow(r, nomatch = false, second = null, tint = true) {
    const t = this.t;
    const open = this._s.open === r.id;
    const cats = r.categories.map((c) => t[`cat_${c}`] || c).join(" · ");
    return `<tr data-search=""${nomatch ? ' data-nomatch="1"' : ""} class="${open ? "open" : ""} ${!tint ? "" : ["failed", "overdue"].includes(r.status) ? "row-err" : TODO.includes(r.status) ? "row-warn" : ""}">
            <td class="c-name"><button class="rname" data-action="open" data-id="${esc(r.id)}" aria-expanded="${open}">${ico("chevron-right")}<span class="nm"><strong>${esc(r.name)}</strong><small>${esc(r.email || r.webform || "")}${cats ? ` · ${esc(cats)}` : ""}</small></span></button></td>
            <td class="c-region dim">${second === null ? esc(t[`region_${r.region}`] || r.region) : esc(second)}</td>
            <td class="c-status">${this._status(r)}</td>
            <td class="c-date dim num">${esc(this._date(r))}</td>
          </tr>${open ? `<tr class="detail"><td colspan="4">${this._detail(r)}</td></tr>` : ""}`;
  }

  _detail(r) {
    const t = this.t;
    const fact = (k, v) => (v ? `<dt>${esc(k)}</dt><dd>${v}</dd>` : "");
    const reply = r.reply
      ? `${esc(r.reply.from)} · ${esc(fmtDateTime(r.reply.date))}${r.reply.mailbox && r.reply.mailbox !== "INBOX" ? ` · ${esc(fmt(t.inFolder, r.reply.mailbox))}` : ""}<br>${esc(r.reply.subject || "–")}${r.reply.suspicious ? `<br><span class="st t-err">${ico("shield-alert-outline")}${esc(t.suspicious)}</span>` : ""}`
      : "";
    const facts = `<dl class="facts">
        ${fact(t.fRequest, esc(r.kind === "access" ? t.kindAccess : t.kindErasure))}
        ${fact(t.fRef, r.ref ? `<code>${esc(r.ref)}</code>` : "")}
        ${fact(t.fSent, r.sent_at ? esc(fmtDateTime(r.sent_at)) + (r.test ? ` · ${esc(t.fTest)}` : "") : "")}
        ${fact(t.fDue, r.status === "sent" ? esc(fmtDate(r.due_at)) : "")}
        ${fact(t.fReminded, r.reminded_at ? esc(fmtDateTime(r.reminded_at)) : "")}
        ${fact(t.fReminderDue, r.status === "reminded" ? esc(fmtDate(r.reminder_due)) : "")}
        ${fact(t.fAck, r.ack ? `${esc(r.ack.from)} · ${esc(fmtDateTime(r.ack.date))}<br>${esc(r.ack.subject || "–")}` : "")}
        ${fact(t.fTicket, (r.tickets || []).length ? r.tickets.map((x) => `<code>${esc(x)}</code>`).join(" ") : "")}
        ${fact(t.fReply, reply)}
        ${fact(t.fDone, r.done_at ? `${esc(fmtDate(r.done_at))} · ${esc(t[`out_${r.outcome}`] || r.outcome || "")}` : "")}
        ${fact(t.fNext, r.status === "done" && r.next_at ? esc(fmtDate(r.next_at)) : "")}
        ${fact(t.fError, r.error ? esc(r.error) : "")}
        ${fact(t.fSource, esc(t[`source_${r.source}`] || r.source))}
      </dl>`;
    const hist = r.history.length
      ? `<div class="lbl">${esc(t.history)}</div><ul class="hist">${[...r.history]
          .reverse()
          .map((h) => {
            const [ev, out] = String(h.ev).split(":");
            const label = (t[`ev_${ev}`] || ev) + (out ? ` – ${t[`out_${out}`] || out}` : "") + (h.note === "test" ? ` (${t.testMode})` : "");
            return `<li><span class="when">${esc(fmtDate(h.t))}</span><span>${esc(label)}</span></li>`;
          })
          .join("")}</ul>`
      : "";
    return `<div class="det">${facts}${this._suggestion(r)}${hist}${this._actions(r)}</div>`;
  }

  // what the fixed rules read in the reply: only a suggestion, the user settles the request
  _suggestion(r) {
    const t = this.t;
    const s = r.reply?.suggest;
    if (!s || !["answered", "action"].includes(r.status)) return "";
    const take = ["deleted", "no_data", "refused"].includes(s)
      ? `<button class="ib" data-action="done-${s}" data-id="${esc(r.id)}" ${this._s.busy ? "disabled" : ""}>${ico("check")}${esc(t.sugTake)}</button>`
      : "";
    return `<div class="sug">${ico(s === "verify" ? "shield-account-outline" : s === "form" ? "form-select" : "lightbulb-on-outline")}<div><strong>${esc(t[`sug_${s}`] || s)}</strong><p>${esc(t[`sugNote_${s}`] || t.sugNote)}</p>${take ? `<div class="acts">${take}</div>` : ""}</div></div>`;
  }

  _actions(r) {
    const t = this.t;
    const id = esc(r.id);
    const b = (action, icon, label, cls = "secondary", extra = "") =>
      `<button class="${cls} ib" data-action="${action}" data-id="${id}" ${extra} ${this._s.busy ? "disabled" : ""}>${ico(icon)}${esc(label)}</button>`;
    const out = [];
    // push this one company: to the front of the queue, out at once if limits and hours allow
    if (this._s.pushing === r.id) out.push(`<span class="working" role="status"><span class="spinner"></span>${esc(t.pushing)}</span>`);
    else if ((r.email && ["new", "failed", "queued"].includes(r.status)) || (r.email && r.status === "done" && r.in_scope))
      out.push(b("push", "send-outline", r.status === "queued" ? t.pushQueued : r.status === "new" ? t.pushNew : t.pushAgain, ""));
    if (r.ack && this._s.reading !== r.id) out.push(b("reply", "email-check-outline", t.readAck, "secondary", 'data-which="ack"'));
    if (r.reply) out.push(this._s.reading === r.id ? `<span class="working" role="status"><span class="spinner"></span>${esc(t.replyLoading)}</span>` : b("reply", "email-open-outline", t.readReply, r.status === "answered" ? "" : "secondary"));
    if (r.email) out.push(b("letter", "file-document-outline", t.showLetter, "secondary", 'data-kind="request"'));
    if (["reminded", "overdue", "remind"].includes(r.status)) out.push(b("letter", "bell-outline", t.showReminder, "secondary", 'data-kind="reminder"'));
    if (r.status === "overdue") out.push(b("letter", "gavel", t.showComplaint, "secondary", 'data-kind="complaint"'));
    if (r.webform && (r.status === "form" || !r.email))
      out.push(`<a class="btn secondary" href="${esc(r.webform)}" target="_blank" rel="noopener noreferrer">${ico("open-in-new")}${esc(t.openForm)}</a>`);
    if (r.status === "excluded") out.push(b("mark", "restore", t.include, "secondary", 'data-mark="include"'));
    const menu = [
      !["done", "excluded", "new", "queued"].includes(r.status) && { action: "done-deleted", icon: "check-decagram-outline", label: `${t.out_deleted}` },
      !["done", "excluded", "new", "queued"].includes(r.status) && { action: "done-no_data", icon: "database-off-outline", label: t.out_no_data },
      !["done", "excluded", "new", "queued"].includes(r.status) && { action: "done-refused", icon: "close-octagon-outline", label: t.out_refused },
      ["answered", "sent", "reminded"].includes(r.status) && { action: "mark-action", icon: "account-alert-outline", label: t.markAction },
      r.email && ["answered", "action", "overdue"].includes(r.status) && { action: "push", icon: "email-sync-outline", label: t.resend },
      !["new", "excluded"].includes(r.status) && { action: "mark-reset", icon: "restore", label: t.reset },
      r.status !== "excluded" && { action: "exclude", icon: "cancel", label: t.exclude, danger: true },
    ];
    const items = menu.filter(Boolean);
    const more = items.length
      ? `<details class="menu rowmenu cardmenu" data-id="${id}"><summary aria-label="${esc(t.moreActions)}" title="${esc(t.moreActions)}">${ico("dots-vertical")}</summary><div class="menu-list">${items
          .map((i) => `<button class="${i.danger ? "danger-item" : ""}" data-action="${i.action}" data-id="${id}">${ico(i.icon)}<span class="mi"><span>${esc(i.label)}</span></span></button>`)
          .join("")}</div></details>`
      : "";
    return `<div class="acts">${out.join("")}${more}</div>`;
  }

  _tasks() {
    const t = this.t;
    const rows = (this._s.data.rows || []).filter((r) => TODO.includes(r.status));
    if (!rows.length) return `<section class="widget w-full"><div class="card"><div class="chead"><h2>${esc(t.tabTasks)}</h2></div><p class="muted">${esc(t.tasksEmpty)}</p></div></section>`;
    const task = (r) => (r.reply?.suggest && ["answered", "action"].includes(r.status) ? t[`taskSug_${r.reply.suggest}`] : "") || t[`task_${r.status}`] || "";
    const body = rows.map((r) => this._tableRow(r, false, task(r), false)).join("");
    return `<section class="widget w-full"><div class="card">
      <div class="chead"><h2>${esc(t.tabTasks)}</h2><span class="muted">${fmtNum(rows.length)}</span></div>
      <div class="scroll"><table class="dtable stack tasktable" data-table="tasks"><thead><tr><th>${esc(t.colName)}</th><th class="c-region">${esc(t.colTask)}</th><th>${esc(t.colStatus)}</th><th class="num">${esc(t.colDate)}</th></tr></thead><tbody>${body}</tbody></table></div>${W.pagerSlot("tasks")}
    </div></section>`;
  }

  // ---------------------------------------------------------------- settings: letter templates
  async _loadTemplates() {
    if (this._t.loading) return;
    this._t.loading = true;
    try {
      this._t.list = (await this._ws({ type: "friedafetch_dropit/templates" })).templates;
      this._t.catalog = await this._hass.callWS({ type: "friedafetch_dropit/catalog" });
      this._t.error = null;
    } catch (err) {
      this._t.error = err?.message || String(err);
      this._t.list = [];
    }
    this._t.loading = false;
    this._render();
  }

  _tplKey() {
    return `${this._t.kind}.${this._t.lang}`;
  }

  _tplSaved(key) {
    const item = (this._t.list || []).find((x) => x.key === key);
    return item ? item.custom || item.default : null;
  }

  _tplCurrent(key) {
    return this._t.drafts[key] || this._tplSaved(key);
  }

  _tplError(err) {
    const t = this.t;
    const code = String(err?.code || "");
    const text = t[`tplErr_${code.replace(/^template_/, "")}`];
    return text ? fmt(text, err.message || "") : err?.message || String(err);
  }

  _settings() {
    const t = this.t;
    const T = this._t;
    if (!T.list) {
      this._loadTemplates();
      return `<section class="widget w-full"><div class="card"><p class="muted">${esc(t.loading)}</p></div></section>`;
    }
    const key = this._tplKey();
    const item = T.list.find((x) => x.key === key);
    if (!item) return `<section class="widget w-full"><div class="card"><div class="error">${esc(T.error || t.loading)}</div></div></section>`;
    const cur = this._tplCurrent(key);
    const saved = this._tplSaved(key);
    const dirty = !!T.drafts[key] && (T.drafts[key].subject !== saved.subject || T.drafts[key].body !== saved.body);
    const seg = (action, v, on, label, icon) =>
      `<button class="seg ${on ? "on" : ""}" data-action="${action}" data-v="${v}" aria-pressed="${on}">${icon ? ico(icon) : ""}${esc(label)}</button>`;
    const kinds = [
      ["erasure", t.tplKind_erasure, "delete-sweep-outline"],
      ["access", t.tplKind_access, "file-search-outline"],
      ["reminder", t.tplKind_reminder, "bell-outline"],
    ];
    const custom = (k) => !!(T.list.find((x) => x.key === k) || {}).custom;
    const state = item.custom ? `<span class="badge">${esc(t.tplCustom)}</span>` : `<span class="muted">${esc(t.tplStandard)}</span>`;
    const chips = item.placeholders
      .map((p) => `<button class="chip ph" data-action="tpl-insert" data-v="${esc(p)}"><code>{${esc(p)}}</code><span>${esc(t[`ph_${p}`] || "")}</span></button>`)
      .join("");
    return `${this._sendingCard()}
      <section class="widget w-full"><div class="card tpl">
        <div class="chead"><h2>${esc(t.tplTitle)}</h2>${state}</div>
        <p class="muted" style="margin:0 0 12px">${esc(t.tplIntro)}</p>
        <div class="tplsel">
          <div class="segs" role="group" aria-label="${esc(t.tplKindLabel)}">${kinds
            .map(([k, label, icon]) => seg("tpl-kind", k, T.kind === k, `${label}${custom(`${k}.de`) || custom(`${k}.en`) ? " •" : ""}`, icon))
            .join("")}</div>
          <div class="segs" role="group" aria-label="${esc(t.tplLangLabel)}">${seg("tpl-lang", "de", T.lang === "de", "Deutsch")}${seg("tpl-lang", "en", T.lang === "en", "English")}</div>
        </div>
        <p class="muted" style="margin:10px 0 0;font-size:13px">${esc(t[`tplWhen_${key}`] || "")}</p>
        <label class="fld"><span>${esc(t.tplSubject)}</span><input type="text" data-tpl="subject" maxlength="300" value="${esc(cur.subject)}"></label>
        <label class="fld"><span>${esc(t.tplBody)}</span><textarea data-tpl="body" rows="18" spellcheck="true">${esc(cur.body)}</textarea></label>
        <div class="phs"><span class="lbl">${esc(t.tplInsert)}</span>${chips}</div>
        <p class="muted" style="margin:8px 0 0;font-size:12.5px">${esc(t.tplRefNote)}</p>
        ${T.error ? `<div class="error" data-announce style="margin-top:12px">${esc(T.error)}</div>` : ""}
        <div class="acts" style="margin-top:14px">
          <button class="ib" data-action="tpl-save" ${this._s.busy ? "disabled" : ""}>${ico("content-save-outline")}${esc(t.tplSave)}</button>
          <button class="secondary ib" data-action="tpl-preview">${ico("eye-outline")}${esc(t.tplPreview)}</button>
          ${dirty ? `<button class="secondary ib" data-action="tpl-discard">${ico("undo")}${esc(t.tplDiscard)}</button>` : ""}
          ${item.custom ? `<button class="secondary ib" data-action="tpl-reset">${ico("restore")}${esc(t.tplReset)}</button>` : ""}
          ${dirty ? `<span class="muted" style="align-self:center;font-size:13px">${esc(t.tplUnsaved)}</span>` : ""}
        </div>
      </div></section>${this._catalogCard()}`;
  }

  // ---------------------------------------------------------------- settings: the broker list
  // letters per day and test mode of the chosen account (the same as in the integration's options)
  _sendingCard() {
    const t = this.t;
    const s = this._s.data?.summary;
    if (!s) return "";
    const d = this._t.send && this._t.send.entry === this._s.data.entry_id ? this._t.send : null;
    const limit = d ? d.limit : s.daily_limit;
    const test = d ? d.test : !s.live;
    const dirty = !!d && (Number(d.limit) !== s.daily_limit || d.test !== !s.live);
    return `
      <section class="widget w-full"><div class="card send">
        <div class="chead"><h2>${esc(t.sendTitle)}</h2>${test ? `<span class="badge">${esc(t.testMode)}</span>` : `<span class="muted">${esc(t.liveMode)}</span>`}</div>
        <div class="row">
          <label class="fld"><span>${esc(fmt(t.sendLimit, s.max_daily_limit || 50))}</span><input type="number" data-send="limit" min="1" max="${s.max_daily_limit || 50}" step="1" value="${esc(limit)}"></label>
          <label class="opt"><input type="checkbox" class="switch" data-send="test" ${test ? "checked" : ""}><span>${esc(t.sendTest)}</span></label>
        </div>
        <p class="muted" style="margin:10px 0 0;font-size:13px">${esc(t.sendNote)}</p>
        ${this._t.sendError ? `<div class="error" data-announce style="margin-top:12px">${esc(this._t.sendError)}</div>` : ""}
        <div class="acts" style="margin-top:14px">
          <button class="ib" data-action="send-save" ${!dirty || this._s.busy ? "disabled" : ""}>${ico("content-save-outline")}${esc(t.tplSave)}</button>
          ${dirty ? `<button class="secondary ib" data-action="send-discard">${ico("undo")}${esc(t.tplDiscard)}</button>` : ""}
        </div>
      </div></section>`;
  }

  _catalogCard() {
    const t = this.t;
    const c = this._t.catalog;
    if (!c) return "";
    const day = (v) => (v && /^\d{4}\.\d{2}\.\d{2}$/.test(v) ? fmtDate(v.replaceAll(".", "-")) : v || "–");
    const ageDays = c.version && /^\d{4}\.\d{2}\.\d{2}$/.test(c.version) ? Math.floor((Date.now() - new Date(c.version.replaceAll(".", "-"))) / 86400000) : null;
    const stat = (k, v) => `<div class="stat"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`;
    const p = c.pending;
    const list = (title, items, fn) =>
      items.length ? `<details class="cl"><summary>${esc(title)}</summary><ul>${items.map((x) => `<li>${fn(x)}</li>`).join("")}</ul></details>` : "";
    const pending = p
      ? `<div class="pend">
          <p style="margin:0 0 10px"><strong>${esc(fmt(t.catNew, day(p.version), fmtNum(p.brokers)))}</strong></p>
          <div class="stats">${stat(t.catAdded, `+${fmtNum(p.added)}`)}${stat(t.catRemoved, `−${fmtNum(p.removed)}`)}${stat(t.catChanged, fmtNum(p.changed))}</div>
          ${p.kept.length ? `<p class="muted" style="margin:10px 0 0;font-size:13px">${esc(fmt(t.catKept, p.kept.length))}</p>` : ""}
          ${list(t.catChangedList, p.changes, (x) => `${esc(x.name)}: <span class="muted">${esc(x.old || "–")}</span> → ${esc(x.new || "–")}`)}
          ${list(t.catAddedList, p.added_names, (x) => esc(x))}
          ${list(t.catRemovedList, p.removed_names, (x) => esc(x))}
          <p class="muted" style="margin:10px 0 0;font-size:13px">${esc(t.catApplyNote)}</p>
          <div class="acts" style="margin-top:12px"><button class="ib" data-action="cat-apply" ${this._s.busy ? "disabled" : ""}>${ico("check")}${esc(t.catApply)}</button>
            <button class="secondary ib" data-action="cat-discard" ${this._s.busy ? "disabled" : ""}>${ico("close")}${esc(t.catDiscard)}</button></div>
        </div>`
      : "";
    const action = this._t.checking
      ? `<span class="working" role="status"><span class="spinner"></span>${esc(t.catChecking)}</span>`
      : `<button class="secondary ib" data-action="cat-check" ${this._s.busy ? "disabled" : ""}>${ico("cloud-sync-outline")}${esc(t.catCheck)}</button>`;
    return `
      <section class="widget w-full"><div class="card catalog">
        <div class="chead"><h2>${esc(t.catTitle)}</h2><span class="muted">${esc(fmt(t.catVersion, day(c.version)))}</span></div>
        <div class="stats">${stat(t.catCount, fmtNum(c.brokers))}${stat(t.catSource, c.source === "updated" ? t.catUpdated : t.catBundled)}${stat(t.catChecked, c.checked ? fmtDate(c.checked) : t.catNever)}</div>
        ${ageDays !== null && ageDays > 90 ? `<p class="st t-warn" style="margin:10px 0 0">${ico("calendar-alert")}${esc(fmt(t.catOld, ageDays))}</p>` : ""}
        <p class="muted" style="margin:10px 0 0;font-size:13px">${esc(t.catIntro)}
          <a href="${esc(c.sources?.datenanfragen?.url || "")}" target="_blank" rel="noopener noreferrer">datenanfragen.de</a> (CC0) ·
          <a href="${esc(c.sources?.cppa?.url || "")}" target="_blank" rel="noopener noreferrer">${esc(t.catCppa)}</a></p>
        ${this._t.catError ? `<div class="error" data-announce style="margin-top:12px">${esc(this._t.catError)}</div>` : ""}
        ${pending}
        ${p ? "" : `<div class="acts" style="margin-top:14px">${action}</div>`}
      </div></section>`;
  }

  _catError(err) {
    const t = this.t;
    const code = String(err?.code || "").replace(/^catalog_/, "");
    return t[`catErr_${code}`] ? fmt(t[`catErr_${code}`], err.message || "") : err?.message || String(err);
  }

  _tplInput(el) {
    const key = this._tplKey();
    const cur = { ...this._tplCurrent(key) };
    cur[el.dataset.tpl] = el.value;
    this._t.drafts[key] = cur;
    this._t.field = el.dataset.tpl;
  }

  _tplInsert(name) {
    const field = this.shadowRoot.querySelector(`[data-tpl="${this._t.field || "body"}"]`) || this.shadowRoot.querySelector('[data-tpl="body"]');
    if (!field) return;
    const text = `{${name}}`;
    const start = field.selectionStart ?? field.value.length;
    const end = field.selectionEnd ?? start;
    field.setRangeText(text, start, end, "end");
    field.focus();
    this._tplInput(field);
  }

  async _tplSend(type, extra = {}) {
    const key = this._tplKey();
    const cur = this._tplCurrent(key);
    return this._ws({ type: `friedafetch_dropit/${type}`, key, subject: cur.subject, body: cur.body, ...extra });
  }

  _letterModal() {
    const l = this._s.letter;
    if (!l) return "";
    const t = this.t;
    const complaint = l.kind === "complaint";
    if (l.kind === "reply") {
      const meta = [
        [t.replyFrom, l.from],
        [t.letterSubject, l.subject],
        [t.replyDate, l.date ? fmtDateTime(l.date) : ""],
        [t.replyFolder, l.mailbox && l.mailbox !== "INBOX" ? l.mailbox : ""],
        [t.replyAttachments, (l.attachments || []).join(", ")],
      ];
      return `<div class="modal-backdrop" data-action="letter-close"></div>
      <div class="modal letter neutral" role="dialog" aria-modal="true" aria-labelledby="letter-title">
        <div class="modal-head"><span class="modal-icon">${ico("email-open-outline")}</span><h3 id="letter-title">${esc(fmt(l.which === "ack" ? t.ackTitle : t.replyTitle, l.name))}</h3></div>
        <dl class="meta">${meta.filter(([, v]) => v).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
        ${l.suspicious ? `<p class="st t-err" style="margin:8px 0 0">${ico("shield-alert-outline")}${esc(t.replySuspicious)}</p>` : ""}
        <pre>${esc(l.body || t.replyEmpty)}</pre>
        ${l.truncated ? `<p class="muted" style="margin:6px 0 0;font-size:12px">${esc(t.replyTruncated)}</p>` : ""}
        <div class="modal-actions"><button class="secondary ib" data-action="letter-copy">${ico("content-copy")}${esc(t.copy)}</button><button data-action="letter-close">${esc(t.close)}</button></div>
      </div>`;
    }
    return `<div class="modal-backdrop" data-action="letter-close"></div>
      <div class="modal letter neutral" role="dialog" aria-modal="true" aria-labelledby="letter-title">
        <div class="modal-head"><span class="modal-icon">${ico(complaint ? "gavel" : "file-document-outline")}</span><h3 id="letter-title">${esc(l.name)}</h3></div>
        ${complaint ? `<p class="modal-note">${esc(t.complaintNote)}</p>` : ""}
        <dl class="meta">${l.to ? `<dt>${esc(t.letterTo)}</dt><dd>${esc(l.to)}</dd>` : ""}<dt>${esc(t.letterSubject)}</dt><dd>${esc(l.subject)}</dd></dl>
        ${l.kind === "preview" ? `<p class="muted" style="margin:6px 0 0;font-size:12px">${esc(t.tplPreviewNote)}</p>` : !complaint && !this._s.data.summary.live ? `<p class="muted" style="margin:6px 0 0;font-size:12px">${esc(t.letterTest)}</p>` : ""}
        <pre>${esc(l.body)}</pre>
        <div class="modal-actions"><button class="secondary ib" data-action="letter-copy">${ico("content-copy")}${esc(t.copy)}</button><button data-action="letter-close">${esc(t.close)}</button></div>
      </div>`;
  }

  // ---------------------------------------------------------------- render
  _tabs() {
    const t = this.t;
    const todo = this._s.data.summary.todo;
    return [
      { id: "overview", label: t.tabOverview, icon: "view-dashboard-outline" },
      { id: "brokers", label: t.tabBrokers, icon: "domain" },
      { id: "tasks", label: t.tabTasks, icon: "clipboard-list-outline", badge: todo || "", badgeLabel: String(todo) },
      { id: "settings", label: t.tabSettings, icon: "cog-outline" },
    ];
  }

  _render() {
    if (!W) return;
    // a redraw (also the one every 30 s) must not lose the caret in the template editor
    const active = this.shadowRoot.activeElement;
    const field = active?.dataset?.tpl ? [active.dataset.tpl, active.selectionStart, active.selectionEnd, active.scrollTop] : null;
    W.keepScroll(this, () => W.keepFocus(this.shadowRoot, () => this._draw()));
    if (field) {
      const el = this.shadowRoot.querySelector(`[data-tpl="${field[0]}"]`);
      if (el) {
        el.focus({ preventScroll: true });
        el.setSelectionRange(field[1], field[2]);
        el.scrollTop = field[3];
      }
    }
  }

  _draw() {
    const t = this.t;
    const s = this._s;
    const d = s.data;
    const tab = this._layout.opt("tabs", "current", "overview");
    let body;
    if (!s.loaded) body = `<p class="muted">${esc(t.loading)}</p>`;
    else if (!d) body = `<div class="card"><p>${esc(s.error || t.notSetUp)}</p></div>`;
    else {
      const content = { overview: () => this._overview(), brokers: () => this._brokers(), tasks: () => this._tasks(), settings: () => this._settings() }[tab] || (() => this._overview());
      body = `${this._accounts()}${s.error ? `<div class="error" data-announce>${esc(s.error)}</div>` : ""}${this._notes()}${content()}`;
    }
    const mode = d ? `<span class="mode ${d.summary.live ? "live" : "test"}">${esc(d.summary.live ? t.liveMode : t.testMode)}</span>` : "";
    W.mount(
      this.shadowRoot,
      `<style>${W.UI_STYLE}${STYLE}</style>
      <div class="toolbar"><ha-menu-button></ha-menu-button><img src="${esc(ICON_URL)}" alt=""><span>${esc(t.title)}</span><span class="grow"></span>${mode}</div>
      ${d ? W.renderTabs(this._tabs(), tab, t.tabsLabel) : ""}
      <div class="content widgets" ${d ? `role="tabpanel" id="tabpanel" aria-labelledby="tab-${tab}"` : ""}>${body}</div>${this._letterModal()}${W.renderConfirm(s.confirm, t)}`
    );
    const root = this.shadowRoot;
    const menuButton = root.querySelector("ha-menu-button");
    if (menuButton) {
      menuButton.hass = this._hass;
      menuButton.narrow = this.narrow;
    }
    W.bindTabs(root, (id) => {
      this._layout.setOpt("tabs", "current", id);
      this._render();
    });
    root.querySelectorAll("[data-action]").forEach((el) => el.addEventListener("click", (ev) => this._click(ev, el)));
    const search = root.querySelector('input[data-filter="q"]');
    search?.addEventListener("input", (ev) => {
      this._f.q = ev.target.value;
      this._pages.brokers = 0;
      this._render();
    });
    root.querySelectorAll("[data-tpl]").forEach((el) => el.addEventListener("input", () => this._tplInput(el)));
    root.querySelectorAll("[data-send]").forEach((el) =>
      el.addEventListener(el.type === "checkbox" ? "change" : "input", () => {
        const s = this._s.data.summary;
        const d = this._t.send && this._t.send.entry === this._s.data.entry_id ? this._t.send : { entry: this._s.data.entry_id, limit: s.daily_limit, test: !s.live };
        if (el.dataset.send === "limit") d.limit = el.value;
        else d.test = el.checked;
        this._t.send = d;
        this._t.sendError = null;
        if (el.type === "checkbox") this._render(); // the buttons follow; typing in the number field keeps its focus
        else {
          const save = this.shadowRoot.querySelector("[data-action='send-save']");
          if (save) save.disabled = Number(d.limit) === s.daily_limit && d.test === !s.live;
        }
      })
    );
    root.querySelectorAll("[data-tpl]").forEach((el) => el.addEventListener("focus", () => (this._t.field = el.dataset.tpl)));
    root.querySelector('select[data-filter="region"]')?.addEventListener("change", (ev) => {
      this._f.region = ev.target.value;
      this._pages.brokers = 0;
      this._render();
    });
    if (tab === "brokers") W.applyPaging(root, this._layout, "brokers", this._pages, t, 25);
    if (tab === "tasks") W.applyPaging(root, this._layout, "tasks", this._pages, t, 25);
  }

  _account(id) {
    if (!id || id === this._s.data?.entry_id) return;
    this._s.entry = id;
    this._layout.setOpt("account", "entry", id);
    this._s.open = null;
    this._pages.brokers = 0;
    this._t = { ...this._t, list: null, drafts: {}, error: null };
    this._load();
  }

  async _click(ev, el) {
    const t = this.t;
    const a = el.dataset.action;
    const id = el.dataset.id;
    el.closest("details.menu")?.removeAttribute("open");
    if (a === "account") return this._account(id);
    if (a === "nav") return W.navigate?.(el.dataset.href);
    if (a === "tpl-kind" || a === "tpl-lang") {
      this._t[a === "tpl-kind" ? "kind" : "lang"] = el.dataset.v;
      this._t.error = null;
      return this._render();
    }
    if (a === "cat-check") {
      this._t.checking = true;
      this._t.catError = null;
      this._render();
      try {
        const res = await this._hass.callWS({ type: "friedafetch_dropit/catalog_check" });
        this._t.catalog = res;
        if (res.result?.nothing) W.toast(this, t.catCurrent);
      } catch (err) {
        this._t.catError = this._catError(err);
      }
      this._t.checking = false;
      return this._render();
    }
    if (a === "cat-apply" || a === "cat-discard") {
      this._s.busy = true;
      this._render();
      try {
        this._t.catalog = await this._hass.callWS({ type: `friedafetch_dropit/catalog_${a === "cat-apply" ? "apply" : "discard"}` });
        this._t.catError = null;
        if (a === "cat-apply") W.toast(this, t.catApplied);
      } catch (err) {
        this._t.catError = this._catError(err);
      }
      this._s.busy = false;
      await this._load();
      return;
    }
    if (a === "tpl-insert") return this._tplInsert(el.dataset.v);
    if (a === "tpl-discard") {
      delete this._t.drafts[this._tplKey()];
      this._t.error = null;
      return this._render();
    }
    if (a === "send-discard") {
      this._t.send = null;
      this._t.sendError = null;
      return this._render();
    }
    if (a === "send-save") {
      const d = this._t.send;
      const max = this._s.data.summary.max_daily_limit || 50;
      const limit = Number(d?.limit);
      if (!d || !Number.isInteger(limit) || limit < 1 || limit > max) {
        this._t.sendError = fmt(t.sendLimitBad, max);
        return this._render();
      }
      this._s.busy = true;
      this._render();
      try {
        await this._ws({ type: "friedafetch_dropit/sending", daily_limit: limit, test_mode: !!d.test });
        this._t.send = null;
        W.toast(this, t.sendSaved);
        await new Promise((ok) => setTimeout(ok, 1500)); // the entry reloads with the new options
        await this._load();
      } catch (err) {
        this._t.sendError = err?.message || String(err);
      }
      this._s.busy = false;
      return this._render();
    }
    if (a === "tpl-save" || a === "tpl-preview") {
      try {
        if (a === "tpl-save") {
          this._s.busy = true;
          this._t.list = (await this._tplSend("template_save")).templates;
          delete this._t.drafts[this._tplKey()];
          W.toast(this, t.tplSaved);
        } else {
          const l = await this._tplSend("template_preview");
          this._s.letter = { ...l, kind: "preview", name: t.tplPreviewTitle };
        }
        this._t.error = null;
      } catch (err) {
        this._t.error = this._tplError(err);
      }
      this._s.busy = false;
      this._render();
      if (this._s.letter) this.shadowRoot.querySelector(".modal.letter button[data-action='letter-close']")?.focus();
      return;
    }
    if (a === "tpl-reset") {
      this._s.confirm = { title: t.tplResetTitle, text: t.tplResetText, ok: t.tplReset, icon: "restore", id: this._tplKey(), kind: "tpl-reset" };
      this._render();
      this.shadowRoot.querySelector("[data-action='confirm-no']:not(.modal-backdrop)")?.focus();
      return;
    }
    if (a === "seg") {
      this._f.seg = el.dataset.v;
      this._pages.brokers = 0;
      return this._render();
    }
    if (a === "open") {
      this._s.open = this._s.open === id ? null : id;
      return this._render();
    }
    if (a === "round" && this._s.data?.summary?.live) {
      // real letters in the user's name: say so once more before a whole round goes out
      this._s.confirm = { title: t.confirmRound, text: fmt(t.confirmRoundText, this._s.data.summary.daily_limit), ok: t.startRound, icon: "paw", kind: "round" };
      this._render();
      this.shadowRoot.querySelector("[data-action='confirm-no']:not(.modal-backdrop)")?.focus();
      return;
    }
    if (a === "round" || (a === "confirm-yes" && this._s.confirm?.kind === "round")) {
      this._s.confirm = null;
      return this._do({ type: "friedafetch_dropit/round" }, (r) => W.toast(this, r.queued ? fmt(t.roundQueued, r.queued) : t.roundNothing));
    }
    if (a === "scan") return this._do({ type: "friedafetch_dropit/scan" }, (r) => W.toast(this, fmt(t.scanDone, r.changed)));
    if (a === "letter") {
      const kind = el.dataset.kind || "request";
      try {
        const l = await this._ws({ type: "friedafetch_dropit/letter", broker: id, kind });
        this._s.letter = { ...l, kind, name: this._row(id)?.name || "" };
      } catch (err) {
        this._s.error = err?.message || String(err);
      }
      this._render();
      this.shadowRoot.querySelector(".modal.letter button[data-action='letter-close']")?.focus();
      return;
    }
    if (a === "reply") {
      this._s.reading = id; // the mail comes from the mailbox: a moment, longer if it was moved since
      this._render();
      try {
        const which = el.dataset.which || "reply";
        const l = await this._ws({ type: "friedafetch_dropit/reply", broker: id, which });
        this._s.letter = { ...l, kind: "reply", which, name: this._row(id)?.name || "" };
      } catch (err) {
        this._s.error = err?.message === "reply_gone" ? t.replyGone : err?.message || String(err);
      }
      this._s.reading = null;
      this._render();
      this.shadowRoot.querySelector(".modal.letter button[data-action='letter-close']")?.focus();
      return;
    }
    if (a === "letter-close") {
      this._s.letter = null;
      return this._render();
    }
    if (a === "letter-copy") {
      const ok = await W.copyText(`${this._s.letter.subject}\n\n${this._s.letter.body}`, el);
      if (ok) W.toast(this, t.copied);
      return;
    }
    if (a?.startsWith("done-")) return this._do({ type: "friedafetch_dropit/mark", broker: id, action: "done", outcome: a.slice(5) });
    if (a === "push") {
      this._s.pushing = id; // a letter takes a few seconds through iCloud: show that it is on its way
      try {
        await this._do({ type: "friedafetch_dropit/push", broker: id }, (r) =>
          W.toast(this, r.sent ? t.pushSent : fmt(t.pushWaiting, t[`wait_${r.waiting || "queue"}`] || t.wait_queue)),
        );
      } finally {
        this._s.pushing = null;
        this._render();
      }
      return;
    }
    if (a?.startsWith("mark-")) return this._do({ type: "friedafetch_dropit/mark", broker: id, action: a.slice(5) });
    if (a === "mark") return this._do({ type: "friedafetch_dropit/mark", broker: id, action: el.dataset.mark });
    if (a === "exclude") {
      this._s.confirm = { title: fmt(t.confirmExclude, this._row(id)?.name || ""), text: t.confirmExcludeText, ok: t.exclude, icon: "cancel", id };
      this._render();
      this.shadowRoot.querySelector("[data-action='confirm-no']:not(.modal-backdrop)")?.focus();
      return;
    }
    if (a === "confirm-no") {
      this._s.confirm = null;
      return this._render();
    }
    if (a === "confirm-yes") {
      const target = this._s.confirm?.id;
      const kind = this._s.confirm?.kind;
      this._s.confirm = null;
      if (kind === "tpl-reset") {
        try {
          this._t.list = (await this._ws({ type: "friedafetch_dropit/template_reset", key: target })).templates;
          delete this._t.drafts[target];
          this._t.error = null;
          W.toast(this, t.tplResetDone);
        } catch (err) {
          this._t.error = this._tplError(err);
        }
        return this._render();
      }
      return this._do({ type: "friedafetch_dropit/mark", broker: target, action: "exclude" });
    }
  }
}

if (!customElements.get("friedafetch-dropit-panel")) customElements.define("friedafetch-dropit-panel", DropItPanel);
