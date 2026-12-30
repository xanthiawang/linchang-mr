# Making a rule faster: plan written before the runs (2026-12-28)

Question. How long does the player wait after saying a rule, and which change shortens it without making more rules wrong?

Unit: one sentence sent through `rules.plan_rule` on this Mac (M5 Max, 48 GB), typed text, no speech recognition.
Outcomes: (1) wall time in ms from sentence to checked rule; (2) PASS, OFFER or FAIL as `mock_rules.outcome` defines them.

| Arm | First pass | Second pass |
|---|---|---|
| A baseline | version of 2026-12-25 | writes a reason, then two booleans |
| B short check | same as A | two booleans only |
| C short check, short answer | no rule name, shorter field names | two booleans only |
| D fixed forms first | sentences that fit a fixed form skip the model; the rest go through the better of B and C, or A when neither is adopted | as in that arm |

Only the named part differs between neighbouring arms. Held fixed: model qwen3:14b, temperature 0, seed 17, num_ctx 8192, manifest,
model library, surfaces, check_rule, no rule cache. Every arm runs every sentence. Order: sentences shuffled with seed 20261228, arms rotated
within each sentence, all in one session with nothing else using the GPU. Two unscored warm-up calls per arm.
What is read back from Ollama per call: prompt tokens, output tokens, and their times.

Sentences. Set 1: the 58 of 2026-12-25 (dev, heldout, heldout2, heldout3); the prompts were tuned on part of them, so they only show that nothing got worse.
Set 2, `fresh`: written by another model (Codex, gpt-6.1-sol) from the game description alone, labelled before any run, not changed afterwards.
The accuracy claim rests on `fresh`.

Hypotheses. B saves about 0.7 s per rule. C saves a further 0.3 to 0.5 s. D answers more than half of the plain rules in under 20 ms.
Decision rule. An arm is adopted only if it has no more FAIL than A on both sets. FAIL counts a wrong rule applied without asking.

Outcome of the first run (A, B, C on `fresh`, 30 sentences, code a8ceaccfc5): A 2 FAIL, B 3 FAIL, C 5 FAIL. By the decision rule
neither B nor C is adopted, although B is 0.65 s faster. Arm D is therefore run with the second pass of A.

Not controlled: speech recognition time, other apps on the Mac, one small manifest, one speaker style per writer.

Outcome of arm D (fixed forms, then the baseline), run beside A in the same session, code 20e0927b67.

| Sentences | Arm | Right | Offered first | Wrong | Median time of a rule | 90% under | Read by fixed forms |
|---|---|---|---|---|---|---|---|
| fresh, 30 | A | 26 | 2 | 2 | 3169 ms | 3802 ms | 0 of 22 |
| fresh, 30 | D | 30 | 0 | 0 | 1 ms | 2946 ms | 17 of 22 |
| old, 58 | A | 54 | 4 | 0 | 3595 ms | 4370 ms | 0 of 40 |
| old, 58 | D | 56 | 2 | 0 | 1 ms | 3501 ms | 29 of 40 |

Decision: D is adopted. It has no more FAIL than A on either set. The fixed forms were finished before `fresh` was run through them
and were not changed between the two runs. Each sentence was run once per arm. The 16 rule sentences that no fixed form reads
still take about three seconds. Raw records: local/rule_latency_*.json.

Changes made after these runs, checked by the regression sets and not by a new comparison: a sentence that breaks off before it names a thing is refused,
a thing the player did not name is offered instead of added, and a sentence that opens with an unknown moment is refused instead of being carried out at once.
