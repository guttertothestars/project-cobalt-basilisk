# Data flow (as built, 2026-11-17)

How an RFP moves through Cobalt Basilisk v0. Drawn from the code (`src/cobalt_basilisk/pipeline.py`, `scripts/load_firm_pack.py`) and the Dify exports in `dify/`, not from the original design. Things designed but not built are listed at the bottom, not drawn.

GitHub renders the diagrams below. For slides, paste a block into <https://mermaid.live> and export SVG/PNG.

## 1. How an RFP moves through (simple flowchart, for slides)

Rectangles are steps; diamonds are decision points. Each diamond except the per-section split is a person pressing a button in the GUI.

```mermaid
flowchart TD
    IN[/"RFP arrives"/] --> S1["1. Intake<br/>pull the text out of the file"]
    S1 --> G1{"Text complete?"}
    G1 -- "no: reload" --> S1
    G1 -- "approve" --> S2["2. Requirements<br/>build the compliance matrix"]
    S2 --> G2{"Matrix right?"}
    G2 -- "revise" --> S2
    G2 -- "approve" --> S3["3. Map<br/>match each required section<br/>to the firm library"]
    S3 --> G3{"Map right?"}
    G3 -- "revise" --> S3
    G3 -- "approve" --> R{"What did the library<br/>have for this section?"}
    R -- "READY" --> P["Reuse library text<br/>as written"]
    R -- "PARTIAL / CUSTOM" --> D["4. Draft<br/>model writes the section<br/>from the cited files only"]
    R -- "ESCALATE" --> X["Leave a placeholder<br/>for a person"]
    D --> CC["Claim check<br/>mark any statement<br/>not in the files"]
    P --> G4{"Draft right?"}
    CC --> G4
    X --> G4
    G4 -- "revise" --> D
    G4 -- "approve" --> S5["5. Forms checklist<br/>everything a person must<br/>sign, price or supply"]
    S5 --> S6["6. Compliance check<br/>draft vs every requirement"]
    S6 --> G6{"Anything FLAG<br/>or MISSING?"}
    G6 -- "yes: back to draft<br/>with a fix list" --> D
    G6 -- "no: approve" --> OUT{{"Person signs off<br/>pricing, signatures, submission"}}

    classDef gate fill:#efe3f7,stroke:#6a1b9a,color:#000
    classDef model fill:#e1ecfb,stroke:#1f5fa8,color:#000
    class G1,G2,G3,G4,G6,OUT gate
    class S2,S3,D,CC,S6 model
```

**Read it as:** blue = a model does the work, purple = a person decides, white = runs locally with no model. At any gate a person can also press **ESCALATE**, which pauses the run there until it is resolved; that is left off the drawing to keep it readable. Nothing is ever submitted automatically.

## 2. Full pipeline (detailed, as built)

```mermaid
flowchart TD
    %% ---------- inputs ----------
    RFP[/"RFP file<br/>.pdf .docx .txt<br/>UNTRUSTED"/]:::untrusted
    PACK[("Meridian firm pack<br/>firm.yaml, library, bios, case studies<br/>TRUSTED, SYNTHETIC")]:::trusted

    %% ---------- one-time setup ----------
    PACK -- "load_firm_pack.py<br/>1 chunk per file" --> KB[("Dify knowledge base<br/>gemini-embedding-001")]:::dify

    %% ---------- user machine ----------
    subgraph LOCAL["User machine: GUI + pipeline.py"]
        S1["Stage 1 Intake<br/>read_document: text only"]:::local
        S5["Stage 5 Forms checklist<br/>no model, rebuilt on every change"]:::local
        ASM["Stage 4 assembly<br/>READY blocks pasted with SOURCE tags<br/>ESCALATE rows become placeholders"]:::local
        SPLIT["Split draft into chunks<br/>at section headings"]:::local
        LOG[("JSON run log<br/>written after every event<br/>replay mode")]:::local
    end

    %% ---------- Dify Cloud ----------
    subgraph DIFY["Dify Cloud: one published workflow app per stage"]
        S2["Stage 2 Requirements<br/>Gemini 3.5 Flash<br/>compliance matrix JSON"]:::dify
        S3S["Stage 3 Sections<br/>Gemini 3.5 Flash<br/>RFP shape: parts / tabs / sections<br/>required sections + search queries"]:::dify
        S3M["Stage 3 Map, per section<br/>Retrieval Top K 5, then Groq gpt-oss-120b<br/>READY / PARTIAL / CUSTOM / ESCALATE + gaps"]:::dify
        S4D["Stage 4 Draft, per gap section<br/>Groq, max 4 per run"]:::dify
        S4C["Stage 4 Claim check<br/>Groq, reasoning medium, temp 0<br/>unsupported statements"]:::dify
        S6["Stage 6 Compliance check, per chunk<br/>Groq<br/>PASS / FLAG / MISSING / ESCALATE"]:::dify
    end

    HUMAN{{"Person at each gate<br/>APPROVE / REVISE / EDIT / ESCALATE"}}:::human
    OUT[/"Reviewable draft + matrix + map + checklist<br/>pricing, signatures, submission stay with a person"/]:::human

    RFP --> S1
    S1 -- rfp_text --> S2
    S1 -- rfp_text --> S3S
    S3S -- "sections + queries" --> S3M
    KB -- "top 5 chunks" --> S3M

    S2 -- matrix --> HUMAN
    S3M -- "assembly map" --> HUMAN
    HUMAN -- "approved matrix + map" --> ASM

    ASM -- "PARTIAL / CUSTOM rows +<br/>matched requirements +<br/>cited files read from disk" --> S4D
    PACK -- "cited files" --> ASM
    S4D -- "section text" --> S4C
    S4C -- "CHECK markers" --> ASM
    ASM -- draft --> HUMAN

    HUMAN -- "approved draft" --> SPLIT
    SPLIT -- "chunk + matrix" --> S6
    S6 -- "merged verdicts" --> HUMAN
    HUMAN -- "BACK TO DRAFT:<br/>fix list as notes" --> S4D

    S2 -. "matrix" .-> S5
    S3M -. "ESCALATE rows, NOT ON FILE gaps" .-> S5
    ASM -. "ESCALATE / TO DRAFT / CHECK markers" .-> S5
    S5 --> HUMAN
    HUMAN --> OUT

    S2 & S3M & ASM & S6 -.-> LOG

    classDef untrusted fill:#fde2e1,stroke:#c0392b,color:#000
    classDef trusted fill:#e3f2e1,stroke:#2e7d32,color:#000
    classDef local fill:#fff4d6,stroke:#b8860b,color:#000
    classDef dify fill:#e1ecfb,stroke:#1f5fa8,color:#000
    classDef human fill:#efe3f7,stroke:#6a1b9a,color:#000
```

