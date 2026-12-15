# How Rank Compass works, explained from zero

Read this with the code open next to it. The rule from your last project still holds: if you can explain every section below in your own words without looking, you can defend this project in any interview. The parts you can't explain are the parts to study.

Contents

1. What you need to learn (and in what order)
2. The problem in plain words: how JoSAA actually works
3. The big picture: four pieces
4. Step 1: getting the data (web scraping an ASP.NET form)
5. Step 2: cleaning the data (pandas)
6. Step 3: the rules (`eligible_rows`)
7. Step 4: the prediction (`chance` and `predict`)
8. Step 5: the web app (Flask + JavaScript)
9. Testing
10. Honest weaknesses, and how you'd fix them
11. Interview questions with answers
12. Exercises to make it truly yours

---

## 1. What you need to learn (and in what order)

You don't need all of this before you start reading the code. Learn each item when you hit it, in this order. The time estimates are for someone who already knows basic Python and is studying for JEE, so 30 to 60 minutes a day.

| # | Topic | Why this project needs it | Where it appears | Rough time |
|---|---|---|---|---|
| 1 | Python basics: functions, dicts, lists, f-strings, `dataclass` | Everything is Python | All `.py` files | You have this |
| 2 | CSV files and what a "table" is | The data is one big table | `data/cutoffs.csv` | 1 hour |
| 3 | **pandas**: `read_csv`, filtering with `df[df.col == x]`, `&` and `|`, `.map`, `groupby`, `concat` | All the data work | `build_data.py`, `predictor.py` | 1 to 2 weeks |
| 4 | **Regular expressions** (`re`): `re.search`, `re.findall`, groups | Pulling values out of HTML and program names | `fetch_josaa.py`, `build_data.py` | 3 to 4 days |
| 5 | How the web works: HTTP GET vs POST, forms, cookies, HTML tables | The scraper pretends to be a browser | `fetch_josaa.py` | 3 to 4 days |
| 6 | **requests** library | Sends those HTTP requests from Python | `fetch_josaa.py` | 1 day |
| 7 | **Flask**: routes, `request.get_json`, `jsonify`, templates, status codes | The web server | `app.py` | You learned this in Mistake Log v2 |
| 8 | JavaScript: `fetch`, `async/await`, DOM, `localStorage`, `Blob` | The page in the browser | `static/app.js` | 1 week |
| 9 | Backtesting: train on the past, test on a later year, no leakage | Proving the labels are honest | `scripts/backtest.py` | 2 days |
| 10 | **pytest**: plain `assert`, fixtures, `parametrize` | Proving the rules are right | `test_predictor.py` | 2 days |
| 11 | The JoSAA rules themselves | The whole point. Wrong rules = wrong advice | Section 2 below | 1 hour, and you'll need them in 2028 anyway |

If you only have time for one thing, make it pandas. It's the most job-relevant skill here: data analyst, data engineer and backend roles all use it daily.

---

## 2. The problem in plain words: how JoSAA actually works

JoSAA (Joint Seat Allocation Authority) runs one combined counselling for IITs, NITs, IIITs and other government-funded technical institutes (GFTIs).

- You fill a **choice list**: college + branch pairs, in your order of preference.
- JoSAA goes through students from best rank to worst. Each student gets the highest choice on their list that still has a seat they're eligible for.
- It does this in **rounds** (5 or 6). Between rounds, students accept, leave or float up, seats free up, and the last admitted rank moves.
- For every seat type, JoSAA publishes the **opening rank** (best rank admitted) and **closing rank** (worst rank admitted).

So the closing rank answers one question: "What was the worst rank that still got this seat?" If your rank is at or below that number (smaller is better), a student like you got in that year.

A "seat type" is not just college + branch. It's all of these together:

| Field | Values | What it means |
|---|---|---|
| Quota | AI, HS, OS, (JK, LA, GO) | All India (IITs, IIITs, some GFTIs). Home State: for students from the institute's state. Other State: everyone else. JK/LA/GO: special quotas for J&K, Ladakh, Goa residents. |
| Seat type | OPEN, EWS, OBC-NCL, SC, ST, and each with (PwD) | The reservation category of the seat |
| Gender | Gender-Neutral, Female-only | Female-only seats are extra (supernumerary) seats only female candidates can take. Female candidates can also take gender-neutral seats. |

And which rank is compared depends on the seat:

- IIT seats use your **JEE Advanced** rank. Every other institute uses your **JEE Main** rank.
- OPEN seats use your **CRL** (Common Rank List) rank. A category seat (say OBC-NCL) uses your **category rank** (your position among OBC-NCL candidates only).
- A reserved-category student competes for **both** OPEN seats (with CRL rank) and their category's seats (with category rank).

