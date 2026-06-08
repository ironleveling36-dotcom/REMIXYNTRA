/* ═══════════════════════════════════════════════════════════════════════════
   Myntra Mini App — frontend JS
   Uses Telegram WebApp SDK for auth (initData forwarded as X-Init-Data header)
   ═══════════════════════════════════════════════════════════════════════════ */

const tg = window.Telegram.WebApp;
tg.expand();
tg.ready();
tg.enableClosingConfirmation();

// ── INIT DATA (auth) ──────────────────────────────────────────────────────────
const INIT_DATA = tg.initData || "";          // real device
const IS_DEV    = !INIT_DATA;                 // running outside Telegram

// ── API HELPER ────────────────────────────────────────────────────────────────
const API = {
  async call(method, path, body = null) {
    const opts = {
      method,
      headers: {
        "Content-Type": "application/json",
        "X-Init-Data": INIT_DATA || "dev_mode",
      },
    };
    if (body) opts.body = JSON.stringify(body);
    const res = await fetch(path, opts);
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "Request failed");
    }
    return res.json();
  },
  get:    (path)       => API.call("GET",    path),
  post:   (path, body) => API.call("POST",   path, body),
  delete: (path)       => API.call("DELETE", path),
};

// ── TOAST ─────────────────────────────────────────────────────────────────────
const Toast = {
  _timer: null,
  show(msg, duration = 2200) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(this._timer);
    this._timer = setTimeout(() => el.classList.remove("show"), duration);
  },
};

// ── SCREEN ROUTER ─────────────────────────────────────────────────────────────
const App = {
  _stack: ["screen-home"],

  go(screenId) {
    const current = document.querySelector(".screen.active");
    const next    = document.getElementById(screenId);
    if (!next || (current && current.id === screenId)) return;
    if (current) { current.classList.remove("active"); current.classList.add("slide-out"); }
    next.classList.add("active");
    next.classList.remove("slide-out");
    this._stack.push(screenId);
    // Lazy-load screen data
    if (screenId === "screen-accounts")    Accounts.load();
    if (screenId === "screen-coupons")     Coupons.load();
    if (screenId === "screen-orders")      Orders.load();
    if (screenId === "screen-new-order")   Accounts.loadForOrder();
    if (screenId === "screen-coupons-select") Coupons.loadSelect();
    // Show/hide Telegram back button
    if (this._stack.length > 1) tg.BackButton.show();
    else tg.BackButton.hide();
    setTimeout(() => { if (current) current.classList.remove("slide-out"); }, 400);
  },

  back() {
    if (this._stack.length <= 1) return;
    const current = document.querySelector(".screen.active");
    this._stack.pop();
    const prevId  = this._stack[this._stack.length - 1];
    const prev    = document.getElementById(prevId);
    if (current) { current.classList.remove("active"); }
    if (prev)    { prev.classList.add("active"); prev.classList.remove("slide-out"); }
    if (this._stack.length <= 1) tg.BackButton.hide();
  },
};

tg.BackButton.onClick(() => App.back());

// ── ORDER STATE ───────────────────────────────────────────────────────────────
const State = {
  acc:             null,   // selected account
  product:         null,   // fetched product info
  selectedSize:    null,
  selectedCoupons: [],
  addrIdx:         0,
  _sse:            null,
};

