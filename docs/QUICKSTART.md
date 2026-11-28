# Basilisk quickstart (no programming needed)

Basilisk is our RFP response assistant. It reads an RFP, lists every requirement, maps them to the firm's content library, drafts the proposal, and checks the draft. A person approves every stage.

You only need the app itself. You don't need Python, git or a terminal.

## 1. Download and open it

1. Open the project on GitHub (you need to be signed in with the account Walker invited), click **Releases** on the right, and download the file for your computer:
   - Windows: `Basilisk-windows.zip`
   - Mac: `Basilisk-macos.zip`
   - Linux: `Basilisk-linux.tar.gz`
2. Unzip it, then double-click **Basilisk** (`Basilisk.exe` on Windows, `Basilisk.app` on Mac).
3. **The first time, your computer will warn you.** That's expected: the app isn't signed with a paid developer certificate.
   - **Windows** ("Windows protected your PC"): click **More info**, then **Run anyway**.
   - **Mac** ("cannot be opened" or "unidentified developer"): click **Done**, then open **System Settings → Privacy & Security**, scroll down and click **Open Anyway** next to Basilisk. On older macOS, right-click the app and choose **Open** instead.
   - **Linux**: if double-clicking doesn't start it, right-click → Properties → Permissions → tick "Allow executing file as program".

It takes a few seconds to start, and it plays a short boot sequence (turn this off under **View → Reduce motion**).

## 2. Watch the demo (no setup, no internet, no cost)

The app comes with recorded runs, so you can click through the whole pipeline with no setup.

1. **File → Replay run log…** The folder of recorded takes opens.
2. Pick one:
   - `roswell-7-cc.json`: the **"before"** take. The claim checker catches invented methodology claims and marks them `[[CHECK]]`.
   - `roswell-7-rule10-a.json`: the **"after"** take, with the fixes. No invented sentences.
   - `uapb-8-rule11-f.json`: a second RFP. The draft invents a capacity claim, and the checker catches it.
3. For each stage, press **RUN** to play the recorded result, read it, then press **APPROVE** to move on. **ESCALATE** hands a stage to a person. **BACK TO DRAFT** (on the last stage) sends the fix list back to drafting.
4. **File → Export matrix + draft…** saves an Excel tracker (requirements, verdicts, gaps) and a Word draft. In the Word file, yellow highlights mean "information not on file" and red means "a person must act" or "unsupported claim".

Nothing in replay mode touches the internet or costs anything.

## 3. Run it live on a new RFP (needs keys)

Live runs send the RFP to our Dify workspace, which calls the AI models.

1. Ask Walker for the **Dify link and the four app keys** (stages 2, 3, 4 and 6). He'll send them privately. Treat them like passwords: anyone holding them spends our free daily quota.
2. In the app: **Help → Settings (Dify link and keys)…**, paste each one, click **SAVE**. The console at the bottom says "Live mode ready" when all five are in.
3. **File → Open RFP…** (PDF, Word or text; scanned PDFs don't work), then **RUN** each stage as above.

Things to know:
- A full run takes about 3 to 5 minutes. Stage 6 pauses about a minute between parts to stay under the free tier's per-minute limit. That's normal.
- The free models have **daily limits** shared by everyone using the same keys. If a stage fails with a quota or "high demand" message, try again later or tell Walker.
- The settings are saved on your computer only (the dialog shows where), never inside the app.

## Something went wrong?

- **The app won't open:** see the warnings in step 1.3.
- **"Live mode is missing …"** in the console: replay still works. Add the keys under Help → Settings.
- **Anything else:** take a screenshot of the window, including the console at the bottom, and send it to Walker.
