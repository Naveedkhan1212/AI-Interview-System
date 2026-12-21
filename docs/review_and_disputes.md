# Transcript review and score disputes (Phase 12)

## 1. What a candidate can review
After an interview is scored, the candidate opens **My interviews → Report and transcript**:
* overall score (out of 10) and a score per question (bar chart), plus the four criteria as a radar chart;
* a written summary, strengths, weaknesses, missing technical concepts, areas to improve and recommendations;
* the **complete transcript**: greeting, every question, every answer, follow-up questions and answers,
  and the closing message. Under each question: its score, the four criteria and the examiner's feedback;
* a **Print / save as PDF** button.
The candidate never sees the "key points of a strong answer" (they are used for scoring and for the administrator).

## 2. How a score dispute works
1. **Filing.** Under each question the candidate can press *I think this score is unfair* and give a reason
   (20 to 1000 characters). Rules: only the owner, only after scoring is finished, **once per question**,
   within **14 days** of scoring (`DISPUTE_WINDOW_DAYS` in `.env`).
2. **Review.** Administrators see the queue under *Score disputes* (with a counter in the sidebar). The review page
   shows the reason, the question, the candidate's answers, the AI's criteria, feedback and the key points.
3. **Decision.** The administrator either *accepts* (enters a new score from 0 to 10) or *rejects*, and must write an
   explanation (10 to 1000 characters) that the candidate can read.
4. **Result.** The candidate sees the status, the new score and the explanation on the report and under *Score reviews*.
   The overall interview score is recalculated with the reviewed score.

## 3. Audit trail and safeguards
* The AI's original score is **never overwritten** (`AnswerEvaluation.score`). A reviewed score is stored separately
  (`adjusted_score`); `effective_score` is the one that counts. The report shows "AI score was X; reviewed by an administrator".
* Every dispute stores the score the candidate saw (`original_score`), who decided, when, the new score and the explanation.
* **Decisions are final** and cannot be edited, so the history cannot be rewritten.
* "Evaluate again" is **blocked** for an interview that has disputes, so reviewed scores cannot be erased.
* Scoring uses temperature 0 and a fixed seed, so re-running the AI would give the same score: the review is therefore a
  **human** decision, not another AI run.
* Reasons and explanations are always shown escaped (no HTML or script can run).
