# Answer keys: hand-built compliance matrices per test RFP (team task).

One file per RFP, named after the PDF stem: `eval/answer-keys/03-enmu-roswell-rfp-02-21.json`.

```json
{"rfp": "03-enmu-roswell-rfp-02-21",
 "requirements": [
   {"id": "R01", "text": "Proposal must include a signed letter of transmittal", "mandatory": true, "source": "Section 4.1"},
   {"id": "R02", "text": "At least three references from the last three years", "mandatory": true, "source": "Section 4.5"}
 ]}
```

`mandatory: true` marks disqualification-risk items (the harness reports recall on these separately). Keep `text` short and in plain words:
the scorer matches extracted requirements to key items by shared content words (>= 50%), so list one requirement per item.
Score with `python scripts/run_eval.py score`.
