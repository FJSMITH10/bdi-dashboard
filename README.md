# Dry Bulk Desk – an AI Baltic Dry Index dashboard

This dashboard updates itself every London business day. It shows the Baltic Dry Index (BDI)
alongside its Capesize, Panamax and Supramax components, and adds a short AI-written market
comment for brokers.

**How it works**

1. On weekday afternoons, GitHub Actions runs `fetch_bdi.py`. The script pulls the latest
   indices from OilPriceAPI, adds them to `data/bdi_history.csv`, and asks Claude to write
   a market comment based only on those numbers.
2. GitHub saves the new data back into the repository automatically.
3. A Streamlit website (`app.py`) reads that data and displays the dashboard.

All of this runs on free tiers. The only paid part is the Claude API, at a fraction of a penny per day.

---

## Setup (about 20 minutes, no coding needed)

### 1. Get your two API keys
- **OilPriceAPI**: sign up at https://www.oilpriceapi.com and copy your API key.
  The free tier gives you 50 requests a day, and this uses 4–8.
- **Claude**: go to https://console.anthropic.com, add a small amount of credit, and
  create an API key. This step is optional. Without it the numbers still update; you just
  won't get the AI comment.

### 2. Put the project on GitHub
1. Create a free account at https://github.com and click **New repository**.
   Name it `bdi-dashboard` and choose **Private** or **Public**.
   (Streamlit's free hosting is simplest with a public repo, but private works too.)
2. Click **uploading an existing file** and drag in *everything* from this folder,
   including the `.github` folder and the `data` folder.
   Tip: on a Mac, press Cmd+Shift+. in Finder to show hidden folders like `.github`.
   Or upload `daily-update.yml` separately via **Add file → Create new file** and type
   `.github/workflows/daily-update.yml` as the name.

### 3. Add your keys as secrets
In your repository go to **Settings → Secrets and variables → Actions → New repository secret** and add:
- `OILPRICE_API_KEY` – your OilPriceAPI key
- `ANTHROPIC_API_KEY` – your Claude key

Never paste keys into the code files themselves.

### 3b. Optional: email the daily broker report
Each new publication also produces a broker report (`data/reports/report_DATE.html`).
To have it emailed automatically from a Gmail account:
1. Turn on 2-Step Verification for the Google account
   (myaccount.google.com → Security).
2. Create an **App password** (myaccount.google.com/apppasswords) and copy the 16-character code.
3. Add three more repository secrets:
   - `SMTP_USER` – the Gmail address it sends from
   - `SMTP_PASSWORD` – the app password (not your normal password)
   - `REPORT_TO` – who receives it, e.g. `desk@yourfirm.com, you@gmail.com`

If you leave these out, the report is still saved; it just isn't emailed.
Each email's subject line carries the headline number, e.g.
"Dry Bulk Daily 2026-12-03: BDI 1,230 (+1.2%)".

### 4. Run it once
Open the **Actions** tab, then **Daily BDI update** → **Run workflow**. After about a minute
you'll see `data/bdi_history.csv` and `data/commentary.json` appear. From now on it runs
automatically every weekday, at 13:37 and 16:52 UTC.

### 5. Put the dashboard online
1. Go to https://share.streamlit.io and sign in with GitHub.
2. Click **Create app**, pick your `bdi-dashboard` repo, and set the main file to `app.py`.
3. Deploy. You'll get a link you can share. The site picks up each day's new data automatically.

---

## Optional: load a year of history
The free tier only provides the *latest* value, so the charts fill up one day at a time.
To start with a full year, activate OilPriceAPI's free 7-day trial and then run once on your own computer:

```
pip install -r requirements.txt
OILPRICE_API_KEY=your_key python backfill_history.py
```

Then upload the new `data/bdi_history.csv` to GitHub.

## Running it on your own computer
```
pip install -r requirements.txt
OILPRICE_API_KEY=your_key ANTHROPIC_API_KEY=your_key python fetch_bdi.py
streamlit run app.py
```

## Ideas for extending it
- Add freight news headlines to the prompt so the comment can explain *why* the market moved.
- Email the daily comment to the desk automatically.
- Add FFA forward curves, bunker prices (OilPriceAPI has marine fuels too) or Chinese iron ore imports.
- Switch the data source to the Baltic Exchange's own API once you have a licence.
  Only `fetch_latest()` in `fetch_bdi.py` needs to change.

## Data licence note
The BDI and its component indices belong to the Baltic Exchange. This prototype is fine
for a personal demo. Any commercial or client-facing use needs a Baltic Exchange data
licence (https://www.balticexchange.com/en/site-services/data-policy.html).