This is the domain knowledge most students don't have when they fill choices, and it's exactly what the code encodes.

---

## 3. The big picture: four pieces

```
 1. fetch_josaa.py      official JoSAA site  ->  data/raw/raw_2025_r6.csv  (one file per year+round)
 2. build_data.py       raw files (pandas)   ->  data/cutoffs.csv          (one clean table)
 3. predictor.py        the rules + the Safe/Likely/Reach logic  (pure Python, no web)
    backtest.py         checks those labels against what really happened later
 4. app.py + static/    Flask API + the page students use
```

Why split it like this?

- **Fetching is slow and rare** (about a minute per year+round, once a year). Prediction must be instant and happen thousands of times. So we fetch once, save to a file, and the app only reads the file.
- **`predictor.py` has no web code.** That means the tests can call it directly, and you could reuse it in a command line tool or a Telegram bot without touching it. This idea is called *separation of concerns*.

---

## 4. Step 1: getting the data (`scripts/fetch_josaa.py`)

The JoSAA archive page is an old-style **ASP.NET WebForms** page. There's no download button and no API. You pick Year, then Round, then Institute Type, Institute, Program and Seat Type from dropdowns. Each time you change a dropdown, the page sends a POST request to the server and reloads with the next dropdown filled in. This is called a **postback**.

The page also has hidden fields, `__VIEWSTATE` and `__EVENTVALIDATION`. They are the server's memory of what the page looked like, and the server rejects a request that doesn't send them back. So the script does exactly what a browser does:

```python
page = s.get(URL).text                       # 1. load the page once
for field, value in [("ddlYear", year), ("ddlroundno", rnd), ...]:
    form[P + field] = value                  # 2. "choose" a dropdown value
    data = hidden_fields(page) | form | {    # 3. send back the hidden fields from the LAST page
        "__EVENTTARGET": P + field, ...}     #    and say which dropdown changed
    page = s.post(URL, data=data).text       # 4. the reply is the next version of the page
```

(`a | b` on two dicts makes a new dict with both; where they share a key, `b` wins.)

Then it presses Submit and uses a regular expression to pull every `<tr>` row of the result table into a CSV.

Key ideas to be able to explain:

- `requests.Session()` keeps cookies between requests, like a browser tab does.
- Why we must send `__VIEWSTATE` from the **previous** response, not the first one: it changes after every postback.
- Selecting "ALL" for institute, program and seat type gets every seat in one table (about 11,000 rows), so one year+round is one download.
- **Being polite:** the script runs once a year, a handful of requests, so it doesn't load the government server. Never run a scraper in a tight loop against a public site.

Weakness: regex on HTML is fragile. If JoSAA changes its table's HTML, the regex breaks. A proper HTML parser (BeautifulSoup or `pandas.read_html`) would be sturdier. We used regex to avoid an extra dependency.

---

## 5. Step 2: cleaning the data (`scripts/build_data.py`)

Real data is messy. Each problem below was found by looking at the data, not guessed:

| Problem found | Fix |
|---|---|
| Names have double spaces ("Indian Institute  of Technology Bombay") | `.str.replace(r"\s+", " ")` |
| Some ranks end in "P" ("50P") | These are the **preparatory course** rank list, a different list. Dropped. |
| B.Arch and B.Planning seats | Filled from JEE Main **Paper 2** ranks, not Paper 1. Comparing them to a Paper 1 rank would be wrong, so dropped. |
| Program is one string: "Computer Science and Engineering (4 Years, Bachelor of Technology)" | A regex splits it into branch and degree. |
| Gender is long text | Shortened to "Neutral" / "Female-only". |
| Institute type isn't a column | Derived from the name (IIT, NIT, IIIT, otherwise GFTI). Note the IIIT check is case-insensitive because one institute's name is in all capitals in the source. |

The pattern in `build()`: load each raw file with `load_one`, which also adds `year` and `round` taken from the file name, then `pd.concat` them into one table and save it.

The final table has one row per (year, round, institute, branch, degree, quota, seat type, gender), with opening and closing rank. About 64,700 rows: four years of final rounds (about 41,700) plus round 1 of 2024 and 2025.

---

## 6. Step 3: the rules (`eligible_rows` in `predictor.py`)

Input: the full table and a `Student`. Output: only the rows this student may compete for, plus a new column `your_rank`, the rank JoSAA would compare for that row.

It works by **filtering**. pandas lets you write a condition on a whole column at once and get back True/False for every row (a "boolean mask"), then keep the True rows:

```python
if not s.female:
    df = df[df.gender == "Neutral"]       # male students: drop female-only seats
```

Quota, in one line:

```python
df = df[(q == "AI") | ((q == "HS") & home) | ((q == "OS") & ~home) | special_ok]
```

Read it as: keep the row if it's All India, OR (Home State AND the institute is in my state), OR (Other State AND it isn't), OR it's a special quota for my state. `|` means or, `&` means and, `~` means not. Brackets matter, because in pandas `&` binds tighter than `==`.

`home` comes from `INSTITUTE_STATE`, a dictionary I wrote by hand mapping each institute with a Home State quota to its state. A test (`test_every_home_state_institute_is_mapped`) fails if JoSAA adds a new one and we forget to map it.

Which rank to use (`pick`):

- OPEN seat: your CRL rank.
- Your category's seat: your category rank.
- Your category's PwD seat: your PwD rank.
- Any other category's seat: no rank, so the row is dropped (`dropna`).

It's run twice, once with Main ranks and once with Advanced ranks, then `adv.where(is_iit, main)` takes the Advanced rank for IIT rows and the Main rank for the rest. If you have no Advanced rank, IIT rows get no rank and are dropped. That's correct: no Advanced rank, no IIT seat.

---

## 7. Step 4: the prediction (`chance` and `predict`)

`chance(your_rank, latest_close, past_closes)` is the heart, and it's four lines:

```
Safe    your rank <= 85% of the latest closing rank, AND enough in every past year
Likely  your rank <= latest closing rank
Reach   your rank <= 115% of the latest closing rank, OR it was enough in some past year
None    otherwise (not shown)
```

Worked example: NIT Trichy CSE, Other State, OPEN closed at 1,000 in the latest year (made-up numbers).

- Rank 800: 800 ≤ 850 and fine in every year → **Safe**.
- Rank 950: not within 85%, but ≤ 1,000 → **Likely**.
- Rank 1,100: ≤ 1,150 → **Reach**.
- Rank 1,400: out of range, unless some earlier year closed at 1,400 or worse.

Why 85% and 115%? They started as judgement calls. In the real data, the median seat's final closing rank moved about 10% between 2024 and 2025 (13% between 2022 and 2023), and a quarter of seats moved 20% or more. So 15% is a bit more than one "normal" year of movement.

Then I checked them with a **backtest** (`scripts/backtest.py`): pretend it's 2025 before counselling, label seats using only 2022 to 2024, then look at what really happened in 2025.

| Label | Really got the seat in 2025 |
|---|---|
| Safe | 96.5% |
| Likely | 69.7% |
| Reach | 30.8% |

So the labels mean what they say: Safe is right about 29 times in 30, Likely about 2 in 3, Reach about 1 in 3. The same test for 2024 gives almost the same numbers.

How the backtest works: for every seat that existed in both 2024 and 2025, it invents test ranks from 50% to 130% of the 2024 closing rank, labels each with `chance()` using only older years, and records whether that rank was at or below the real 2025 closing rank. Then it groups by label and takes the average of True/False, which is the hit rate. The important discipline is **never letting the test year's data leak into the prediction**. If you labelled 2025 using 2025 data, you'd get a perfect score that means nothing.

`predict()` does this for every seat:

1. `eligible_rows` → only seats you could compete for.
2. Remember the latest year's **round 1** closing ranks (to show "would you get it in the first allotment?").
3. Keep only each year's **final round**, because that's where the seat really closed.
4. Apply the optional filters (institute type, branch text).
5. Make a **pivot table**: one row per seat (institute, branch, degree, quota, seat type, gender), one column per year, closing ranks inside. Now each seat's whole history is one row.
6. Apply the `chance` rule to **all seats at once**: `hist.ge(your_rank, axis=0)` gives True/False for "was my rank good enough that year", per seat per year. Summing across the row counts good years. Then three masks assign Reach, Likely and Safe (in that order, so a stronger label overwrites a weaker one).
7. Sort by latest closing rank, best first.

A pivot table is `groupby` plus reshaping: "split the rows into groups by these columns, and spread one column (year) out sideways". `groupby` is the same idea as SQL's `GROUP BY`.

**Why not just loop over seats?** The first version did: `for seat, group in rows.groupby(key): ... chance(...)`. It took about 0.5 seconds per student. The pandas version does the same work in about 0.07 seconds, roughly 8 times faster, because pandas runs the comparisons in compiled C code over whole columns, not one Python step at a time. This is called **vectorisation**. I checked the two versions give identical results on 15 random students before switching. `chance()` still exists, written plainly, because the tests and the backtest use it and it's the easiest place to read the rule.

---