// ── ACCOUNTS ──────────────────────────────────────────────────────────────────
const Accounts = {
  _list: [],

  async load() {
    const el = document.getElementById("accounts-list");
    el.innerHTML = '<div class="loading-spinner"></div>';
    try {
      this._list = await API.get("/api/accounts");
      el.innerHTML = "";
      if (!this._list.length) {
        el.innerHTML = '<div class="empty-state">No accounts yet. Tap + to add one.</div>';
        return;
      }
      this._list.forEach(acc => el.appendChild(this._card(acc, false)));
    } catch (e) { el.innerHTML = `<div class="empty-state">Error: ${e.message}</div>`; }
  },

  async loadForOrder() {
    const el = document.getElementById("order-accounts-list");
    el.innerHTML = '<div class="loading-spinner"></div>';
    try {
      this._list = await API.get("/api/accounts");
      el.innerHTML = "";
      if (!this._list.length) {
        el.innerHTML = `<div class="empty-state">No accounts saved.
          <br><br><button class="btn-primary" onclick="App.go('screen-add-account')" style="margin-top:12px">Add Account</button>
        </div>`;
        return;
      }
      this._list.forEach(acc => el.appendChild(this._card(acc, true)));
    } catch (e) { el.innerHTML = `<div class="empty-state">Error: ${e.message}</div>`; }
  },

  _card(acc, forOrder) {
    const div = document.createElement("div");
    div.className = "account-item";
    div.innerHTML = `
      <div class="acc-info">
        <div class="acc-name">📱 ${acc.nickname || "Account"}</div>
        <div class="acc-phone">+91 ****${acc.phone.slice(-4)}</div>
      </div>
      <div class="item-actions">
        ${forOrder
          ? `<button class="select-btn" onclick="Accounts.selectForOrder(${acc.id})">Select</button>`
          : `<button class="del-btn" onclick="Accounts.delete(${acc.id}, event)">🗑️</button>`
        }
      </div>`;
    return div;
  },

  selectForOrder(accId) {
    State.acc = this._list.find(a => a.id === accId);
    if (!State.acc) return;
    App.go("screen-product-url");
  },

  async delete(accId, e) {
    e.stopPropagation();
    tg.showConfirm("Remove this account?", async (ok) => {
      if (!ok) return;
      try {
        await API.delete(`/api/accounts/${accId}`);
        Toast.show("Account removed");
        this.load();
      } catch (err) { Toast.show("Error: " + err.message); }
    });
  },

  async startLogin(resend = false) {
    const phoneRaw = document.getElementById("add-phone").value.trim();
    const nickname = document.getElementById("add-nickname").value.trim();
    if (!phoneRaw || phoneRaw.length < 10) { Toast.show("Enter a valid 10-digit number"); return; }
    const phone = "+91" + phoneRaw.replace(/\D/g, "").slice(-10);

    const btn = document.querySelector("#screen-add-account .btn-primary");
    btn.disabled = true; btn.textContent = "Sending...";
    try {
      await API.post("/api/order/login", { phone, nickname });
      State._pendingPhone    = phone;
      State._pendingNickname = nickname;
      document.getElementById("otp-phone-label").textContent = phone;
      App.go("screen-otp");
    } catch (e) {
      Toast.show("Error: " + e.message);
    } finally {
      btn.disabled = false; btn.textContent = "Send OTP";
    }
  },

  async verifyOtp() {
    const otp = document.getElementById("otp-input").value.trim();
    if (!otp || otp.length < 4) { Toast.show("Enter OTP"); return; }
    const btn = document.querySelector("#screen-otp .btn-primary");
    btn.disabled = true; btn.textContent = "Verifying...";
    try {
      const res = await API.post("/api/order/verify-otp", { otp });
      Toast.show("✅ Logged in: " + res.phone);
      document.getElementById("otp-input").value = "";
      App.go("screen-accounts");
      this.load();
    } catch (e) {
      Toast.show("❌ " + e.message);
    } finally {
      btn.disabled = false; btn.textContent = "Verify OTP";
    }
  },
};

