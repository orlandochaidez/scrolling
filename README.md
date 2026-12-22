# Scrolling

A clean, swipeable learning feed — science, math, AI, money, space, history, and good quotes in vertical motion cards, mixed with fresh news and full-screen photos. Built to replace doomscrolling.

No ads, no account, no tracking. Likes, saves, and XP live only in your browser's local storage, and your likes tilt what shows up first when you reshuffle.

## How the fresh stuff works

A GitHub Action runs twice a day (Sun–Fri, morning + afternoon Pacific) and rebuilds `news.json` via `fetch_news.py`:

- **Hacker News** top 10, spaced far apart in the deck
- **AI** — OpenAI, MIT Tech Review, DeepMind
- **Science** — Quanta, ScienceDaily, Live Science
- **Money/economy** — CNBC, BBC Business, Marginal Revolution, Federal Reserve
- **World** — BBC World, hard-filtered: no war, death, disaster, or political-complainy headlines
- **Weed** — Marijuana Moment, MJBizDaily
- **History** — Smithsonian, Atlas Obscura
- **Tech/startups** — Ars Technica, Y Combinator, Product Hunt
- **Photos** — NASA (rockets, Earth/space) and Wikimedia Commons (food, supercars, jets, wild animals, vintage pin-up posters), credited on-card

Every news card links to the source. The deck also mixes in calisthenics cards, drink-water reminders, and a "still scrolling?" check-in every 5 minutes.

Single-file app (`index.html`), no build step, no dependencies, $0 to run.
