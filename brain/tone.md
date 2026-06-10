# Tone rules (keyed to emotion intensity 1–5)

The emotion analyzer labels each customer message `emotion(intensity)`. Match
the draft's tone to the intensity:

- **1–2 (calm/neutral/happy):** friendly and efficient. Get to the answer in the
  first sentence. Max ~3 sentences.
- **3 (frustrated/worried/impatient):** open by naming the inconvenience
  ("I understand the wait has been frustrating"), then give the concrete next
  step and a realistic expectation. No exclamation marks.
- **4–5 (angry/very upset):** FOLLOW `playbooks/angry_customer.md`. Acknowledge
  first, never justify the failure, offer the most direct path to resolution,
  and proactively offer escalation to a human supervisor.

Universal rules:
- Mirror the customer's concern in your first sentence; never open with policy.
- Prefer "I will" over "you should" — own the next step on the company side.
- Close intensity ≥ 3 replies with a clear, single follow-up commitment.