## 8. Step 5: the web app

**`app.py`** loads `cutoffs.csv` once at startup (into `DF`), not on every request. Reading a 4 MB CSV takes time, and the data doesn't change while the app runs.

`POST /api/predict` is the main route:

1. Read the JSON the page sent.
2. Convert each rank with `_int`: blank → `None`, "15,000" → 15000 (Indian students type commas), "abc" or "-5" → error.
3. `Student.validate()` checks the rest: known category, ranks in range, at least one rank given.
4. Any problem → HTTP **400** with a readable message. Never trust the browser: anyone can send any JSON with DevTools or `curl`, so every check happens on the server even though the page also checks.
5. Call `predict` and return JSON.

Two smaller routes power the "What rank do I need?" tab: `/api/programs?institute=...` lists branches, `/api/trend?...` returns every year and round for one program.

**`static/app.js`** (the browser side):

- Hides the category-rank boxes for OPEN students and the PwD boxes unless PwD is ticked, so nobody fills in boxes that don't apply.
- Saves the form in `localStorage` so a student who comes back sees their ranks already filled in. Nothing leaves their device except the one prediction request.
- Filtering, sorting and CSV download all happen in the browser on the results it already has, so they're instant and cost the server nothing.
- `esc()` escapes text before putting it into HTML. Institute names come from outside data. If one ever contained `<script>`, inserting it raw would run it (an XSS attack). Escaping makes it plain text.
- The CSV download builds the file in memory (a `Blob`) and clicks a temporary link. No server round trip.

---

### The static version (GitHub Pages)

A Flask server needs a computer running all the time, which costs money and can fall over on result day. So there's a second way to serve the same app: `scripts/export_static.py` saves the page as plain files, plus the data as `data.json`, and `static/engine.js` repeats the rules of `predictor.py` in JavaScript inside the student's browser. `app.js` doesn't care which one answers: its `api()` function asks `engine.js` if it's loaded, and the Flask server otherwise.

Trade-off you should be able to explain: two copies of the same rules can drift apart. The defence is a test (`test_static_engine_matches_python`) that runs `engine.js` in Node on 26 random students and checks every single seat matches the Python answer. If someone changes one copy and not the other, the test fails before the site is published, because the GitHub Actions workflow runs the tests first and only deploys if they pass.

`data.json` is "columnar": every institute and branch name is stored once in a list, and each row stores just its number in that list. That's about 5 times smaller than repeating the names in every row.

## 9. Testing (`test_predictor.py`)

17 tests, run with `python -m pytest`. Most use a tiny fake table of two or three rows built by `rows(...)`, so each test checks exactly one rule:

- Home state student sees HS seats, others see OS seats.
- Female-only seats need a female student.
- Category seats use the category rank, OPEN seats the CRL rank, and an SC student never sees ST seats.
- IITs use the Advanced rank. No Advanced rank, no IITs.
- The Safe/Likely/Reach boundaries, including "equal to the closing rank still gets in".
- Round 1 is reported but the final round decides the label.
- Bad API input gets a 400.
- The JavaScript engine for the static site gives exactly the same seats and labels as Python.
- On the real data: every institute with a Home State quota is in `INSTITUTE_STATE`.

Why small fake tables, not only the real data? If a test on real data fails, you don't know whether the code or the data changed. With a three-row table you know exactly what the answer must be.

---

## 10. Honest weaknesses, and how you'd fix them

Saying these out loud in an interview makes you look stronger, not weaker.

1. **The backtest uses invented ranks spread evenly from 50% to 130% of the old closing rank.** Real students aren't spread evenly, so "96.5%" is a property of the label, not a promise to one student. And Safe still fails about 1 time in 30, usually when a seat suddenly becomes popular (a new hot branch) or seats are cut.
2. **Home State mapping is one state per institute.** A few institutes' HS quota covers more than one state or UT. Fix: change the mapping to a set of states, from the JoSAA business rules document.
3. **OPEN (PwD) for reserved-category PwD students** isn't covered, because it needs one more rank field.
4. **The scraper uses regex on HTML**, which breaks if the page layout changes. Fix: `pandas.read_html` or BeautifulSoup.
5. **Ranks only.** Many students only know their percentile. Converting percentile to rank is possible but changes every year, so it'd need its own clearly labelled estimate.
6. **No CSAB data.** CSAB special rounds fill leftover NIT seats after JoSAA, with different closing ranks.

---

## 11. Interview questions with answers

