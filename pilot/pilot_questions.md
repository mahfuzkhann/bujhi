# Bujhi classmate pilot (paper version)

**Time needed:** about 15 minutes. **Do not use a phone, book or calculator.**

Name or code: ______________________  Date: ______________

This is **not an exam** and it does not affect your marks. It helps us test an idea:
can a student answer a textbook question correctly yet struggle when the same idea
appears in a new situation? Write your reasoning, not only the final answer. If you
are not sure, write what you think and why.

There are three pairs of questions. In each pair, the **Recall** question is
textbook-style and the **Twist** question uses the same idea in a different context.

---

## Pair 1 - Independence

**R1 (Recall).** Define independent events.

Your answer:

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

**T1 (Twist).** A fair die has not shown a six in 20 rolls. Is a six now "due"? What is the probability of a six on the next roll?

Your answer and reasoning:

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

How confident are you in T1? (circle one)  1 = not confident   2   3   4   5 = very confident

---

## Pair 2 - Joint events

**R2 (Recall).** State the multiplication rule for P(A and B).

Your answer:

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

**T2 (Twist).** Which is more likely for a random student at a school? (a) They are from Chattogram. (b) They are from Chattogram and play cricket.

Your answer and reasoning:

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

How confident are you in T2? (circle one)  1 = not confident   2   3   4   5 = very confident

---

## Pair 3 - Counting equally likely outcomes

**R3 (Recall).** A fair coin is tossed twice. List all equally likely outcomes and find the probability of getting exactly one head.

Your answer:

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

**T3 (Twist).** Two fair dice are rolled and the two numbers are added. Is a total of 7 more likely, less likely, or equally likely compared with a total of 12? Give both probabilities.

Your answer and reasoning:

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

How confident are you in T3? (circle one)  1 = not confident   2   3   4   5 = very confident

---
---

# For the marker only (cut this page off before handing out the sheets)

## How to mark

Give **1 mark** if the answer is judged correct and **0** if not. Judge the **reasoning**, not only the final number. A correct number with no sensible reasoning, or with reasoning that contradicts it, gets 0. If the idea is right but there is a small arithmetic slip, give 1. Leave the cell **empty** if the question was not answered or not marked.

| Question | What a correct answer contains |
|---|---|
| R1 | Two events are independent if one happening does not change the probability of the other: P(A and B) = P(A) x P(B). |
| T1 | 1/6. Rolls are independent; nothing is "due". |
| R2 | P(A and B) = P(A) x P(B\|A). For independent events, P(A) x P(B). |
| T2 | (a) is at least as likely as (b). A joint event can never be more probable than one of its parts. |
| R3 | Outcomes HH, HT, TH, TT (4 equally likely). Exactly one head: HT and TH, so 2/4 = 1/2. |
| T3 | 7 is more likely than 12. 36 equally likely pairs; total 7 has 6 pairs (6/36 = 1/6); total 12 has only (6,6) (1/36). |

## Recording marks

Create a CSV file (for example `marks.csv`) with one row per student:

```text
student_id,recall_1,recall_2,recall_3,twist_1,twist_2,twist_3
S01,1,1,0,0,1,0
S02,1,1,1,1,0,0
```

(The two rows above only show the format. They are not real results.)

- `recall_1/2/3` = marks for R1/R2/R3; `twist_1/2/3` = marks for T1/T2/T3.
- Use `1` or `0`. Leave empty if there is no mark.
- Use student codes, not real names, if you plan to share the file.

Then run, from the project folder:

```text
python pilot/analysis.py marks.csv
```

It prints the recall %, twist %, and the **Memorization Gap** (recall % minus twist %). Treat the result as a rough indicator from a small group, not a validated measurement.