// ── ORDER FLOW ────────────────────────────────────────────────────────────────
const Order = {

  async fetchProduct() {
    const url = document.getElementById("product-url-input").value.trim();
    if (!url || !url.includes("myntra.com")) {
      Toast.show("Enter a valid Myntra URL"); return;
    }
    if (!State.acc) { Toast.show("No account selected"); return; }
    const btn = document.querySelector("#screen-product-url .btn-primary");
    btn.disabled = true; btn.textContent = "Fetching...";
    try {
      const info = await API.post("/api/order/fetch-product", {
        url, acc_id: State.acc.id
      });
      State.product = info;
      this._renderProduct(info);
      App.go("screen-product-detail");
    } catch (e) {
      Toast.show("Error: " + e.message);
    } finally {
      btn.disabled = false; btn.textContent = "Fetch Product";
    }
  },

  _renderProduct(p) {
    const img = document.getElementById("product-img");
    if (p.image_url) { img.src = p.image_url; img.style.display = "block"; }
    else              img.style.display = "none";
    document.getElementById("product-title").textContent    = p.title || "Product";
    document.getElementById("product-price").textContent    = p.price || "";
    document.getElementById("product-original").textContent = p.original_price || "";
    const disc = document.getElementById("product-discount");
    disc.textContent = p.discount || ""; disc.style.display = p.discount ? "inline" : "none";

    const avGrid   = document.getElementById("size-buttons");
    const soldGrid = document.getElementById("size-sold");
    avGrid.innerHTML = ""; soldGrid.innerHTML = "";

    const avail = p.sizes.filter(s => s.available);
    const sold  = p.sizes.filter(s => !s.available);

    document.querySelector(".sold-label").style.display = sold.length ? "block" : "none";

    avail.forEach(s => {
      const b = document.createElement("button");
      b.className = "size-btn";
      b.textContent = s.label;
      b.onclick = () => this.selectSize(s.label, b);
      avGrid.appendChild(b);
    });
    sold.forEach(s => {
      const b = document.createElement("button");
      b.className = "size-btn sold-out";
      b.textContent = s.label;
      b.disabled = true;
      soldGrid.appendChild(b);
    });
  },

  selectSize(label, btnEl) {
    document.querySelectorAll(".size-btn").forEach(b => b.classList.remove("selected"));
    btnEl.classList.add("selected");
    State.selectedSize = label;
    // After a tiny delay, advance to coupon screen
    setTimeout(() => App.go("screen-coupons-select"), 180);
  },

  skipCoupons() {
    State.selectedCoupons = [];
    App.go("screen-address");
  },

  applyCoupons() {
    // selectedCoupons already toggled in-place
    App.go("screen-address");
  },

  selectAddress(idx) {
    State.addrIdx = idx;
    this._renderSummary();
    App.go("screen-payment");
  },

  _renderSummary() {
    const box = document.getElementById("order-summary-box");
    const p   = State.product || {};
    const selected = State.selectedCoupons;
    box.innerHTML = `
      <div class="summary-row"><span class="label">Product</span><span class="value" style="max-width:55%;text-align:right;font-size:13px">${p.title || "—"}</span></div>
      <div class="summary-row"><span class="label">Size</span><span class="value">${State.selectedSize || "—"}</span></div>
      <div class="summary-row"><span class="label">Price</span><span class="value">${p.price || "—"}</span></div>
      <div class="summary-row"><span class="label">Coupons</span><span class="value" style="color:var(--accent)">${selected.length ? selected.join(", ") : "None"}</span></div>
      <div class="summary-row"><span class="label">Address</span><span class="value">Saved #${State.addrIdx + 1}</span></div>
      <div class="summary-row"><span class="label">Payment</span><span class="value">💵 COD</span></div>
    `;
  },

  confirmOrder() {
    if (!State.acc || !State.selectedSize) {
      Toast.show("Missing order details"); return;
    }
    tg.showConfirm("Place this order with COD?", (ok) => {
      if (!ok) return;
      this._placeOrder();
    });
  },

  async _placeOrder() {
    App.go("screen-progress");
    const stepsEl = document.getElementById("progress-steps");
    stepsEl.innerHTML = "";

    // Start SSE
    const sse = new EventSource("/api/order/progress");
    State._sse = sse;

    sse.onmessage = (e) => {
      const d = JSON.parse(e.data);
      this._addStep(stepsEl, d.step, d.message);
      if (d.step === "done") {
        sse.close();
        this._showResult(true, "Order Placed! 🎉", d.order_id || "", d.coupon_results || []);
      }
      if (d.step === "error") {
        sse.close();
        this._showResult(false, "Order Failed", d.message, []);
      }
      if (d.step === "cancelled") { sse.close(); App.back(); }
    };
    sse.onerror = () => {
      sse.close();
      this._addStep(stepsEl, "error", "Connection lost");
    };

    try {
      await API.post("/api/order/place", {
        acc_id:   State.acc.id,
        url:      State.product.url,
        size:     State.selectedSize,
        coupons:  State.selectedCoupons,
        addr_idx: State.addrIdx,
      });
    } catch (e) {
      sse.close();
      this._showResult(false, "Order Failed", e.message, []);
    }
  },

  _addStep(container, step, msg) {
    const icons = {
      start:"🛍️", size:"📏", bag:"🛒", checkout:"📋", coupons:"🎟️",
      coupons_done:"✅", checkout2:"🔄", address:"📍", payment:"💵",
      confirm:"✅", done:"🎉", error:"❌", cancelled:"✖️",
    };
    const div = document.createElement("div");
    div.className = "step-item";
    div.innerHTML = `<span class="step-icon">${icons[step] || "⚙️"}</span>
                     <span class="step-text">${msg}</span>`;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
  },

  _showResult(success, title, orderId, couponResults) {
    document.getElementById("result-icon").textContent    = success ? "🎉" : "❌";
    document.getElementById("result-title").textContent   = title;
    document.getElementById("result-message").textContent = success
      ? "Your order has been placed successfully!"
      : "Something went wrong. Please try again.";

    const oid = document.getElementById("result-order-id");
    if (orderId) {
      oid.textContent = "Order ID: " + orderId;
      oid.style.display = "block";
    } else { oid.style.display = "none"; }

    const crl = document.getElementById("coupon-results-list");
    crl.innerHTML = "";
    couponResults.forEach(r => {
      const div = document.createElement("div");
      div.className = "coupon-result-row";
      div.innerHTML = `
        <span class="${r.success ? 'cr-ok' : 'cr-fail'}">${r.success ? "✅" : "❌"}</span>
        <span class="cr-code">${r.code}</span>
        <span class="cr-msg">${r.message || ""} ${r.savings || ""}</span>`;
      crl.appendChild(div);
    });

    setTimeout(() => App.go("screen-result"), 600);
  },

  async cancel() {
    try { await API.post("/api/order/cancel"); }
    catch {}
    if (State._sse) { State._sse.close(); State._sse = null; }
    App.back(); App.back();
  },
};

