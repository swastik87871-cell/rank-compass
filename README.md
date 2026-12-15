# Rank Compass

**Type your JEE rank, see every IIT, NIT, IIIT and GFTI seat it could get, checked against four years of official JoSAA closing ranks.**

**Live:** https://swastik87871-cell.github.io/rank-compass/ (free, no sign-up, nothing you type leaves your device)

![Rank Compass results](docs/screenshot-predict.png)

## The problem

Every June, lakhs of students who cleared JEE Main and JEE Advanced must fill a JoSAA choice list: an ordered list of college + branch pairs, for 62,853 seats in 2025 ([Careers360](https://news.careers360.com/josaa-counselling-2025-begins-for-62853-engineering-seats-in-india-iit-nit-iiit-gftis-colleges-list-jeeadv-opening-closing-rank)). The order matters: JoSAA gives you the highest choice your rank allows, and a bad list can cost you a better seat or leave you with nothing.

The data to do this well is public, but hard to use:

- JoSAA's official archive shows one year and one round at a time, through a chain of dropdowns.
- The ranks that matter depend on rules most students learn too late: IITs use JEE Advanced ranks, everyone else uses JEE Main; reserved-category seats use your **category** rank; NITs keep about half their seats for students from their own state (Home State quota); female-only seats exist only for female candidates.
- One year's closing rank is noisy. You need several years side by side to see whether a seat is a safe bet or a lucky year.

Many "college predictor" sites exist, but most hide their method and ask for your phone number first. Rank Compass shows its data source and its rule, and asks for nothing.

## What it does

1. **Find my seats.** Enter category, home state, gender, PwD status, and your JEE Main and/or Advanced ranks. It applies the JoSAA eligibility rules above to all ~11,000 seat types per year, then labels each seat you could get:
   - **Safe**: your rank is within 85% of the latest closing rank, and would have been enough in every year shown.
   - **Likely**: at or below the latest closing rank.
   - **Reach**: up to 15% above it, or it worked in an earlier year.

   **Does it work?** I backtested it: label every 2025 seat using only 2022 to 2024 data, then check what really happened in 2025.

   | Label | Test cases | Really got the seat in 2025 |
   | --- | --- | --- |
   | Safe | 39,299 | **96.5%** |
   | Likely | 42,492 | 69.7% |
   | Reach | 28,777 | 30.8% |

   Results for 2024 (96.6% / 69.3% / 32.4%) and 2023 (96.2% / 80.9% / 48.8%) are similar. Run `python scripts/backtest.py` to reproduce. (Test ranks are spread evenly from 50% to 130% of each seat's previous closing rank, so these are rates per label, not a claim about any one student.)

   Each row shows the closing rank for every year (green when your rank would have made it, red when not) and the latest round 1 closing rank, which tells you if you'd likely get the seat in the first allotment or only in later rounds. Sort, filter, and download your list as CSV to plan your choice filling.
2. **What rank do I need?** Pick a college and branch and see opening and closing ranks for every quota, year and round. For students still preparing (like Class 11 and 12), this turns "I want NIT Trichy CSE" into a concrete target number.

## Who benefits and how

| Who | Benefit |
| --- | --- |
| Students who just got their rank | A realistic shortlist in seconds, in place of hours of clicking through the JoSAA archive one year at a time. |
| Students still preparing | A concrete target rank for the college and branch they want. |
| Parents | A clear view of options, with the rules (home state, category, female seats) already applied. |
| Teachers and coaching mentors | A quick way to advise many students with the same honest method. |

## How to use it (for students)

1. Open the site. Choose your category and your home state (the state of your domicile, the one on your JEE form).
2. Tick **Female** if it applies, which adds female-only (supernumerary) seats. Tick **PwD** if it applies, then enter your PwD rank.
3. Enter your JEE Main CRL rank and, if you're not OPEN, your category rank. If you qualified JEE Advanced, enter those ranks too.
4. Press **Show my seats**. Use the Safe / Likely / Reach checkboxes, the filter box and the sort menu. Press **Download as CSV** to keep the list.
5. Build your JoSAA choice list with dream (Reach) choices at the top, then Likely, then enough Safe ones at the bottom so you're never left with nothing.
6. Confirm every number on the official JoSAA site before you lock your choices. This is a guide, not a guarantee.

## Run it yourself

Requires Python 3.10+.

```bash
pip install -r requirements.txt
python app.py              # open http://127.0.0.1:5000
python -m pytest           # 17 tests
python scripts/backtest.py # how often each label was right in past years
```

To refresh the data (for example after JoSAA 2026), download each year's final round and round 1, then rebuild:

```bash
python scripts/fetch_josaa.py 2026 6 data/raw/raw_2026_r6.csv
python scripts/fetch_josaa.py 2026 1 data/raw/raw_2026_r1.csv
python scripts/build_data.py
```

### Two ways to put it online

- **Free static site (GitHub Pages), the default.** `python scripts/export_static.py` builds `site/`: the same page, with `static/engine.js` running the rules in the browser on a compact `data.json` (2.2 MB, about 0.55 MB gzipped). No server, so it costs nothing and handles any number of students. The workflow in `.github/workflows/pages.yml` runs the tests, builds `site/` and publishes it on every push to `main`. A test (`test_static_engine_matches_python`) runs the JavaScript engine in Node on 26 random students and fails if it disagrees with `predictor.py` on a single seat.
- **Flask server.** Any Python host, start command `gunicorn app:app`. Use this if you want server-side features later (accounts, saved lists, analytics).

## How it works (short version)

```
JoSAA archive ──fetch_josaa.py──> data/raw/*.csv ──build_data.py (pandas)──> data/cutoffs.csv
                                                                                   │
        browser (templates/index.html + static/app.js) <── JSON ── app.py (Flask) ─┴─ predictor.py
```

- `scripts/fetch_josaa.py` drives the official ASP.NET form the way a browser would (it posts each dropdown choice, then reads the result table).
- `scripts/build_data.py` cleans it with pandas: fixes spacing in names, drops preparatory-course ranks ("P" ranks) and B.Arch/B.Planning seats (they use the JEE Main Paper 2 rank list), splits branch from degree, tags IIT/NIT/IIIT/GFTI.
- `predictor.py` holds all the rules and the Safe/Likely/Reach logic, with no web code, so it's tested on its own.
- `scripts/backtest.py` checks the labels against what really happened in later years.
- `app.py` is a thin Flask API that validates input and calls the predictor.
- `static/engine.js` is a browser copy of the predictor for the free static build, kept honest by a parity test.

The full plain-language walkthrough, what to learn to understand it, and interview questions are in [HOW_IT_WORKS.md](HOW_IT_WORKS.md).

## Data

Source: [JoSAA opening and closing rank archive](https://josaa.admissions.nic.in/applicant/seatmatrix/openingclosingrankarchieve.aspx), the official site. Included: final rounds of 2022 (round 6), 2023 (round 6), 2024 (round 5) and 2025 (round 6), plus round 1 of 2024 and 2025. Spot check: IIT Bombay CSE (OPEN, gender-neutral) closed at 68 in 2024, matching the official archive. About 11,000 seat rows per year. This project is not affiliated with JoSAA, NTA or any IIT.

## Limits (read before trusting a result)

- **Past data, not a promise.** Closing ranks move with seat additions, new branches and student preferences: the median seat's final closing rank moved about 10% between 2024 and 2025. "Safe" was wrong about 1 time in 30 in the backtest.
- **Not covered:** B.Arch/B.Planning, preparatory-course seats, the OPEN (PwD) list for reserved-category PwD students, and CSAB special rounds held after JoSAA.
- **Home State quota:** each institute is mapped to one state. A few institutes' home-state quota covers more than one state or UT, which this does not model yet.
- **Ranks only, no marks or percentile.** Converting percentile to rank is a guess that changes every year, so it isn't offered.