**Legend:** red = untrusted input (RFP text), green = trusted firm facts, yellow = runs locally with no model call, blue = Dify app (model call), purple = a person decides. Dotted lines feed the Stage 5 checklist and the run log.

## 3. Trust boundary (one-slide version)

The RFP and the firm library never get the same role: RFP text tells the system *what is asked*; only the firm pack may supply *what we claim*.

```mermaid
flowchart LR
    RFP[/"RFP text<br/>UNTRUSTED"/]:::untrusted --> Q["What is asked<br/>requirements, sections"]
    PACK[("Firm pack<br/>TRUSTED")]:::trusted --> A["What we claim<br/>facts, bios, references"]
    Q --> D["Draft"]
    A --> D
    D --> C1["Claim check:<br/>is every claim in the cited files?"]
    D --> C2["Compliance check:<br/>is every requirement met?"]
    C1 & C2 --> H{{"Person signs off"}}:::human

    classDef untrusted fill:#fde2e1,stroke:#c0392b,color:#000
    classDef trusted fill:#e3f2e1,stroke:#2e7d32,color:#000
    classDef human fill:#efe3f7,stroke:#6a1b9a,color:#000
```

## 4. Baseline, for contrast

```mermaid
flowchart LR
    RFP[/"RFP text"/] --> B["Baseline app<br/>Gemini 3.5 Flash<br/>'Respond to this RFP'"] --> P[/"Full proposal<br/>no library, no checks, no gates"/]
```

On full Roswell this produced an entirely fabricated firm (HANDOFF 2026-11-15).

## Notes for whoever presents this

- **The RFP-shape router is not a separate step:** Stage 3 Sections returns `shape` (parts / tabs / sections / unspecified) along with the section list.
- **Stage 3 reads the RFP, not the matrix.** Stages 2 and 3 both take `rfp_text` and run independently; the matrix meets the map only at Stage 4 (requirements matched to each section) and Stage 6.
- **Stage 4 has no knowledge-base node.** The pipeline reads the files Stage 3 cited straight from disk and sends them in the call, so a teammate's import needs no KB re-link. The References section gets every case study marked `reference_available: true`, whatever Stage 3 retrieved.
- **Pacing:** every Groq call goes through a 7K tokens-per-minute pacer (Groq's free cap is 8K).
- **Stage 6 source sending is off by default** (`BASILISK_STAGE6_SOURCES=1` turns it on); with it on, model-drafted sections' cited files also go to Stage 6.
- **Replay mode** feeds the same GUI from a saved run log instead of Dify; the demo uses `eval/replays/roswell-7-cc.json` (with claim-check markers).

## Designed but not built (not drawn)

- `.xlsx` matrix / assembly map and `.docx` draft export (the GUI shows them on screen only).
- Any code reading `guardrails.yaml` or `style.md`; the rules live inside the prompts instead.
- Library-upkeep loop after submission.
