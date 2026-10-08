# 0001 · Lock MockMate as the capstone

**Date:** Week 2 · **Decided by:** team

**Context.** We needed one idea to spec and build. CONTEXT §7 carried an AI mock SWE interviewer as the lead with parked alternatives.

**Decision.** We build MockMate: a mock SWE interviewer for anyone preparing for SWE interviews — leetcode-style and OOP design rounds through a code editor plus chat. One full session ends with a single rubric report. Text chat first, speech later. Code is read-only for now (no execution); questions come from a fixed bank in the repo. Hints never reveal solutions; practice only, never a hiring decision. Company-run automated interviews are a later maybe, not now. API lives under `/api/v1`; frontend is a plain static page.

**Alternatives.** ChessCoach, ShipWatch, SprintVoice, PosterLab, ClubTreasury, WhiteboardLoop — rejected for now: weaker access to real users, or heavier scope for the same course payoff.

**Consequences.** Easier: data is our own question bank, no permissions needed. Harder: report quality is subjective, so tests assert checkable facts (schema, hints-not-solutions, error shape), never prose quality. Watch: turn latency once a real model is wired in.
