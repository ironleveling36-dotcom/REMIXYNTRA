# 🛍️ Myntra Order Bot — Telegram Mini App

A full Telegram Mini App that opens inside Telegram, lets users log into Myntra via OTP, pick products, apply multiple coupons, select delivery address & COD — all in a native-feeling mobile UI.

---

## 🏗 Architecture

```
User taps "Open Myntra Bot" button in Telegram
  └── Telegram opens Mini App (HTTPS WebApp)
        └── FastAPI backend
              ├── /api/*        REST API (auth via Telegram initData)
              ├── /webhook/*    Telegram bot webhook (sends the Open button)
              ├── /app          Mini App HTML shell
              └── SSE stream    Real-time order progress → frontend
```

---

## ✨ Features

| Feature | How |
|---|---|
| 🔐 Secure Auth | Telegram `initData` HMAC-SHA256 verified server-side — no passwords |
| 📱 OTP Login | Enter phone → Playwright navigates Myntra → OTP sent → verify |
| 🔄 Session Persist | Browser cookies saved per phone → no re-login next time |
| 🛍️ Product Fetch | Paste Myntra URL → title, price, discount, image, all sizes |
| 📏 Size Select | Inline buttons — ✅ available vs ❌ sold-out |
| 🎟️ Multi-Coupon | Save unlimited coupons, toggle-select 1/2/3+, applied sequentially |
| 📍 Address Select | Pick saved Myntra addresses |
| 💵 COD Checkout | Cash on delivery end-to-end |
| 📡 Live Progress | Server-Sent Events push each order step to Mini App in real-time |
| 📦 Order History | All orders stored in SQLite, viewable in app |
| 🌙 Theme Aware | Adapts to Telegram light/dark theme automatically |

---

## 🚀 Setup

### 1. Clone & configure

```bash
git clone https://github.com/YOUR_USERNAME/myntra-miniapp.git
cd myntra-miniapp
cp .env.example .env
```

### 2. Fill `.env`

```env
TELEGRAM_BOT_TOKEN=7xxx:AAH...
BOT_USERNAME=YourBotName
PUBLIC_URL=https://your-app.railway.app   # or ngrok URL for local dev
ENCRYPTION_KEY=<generate below>
```

Generate key:
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 3. Install & run locally

```bash
pip install -r requirements.txt
playwright install chromium
uvicorn main:app --reload --port 8000
```

For local dev with Telegram, expose port with **ngrok**:
```bash
ngrok http 8000
# Copy https URL → set PUBLIC_URL in .env → restart uvicorn
```

### 4. Register Mini App with BotFather

1. Open [@BotFather](https://t.me/BotFather)
2. `/newapp` → select your bot → fill details
3. Set **Web App URL** = `https://your-app.railway.app/app`
4. Done! Users open the app via `/start` → tap the button

---

## 🚂 Deploy to Railway

1. Push to GitHub
2. Railway → New Project → Deploy from GitHub → select repo
3. Add environment variables:
   - `TELEGRAM_BOT_TOKEN`, `ENCRYPTION_KEY`, `PUBLIC_URL` (Railway gives you a domain)
4. Add **Volume** mounted at `/app/data`
5. Railway auto-deploys on push 🎉

For GitHub Actions: add `RAILWAY_TOKEN` as a GitHub secret.

---

## 📁 Structure

```
myntra-miniapp/
├── main.py                         FastAPI app + lifespan
├── requirements.txt
├── Dockerfile
├── railway.toml
├── backend/
│   ├── db/database.py              SQLite + Fernet encryption
│   ├── automation/
│   │   ├── browser.py              Playwright session manager
│   │   └── myntra.py               Myntra-specific automation
│   ├── utils/
│   │   ├── auth.py                 Telegram initData HMAC verifier
│   │   └── progress.py             SSE broadcaster
│   └── routers/
│       ├── accounts.py             Account CRUD API
│       ├── coupons.py              Coupon CRUD API
│       ├── orders.py               Order history API
│       ├── automation.py           Order pipeline + SSE
│       └── bot.py                  Telegram webhook handler
└── frontend/
    ├── index.html                  Single-page Mini App shell
    ├── css/style.css               Telegram-theme-aware styles
    └── js/app.js                   Screen router + API calls + SSE
```

---

## 🔄 Mini App Flow

```
/start bot command
  └── Bot sends inline button "Open Myntra Bot"
        └── Tap → Telegram Mini App opens at /app
              ├── Home → New Order
              │     ├── Select / Add Account
              │     │     └── (new) Enter phone → OTP → logged in
              │     ├── Paste product URL → fetch
              │     ├── Select size
              │     ├── Toggle coupons (multi-select)
              │     ├── Select address
              │     ├── Confirm (COD)
              │     └── Live progress via SSE → 🎉 Order placed
              ├── Accounts → manage saved accounts
              ├── Coupons  → add / delete coupons
              └── My Orders → view history
```