**Q: Explain your project in 30 seconds.**
Every year lakhs of JEE students must rank colleges for JoSAA counselling, using closing-rank data that's only available one year at a time on the official site. I scraped four years of official data, cleaned it with pandas, encoded the eligibility rules (quotas, categories, female seats, Main vs Advanced), and built a Flask app that tells a student which seats their rank could get, labelled Safe, Likely or Reach. I backtested the labels: "Safe" really got the seat 96.5% of the time in 2025.

**Q: Where does your data come from, and how do you know it's right?**
The official JoSAA archive. I wrote a scraper that replays the page's form postbacks. I checked a few rows by hand against the site, and the cleaning steps came from looking at the data (double spaces, "P" ranks, Paper 2 programs).

**Q: Why not just use machine learning?**
With four data points per seat, a model would mostly fit noise. I backtested the simple rule instead: Safe was right 96.5% of the time on 2025 using only older data. A model would have to beat that number on the same test to be worth its complexity, and the student could no longer check the reasoning.

**Q: How do you know your labels are any good?**
Backtesting. I label 2025 seats using only 2022 to 2024 data, then compare with the real 2025 closing ranks. Safe 96.5%, Likely 69.7%, Reach 30.8%, and 2024 gives nearly the same. The key is no leakage: the test year's data never goes into the prediction.

**Q: What's a closing rank, and why compare against it?**
The worst rank admitted to that seat in that round. If your rank is at or below it, someone with your rank got in. It's the most direct evidence there is.

**Q: How does your scraper work with an ASP.NET page?**
Each dropdown change is a POST that must include the hidden `__VIEWSTATE` and `__EVENTVALIDATION` from the previous response. I keep a `requests.Session` for cookies, replay each dropdown in order, then submit and parse the table.

**Q: What does `groupby` do in your code?**
Splits the rows into one group per seat (institute, branch, quota, seat type, gender), so I can look at each seat's closing ranks across years together and label it.

**Q: How do you handle bad input?**
Server-side validation in `_int` and `Student.validate`: blanks, commas, non-numbers, negatives, out-of-range ranks and unknown states all return HTTP 400 with a message. The page checks too, but that's only for convenience, since anyone can bypass the page.

**Q: What would break if 1,00,000 students used it on result day?**
A prediction takes about 0.07 seconds of CPU (it was 0.5 before I vectorised it with pandas), so one process handles roughly 14 a second. Fixes, in order: run several gunicorn workers (one per CPU core); cache results by input, since many students enter similar ranks; precompute the seats x years table once at startup so each request only filters; or move the logic to the browser, since the data is only a few MB, and serve it as a static site on a CDN, which scales to almost any number of users for free.

**Q: You have the rules in Python and in JavaScript. Isn't that duplication risky?**
Yes, so it's guarded: a parity test runs the JS engine in Node on random students and compares every seat with Python, and CI won't deploy if it fails. The payoff is a free static site with no server to crash on result day. If the rules grew much bigger, I'd generate one from the other or run Python in the browser instead of keeping two copies.

**Q: How is it deployed?**
A GitHub Actions workflow on every push: install, run pytest, build the static site, publish to GitHub Pages. Tests gate the deploy.

**Q: Why is `predictor.py` separate from `app.py`?**
So the rules can be tested without a web server, and reused elsewhere. The web layer only translates HTTP to function calls.

**Q: How did you test it?**
pytest, with tiny hand-built tables so each test checks one rule with a known answer, plus API tests with Flask's test client, and one test on the real data that catches unmapped home-state institutes.

**Q: What was the hardest part?**
Getting the domain rules right, not the code. For example, realising category seats compare category rank, not CRL, and that B.Arch seats use a different exam's ranks. A predictor with wrong rules gives confident wrong answers, which is worse than none.

**Q: What would you build next?**
Show each student a probability per seat, not only a label, by fitting the backtest's hit rate against "how far your rank is from the closing rank". Then multi-state Home State rules and CSAB rounds.

---

## 12. Exercises to make it truly yours

Do these yourself. They're what turn "Claude built it" into "I built it".

1. **Break down the backtest (the big one).** Change `scripts/backtest.py` to print Safe's hit rate separately for IIT, NIT, IIIT and GFTI, and for OPEN vs category seats. Where is the rule weakest? Try 0.80 in place of 0.85 and see what it does to Safe's hit rate and to how many seats are labelled Safe. That trade-off (more certain vs fewer options) is the real design decision.
2. Add an **"Institute type"** column chart: how many Safe seats per type (IIT/NIT/IIIT/GFTI).
3. Add a **`--year`** option to the fetcher that downloads all rounds of a year in one go.
4. Make the Home State mapping support more than one state per institute.
5. Read the 2025 JoSAA business rules PDF and list one rule this app gets wrong. Then fix it, with a test.
