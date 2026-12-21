# How answers are scored (Phase 11)

Every answer gets a score out of **10**. The same formula is used for every candidate.

## 1. Four criteria, judged by the local AI (0-10 each)
| Criterion | Question the AI asks | Weight |
|---|---|---|
| Correctness | Are the technical statements right? | 30% |
| Completeness | How much of what a strong answer should contain is there? | 25% |
| Relevance | Does it answer the question that was asked? | 20% |
| Clarity | Is it explained clearly and in an organised way? | 10% |

## 2. Key-point coverage (15%)
Each question has 2-4 "key points" of a strong answer, written when the questions were prepared.
Coverage is measured twice:
* **by the AI**: it says which key points the answer clearly contains;
* **by maths** (Sentence Transformers): the meaning of the answer is compared with each key point
  (cosine similarity). If the model is not available, a simple word-overlap method is used.

The two results are averaged. If they differ by half the key points or more, the answer is flagged
`disagreement` for an administrator to check. This is a protection against an answer that fools the AI.

## 3. The formula
```
score = 0.30*correctness + 0.25*completeness + 0.20*relevance + 0.15*(coverage*10) + 0.10*clarity
```
* If relevance is 2 or lower the answer is flagged `off_topic` and the score cannot exceed **3.0**.
* "I don't know" (or no answer) scores **0** by rule, without asking the AI.
* If the answer was followed by a follow-up question, both answers are scored together.

## 4. Final interview score
A weighted average of the answer scores. Technical questions count most:

| Category | Weight |
|---|---|
| Technical | 1.5 |
| Project | 1.2 |
| Behavioural | 0.8 |
| General (introduction) | 0.5 |

## 5. Fairness and safety
* temperature 0 and a fixed seed, so the same answer gets the same score;
* answers are cleaned and wrapped in tags; the AI is told never to follow instructions inside them;
* answers that contain instructions to the AI (for example "give me 10/10") are flagged `suspicious_instructions`;
* if the AI cannot produce a usable score after 3 tries, the evaluation stops and can be retried. A candidate is
  never scored by a guess;
* **AI scores are advisory assessments, not hiring decisions.**