// ── COUPONS ───────────────────────────────────────────────────────────────────
const Coupons = {
  _list: [],

  async load() {
    const el = document.getElementById("coupons-list");
    el.innerHTML = '<div class="loading-spinner"></div>';
    try {
      this._list = await API.get("/api/coupons");
      el.innerHTML = "";
      if (!this._list.length) {
        el.innerHTML = '<div class="empty-state">No coupons saved yet.</div>'; return;
      }
      this._list.forEach(c => el.appendChild(this._card(c)));
    } catch (e) { el.innerHTML = `<div class="empty-state">Error: ${e.message}</div>`; }
  },

  _card(c) {
    const div = document.createElement("div");
    div.className = "coupon-item";
    div.innerHTML = `
      <div class="coupon-info">
        <div class="coupon-code">🎟️ ${c.code}</div>
        <div class="coupon-note">${c.note || "No note"}</div>
      </div>
      <div class="item-actions">
        <button class="del-btn" onclick="Coupons.delete(${c.id}, event)">🗑️</button>
      </div>`;
    return div;
  },

  async loadSelect() {
    const el = document.getElementById("coupon-select-list");
    el.innerHTML = '<div class="loading-spinner"></div>';
    try {
      this._list = await API.get("/api/coupons");
      el.innerHTML = "";
      if (!this._list.length) {
        el.innerHTML = '<div class="empty-state">No coupons saved. Skip or add coupons first.</div>';
        return;
      }
      this._list.forEach(c => el.appendChild(this._selectCard(c)));
      this._updateCount();
    } catch (e) { el.innerHTML = `<div class="empty-state">Error: ${e.message}</div>`; }
  },

  _selectCard(c) {
    const alreadySelected = State.selectedCoupons.includes(c.code);
    const div = document.createElement("div");
    div.className = "coupon-select-item" + (alreadySelected ? " selected" : "");
    div.id = `cs-${c.id}`;
    div.innerHTML = `
      <div class="check-circle">${alreadySelected ? "✓" : ""}</div>
      <div class="coupon-select-info">
        <div class="coupon-select-code">${c.code}</div>
        <div class="coupon-select-note">${c.note || "—"}</div>
      </div>`;
    div.onclick = () => this.toggle(c.code, c.id);
    return div;
  },

  toggle(code, id) {
    const idx = State.selectedCoupons.indexOf(code);
    const el  = document.getElementById(`cs-${id}`);
    if (idx === -1) {
      State.selectedCoupons.push(code);
      el.classList.add("selected");
      el.querySelector(".check-circle").textContent = "✓";
    } else {
      State.selectedCoupons.splice(idx, 1);
      el.classList.remove("selected");
      el.querySelector(".check-circle").textContent = "";
    }
    this._updateCount();
  },

  _updateCount() {
    const n = State.selectedCoupons.length;
    document.getElementById("coupon-count").textContent =
      n === 0 ? "None selected" : `${n} selected`;
  },

  async add() {
    const code = document.getElementById("new-coupon-code").value.trim().toUpperCase();
    const note = document.getElementById("new-coupon-note").value.trim();
    if (!code) { Toast.show("Enter a coupon code"); return; }
    const btn = document.querySelector("#screen-add-coupon .btn-primary");
    btn.disabled = true; btn.textContent = "Saving...";
    try {
      await API.post("/api/coupons", { code, note });
      document.getElementById("new-coupon-code").value = "";
      document.getElementById("new-coupon-note").value = "";
      Toast.show(`✅ Coupon ${code} saved`);
      App.back();
      this.load();
    } catch (e) {
      Toast.show("Error: " + e.message);
    } finally {
      btn.disabled = false; btn.textContent = "Save Coupon";
    }
  },

  async delete(id, e) {
    e.stopPropagation();
    tg.showConfirm("Delete this coupon?", async (ok) => {
      if (!ok) return;
      try {
        await API.delete(`/api/coupons/${id}`);
        Toast.show("Coupon deleted");
        this.load();
      } catch (err) { Toast.show("Error: " + err.message); }
    });
  },
};

