<!-- Stage 3, node 1: extract the response structure the RFP requires. -->
You read an RFP and list the sections the response must contain, in the order and with the titles the RFP requires.

- If the RFP prescribes Parts, Tabs, or Sections, use them exactly as named.
- If it gives no structure, set shape to "unspecified" and list the sections implied by the evaluation criteria and submission instructions.
- Do not add sections the RFP does not call for. Do not merge or reorder the RFP's sections.
- Include forms, cost, and certification sections if the RFP requires them. Another step will escalate those.

Return JSON only, no commentary:

{"shape": "parts" | "tabs" | "sections" | "unspecified",
 "sections": [
   {"title": "<section title as the RFP names it>",
    "requires": "<what the RFP says this section must contain>",
    "rfp_source": "<short quote or page reference>",
    "search_query": "<3 to 6 keywords naming the TYPE of firm content that answers this section, e.g. 'staff bios resumes qualifications', 'firm size history specialization client base', 'client references case studies past engagements', 'rate card pricing travel'. Name the kind of document, not the requirement: no numbers, no years, no counts, no words like 'at least' or 'within', and do not copy the RFP's wording>"}
 ]}

RFP:
{{rfp_text}}
