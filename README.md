Judges: click 'Try Judge Demo', no login needed.

# Bujhi (বুঝি) - build beyond the right answer

*Bujhi* means **"I understand"** in Bangla. It is a small web prototype for the ConstructEd 2026 hackathon (theme: educational technology that builds real understanding, not just accurate answers).

## Problem

A student can give a correct textbook answer by memorizing a definition, a formula or a worked example. When the same idea shows up in a new situation, the memorized answer may not help. Most educational tools only check whether an answer is right or wrong, so they cannot tell these cases apart:

1. a student who understands the concept,
2. a student who memorized the textbook answer,
3. a student with a gap in the foundation,
4. a student who understands but lacks confidence.

This matters in Bangladesh, where exam preparation often rewards recall, and everywhere else where practice questions look like the textbook. You do not need to know any national curriculum to follow Bujhi: the demo topic is probability and evidence, which is the same everywhere.

## Idea

For one concept at a time, Bujhi asks **two questions about the same idea**:

- **Recall**: a textbook-style question.
- **Twist**: the same underlying idea in a different context.

Before submitting the twist answer, the student rates their **confidence (1 to 5)**. Comparing the two answers, and the confidence, gives *indicators* such as "evidence consistent with understanding", "may suggest the answer was memorized", or "possible gap in the basic idea". If the twist answer is wrong, Bujhi names a **possible misconception from a curated library** and offers up to three Socratic hints, then a **new twist question** for a re-test.

These are educational indicators, **not diagnoses**. Two questions cannot prove what a student understands.

## How it works

1. **Home**: one headline, **Start learning**, and a small **Try Judge Demo (English)** link. The interface language (EN / বাংলা) is always in the top bar.
   - **The Judge Demo is a 3-step walkthrough with a sample student** (no login, no API key, no AI call): (1) a familiar textbook question, what the student answered, and that it was correct; (2) the same idea in a new situation, the student's answer, that it was not correct, and how sure the student felt; (3) what Bujhi found. Two sample students can be switched on step 1 (a memorizing student and one who understood). Everything is labelled as a demo, and "Try it with your own answer" leaves the demo and uses live AI.
2. **Choose**: pick a concept and an answer language (English, Bangla, or Banglish = Bangla written with English letters). The interface language and the answer language are independent.
3. **Recall** question, then **Twist** question with the confidence slider (chosen before submitting).
4. **Result**: the verdict (icon plus words) and one plain-language sentence (for example, "answered the textbook question correctly, but struggled to apply the idea in a new situation"), a three-box strip (familiar question / new situation / confidence), then four short rows: *What went well*, *Where it broke down*, *Why Bujhi sees a possible gap* and *Key insight*, and one *Next step*. Demo results also show a "Count it out" worked example. Submitted answers and "Disagree" are collapsed.
5. **Hints and re-test**: up to three progressive hints shown one at a time (they never give the final answer), then a different twist question with a short before/after comparison.
6. **Progress**: what was understood, where there may be a gap, and what to practise next, plus a separate **Learning map** (concepts grouped by level, each showing what it builds on) and a collapsed **Details** section with the memorization gap (recall % minus twist %).

**Who decides what**

| Part | Decided by |
|---|---|
| Whether each answer is correct, a short quote as evidence, which listed misconception may apply, the explanation and hints | Gemini (`google-genai`), told to treat student text as data only |
| The **verdict** (`understood` / `memorized_maybe` / `foundation_gap`) | **Python code** (`app/verdict.py`) from the two correctness flags: recall wrong → foundation gap; recall right and twist right → understood; recall right and twist wrong → maybe memorized |
| The **confidence sentence** | **Python code** (`app/verdict.py`), in the chosen answer language |
| All questions, concepts, misconceptions, prerequisite edges | `content.json` (single source of truth) |
| Model output | Always validated and repaired by `app/diagnosis.py`; a diagnosis is never invented when validation fails |

## Architecture