// ── ORDERS ────────────────────────────────────────────────────────────────────
const Orders = {
  async load() {
    const el = document.getElementById("orders-list");
    el.innerHTML = '<div class="loading-spinner"></div>';
    try {
      const orders = await API.get("/api/orders");
      el.innerHTML = "";
      if (!orders.length) {
        el.innerHTML = '<div class="empty-state">No orders yet.</div>'; return;
      }
      orders.forEach(o => {
        const div = document.createElement("div");
        div.className = "order-item";
        const date = new Date(o.created_at + " UTC").toLocaleString();
        const statusEmoji = {placed:"✅",error:"❌",pending:"⏳",failed:"❌"}[o.status] || "⚙️";
        div.innerHTML = `
          <div class="acc-info" style="flex:1">
            <div class="acc-name">${statusEmoji} ${o.status.toUpperCase()}</div>
            <div class="acc-phone" style="font-size:11px;word-break:break-all">${o.product_url}</div>
            <div class="acc-phone">Size: ${o.size || "—"} | ${date}</div>
            ${o.coupons ? `<div class="acc-phone">🎟️ ${o.coupons}</div>` : ""}
          </div>`;
        el.appendChild(div);
      });
    } catch (e) { el.innerHTML = `<div class="empty-state">Error: ${e.message}</div>`; }
  },
};

// ── INIT ──────────────────────────────────────────────────────────────────────
window.App      = App;
window.Accounts = Accounts;
window.Order    = Order;
window.Coupons  = Coupons;
window.Orders   = Orders;

// Set Telegram theme CSS vars
document.documentElement.style.setProperty("--tg-theme-bg-color",
  tg.themeParams.bg_color || "#ffffff");
document.documentElement.style.setProperty("--tg-theme-text-color",
  tg.themeParams.text_color || "#222222");
document.documentElement.style.setProperty("--tg-theme-secondary-bg-color",
  tg.themeParams.secondary_bg_color || "#f5f5f5");
document.documentElement.style.setProperty("--tg-theme-hint-color",
  tg.themeParams.hint_color || "#888888");
document.documentElement.style.setProperty("--tg-theme-button-color",
  tg.themeParams.button_color || "#ff3f6c");
document.documentElement.style.setProperty("--tg-theme-button-text-color",
  tg.themeParams.button_text_color || "#ffffff");