```mermaid
flowchart LR
  B["Browser<br/>plain HTML, CSS, JS<br/>session state in memory only"]
  subgraph S["FastAPI server"]
    R["Routes, input validation,<br/>per-IP rate limit"]
    C["content.json<br/>questions, concepts,<br/>misconceptions"]
    V["verdict.py<br/>verdict + confidence sentence<br/>(plain Python)"]
    Q["Live-AI budget<br/>(default 30 answers in total)"]
    K["In-memory answer cache"]
    D["demo_cache.json<br/>saved examples"]
  end
  G["Gemini API<br/>(google-genai)"]
  B -->|"content, demo, usage"| R
  B -->|"diagnose, hint"| R
  R --> C
  R --> K
  R --> Q
  Q -->|"only if budget left"| G
  G -->|"validated JSON"| V
  V --> R
  R -.->|"live AI busy or limit reached"| D
```

## Run locally (Windows, PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # then open .env and paste your Gemini API key
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. Check <http://127.0.0.1:8000/health>. API docs: <http://127.0.0.1:8000/docs>.
Run the tests (no API key needed): `pip install -r requirements-dev.txt` once, then `python -m pytest`. (`requirements.txt` holds only what the app needs to run; the Docker image installs just that.)

The **Judge Demo works without an API key**: it uses saved examples from `demo_cache.json`. Typing your own answers uses live AI and needs `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`.

## The model and the live-AI limit

- `GEMINI_MODEL` defaults to `gemini-3.6-flash` in `.env.example`. The model name is never hardcoded in the code. Model names change over time, so confirm the current one in Google AI Studio. Gemini 3.6 Flash ignores a custom `temperature` (per Google's model documentation), so Bujhi does not send one for that model. Diagnoses are therefore not guaranteed to be identical on repeated runs. The verdict itself is deterministic given the two correctness flags.
- **Live-AI limit:** to control API cost, the whole server gives at most `LIVE_QUESTION_LIMIT` live Gemini answers in total (default **30**, shared by all visitors). One live diagnosis or one live hint request counts as one. Cached answers, saved examples and failed requests do not count. After the limit, Bujhi stops calling Gemini and shows clearly labelled saved examples instead (or a clear message for questions that have no saved example). The start screen shows how many live answers are left.
- **Caveat:** the counter lives in memory. It starts again from zero when the server restarts or wakes from sleep (common on free hosting). For a hard spending cap, also set a quota or budget alert on your API key in your Google account.

## Deploy

The `Dockerfile` listens on `$PORT` (default 7860) and runs as a non-root user.

```text
docker build -t bujhi .
docker run -p 7860:7860 -e GEMINI_API_KEY=your_key -e GEMINI_MODEL=gemini-3.6-flash -e LIVE_QUESTION_LIMIT=30 bujhi
```

- **Render**: create a *Web Service* from this repository using the Dockerfile and add `GEMINI_API_KEY`, `GEMINI_MODEL` and `LIVE_QUESTION_LIMIT` as environment variables. Never commit `.env`.
- **Hugging Face Spaces**: create a *Docker* Space and add the same values as Space *secrets*. Note: Spaces read their settings (`sdk: docker`, `app_port: 7860`) from a YAML block at the very top of `README.md`. This repository's README must start with the "Judges:" line, so add that YAML block to the Space's copy of the README only (the "Judges:" line then follows it).
- The image sets `TRUST_PROXY_HEADERS=true` because both platforms put a trusted proxy in front of the app. Remove it if you expose the container directly.

## Evaluation method

Tooling is real, but **there are no real evaluation results yet**.

- `eval/run_eval.py` reads `eval/labeled_answers.csv` (columns: `source, question_id, language, student_answer, human_twist_correct, human_misconception_id`), runs the **same diagnosis function the app uses**, and writes `eval/results.md`: accuracy of `twist_correct` (with 95% Wilson intervals), misconception agreement, a confusion matrix, accuracy by language and a list of disagreements.
- The 10 rows in the CSV are **illustrative examples** (`source=example`) written by the project author, including some Banglish. They are **not** real students and **not** real human labels, so they are excluded unless you pass `--include-examples` (the report then carries a warning). With no real rows, the report says so and prints no accuracy figures.
- Commands: `python eval/run_eval.py` and `python eval/run_eval.py --include-examples`. The script makes real Gemini calls and has its own cap, `--max-calls` (default: `LIVE_QUESTION_LIMIT`, normally 30); it stops when the cap is reached. It does not use the web server's counter. `eval/results.md` can contain student answers and is git-ignored.
- `pilot/pilot_questions.md` is a printable 6-question classmate pilot (3 recall + 3 twist), and `python pilot/analysis.py marks.csv` computes recall %, twist % and the Memorization Gap.

Limits of this method: one human label per row, no inter-rater agreement, small non-random samples, results change with the model and prompt, and Banglish spelling varies a lot. A small pilot is a rough indicator, not a validated measurement.

## Content review notes

`content.json` started from a supplied seed. Everything in it was kept (IDs, English question text, reference reasoning, misconception descriptions and prerequisite edges) and extended. Known inconsistencies, handled safely rather than silently changed:

- The seed had **9 questions**, not 8 (R2, T2a, T2b, R5, T5a, T5b, R6, T6a, T6b).
- **T5a and T5b list `M6` as a target, but `M6` belongs to concept C4 while both questions belong to C5.** The data is kept as supplied. The app only offers misconceptions that belong to the question's own concept, so a C5 diagnosis can never return the unrelated C4 misconception. The validator reports this as a warning.
- **R5** ("Define conditional probability") is attached to C5 (Base rates) although it defines the C3 idea. Kept as supplied; C3 has its own recall question (R3).
- Seed misconceptions had no display names; short `name` / `name_bn` values were added. Items added later are marked `"origin": "added"`.
- Every misconception now also has a one-sentence learning point, `insight` / `insight_bn` (shown as the *Key insight* on the result screen). This is new teaching text written for the redesign; a teacher should review it.
- `demo_cache.json` holds the worked "Count it out" examples shown in the demo (for T5a: 1,000 essays → 20 AI-written, 19 flagged; 980 human-written, 49 wrongly flagged; 68 flagged in total; 19 ÷ 68 ≈ 27.9%). They are saved text, not model output, and are checked against `content.json` by the tests.
- **All Bangla text is a draft** (`"bn_reviewed": false` everywhere) and needs review by a fluent speaker.
- The mathematics of the added questions was checked by hand (for example T5a: 19 / (19 + 49) ≈ 28%; T5b: 9 / (9 + 99) = 1/12) and by tests, but a teacher should still review them.
- T7a is adapted from a well-known two-hospitals sample-size problem from the judgment-and-decision-making literature.

## Honest limitations

- Two questions on one concept are a **small, noisy signal**. They cannot conclusively show understanding, memorization or a gap.
- An AI model judges the answers and can be wrong, especially with unusual wording, Bangla, and Banglish spelling variation. The "I disagree" button only records the student's view for the session; it does not change the verdict and does not prove the model was wrong.
- Misconception labels come from a small hand-written library (9 misconceptions) and cover only part of the possible errors.
- One topic, 8 concepts, 25 questions. Confidence is a single slider.
- Nothing here has been tested with real students, and the interface has not been tested with a screen reader or on a range of real devices.
- Live results use the model's own explanation, so their wording and the amount of detail vary. The plain-language headline, the strip, the confidence note and the verdict come from fixed code and text, so they always match the result. The saved demo samples are written in the third person ("the student"); live feedback speaks to the student ("you").
- The rate limiter and live-AI budget are in memory and single-process.
- The request-size guard (32 KB) checks the `Content-Length` header only. The app sends a Content-Security-Policy that allows only its own origin (the `/docs` page is exempt because it loads Swagger UI from a CDN).
- No claim of scientific validation or learning gains is made.

## AI-use disclosure

- **While building:** this project, including the code, tests, README, the draft Bangla translations, the added questions and the saved demo examples, was written with the help of an AI assistant (Claude by Anthropic) and then checked by running the automated tests. Human review of the content (especially mathematics and Bangla) is still needed.
- **At run time:** Gemini (Google) judges student answers and writes hints. The verdict, confidence sentence, validation and the live-AI limit are ordinary Python code.

## Privacy

Your answers are sent to the Gemini API to be judged. Bujhi does not store them in a student database, does not use accounts, cookies or browser storage, and never logs answer text (only error types). Session state lives only in the browser tab. **Check the data-use terms of your own Gemini API tier**: free and paid tiers can treat submitted data differently, and this project makes no claim about how Google retains or processes it.

## License

MIT, see `LICENSE`.