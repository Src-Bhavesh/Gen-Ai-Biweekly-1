# AeroVantage X9 technical assistant

A Python RAG assistant with Gemini and persistent ChromaDB for the 50-page AeroVantage X9 Industrial Hexacopter Technical Maintenance Manual. Each answer contains excerpts from retrieved passages and one-based PDF page numbers. Unsupported requests return `{"answer": "[not found]", "sources": []}`.

![X9 question interface and source manual](application.png)

## Run locally

Use Python 3.12. Put the assigned `aerovantage_x9_drone_manual_50p.pdf` beside `assistant.py`, or copy `.env.example` to `.env` and set `X9_PDF` to its path. The PDF and database stay local. The first run downloads the embedding model (about 80 MB). The local mode needs no API key.

For Gemini, copy `.env.example` to `.env`, set `GEMINI_API_KEY` there and use `GEMINI_MODE=grounded`. Do not commit the key. By default Gemini 3.1 Flash-Lite sees the question and retrieved excerpts. The original file and vector database are never uploaded. Set `GEMINI_MODE=off` for local processing or `questions` for query expansion without sending excerpts. Restart the server after changing the environment.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python index.py
python app.py --open
```

The server binds to [127.0.0.1:8765](http://127.0.0.1:8765). Change `X9_PORT` to use another port. Stop with Ctrl+C. On macOS, after setup, double-click **Start X9.command** to reopen the application. Use **Assessment questions** to try all five queries individually. Press Enter to ask or Shift+Enter to insert a line break. The selector inside the question box switches between Gemini and local search. **Copy** includes page citations. **History** keeps the latest 20 results in the current tab and clears on reload. Reopening a result makes no API call. Each result identifies the engine. Expand **View retrieved evidence** to check chunk IDs and use a page link to open the PDF.

### Command line and Python API

```bash
python assistant.py "What does a solid green LED mean?"
python assistant.py
```

In interactive mode, submit a blank line to exit. The Python entry point also initializes the index on demand.

```python
from assistant import answer

result = answer("What battery capacity is listed?")
print(result["answer"], result["sources"])
```

## Architecture and workflow

The index is built once per PDF version. Each question searches the saved vectors, and the selected passages supply both the answer and its citations.

```mermaid
flowchart TD
    PDF["X9 manual · 50 pages"] --> Check{"Complete index for<br/>this PDF hash?"}
    Check -->|No| Parse["pypdf · extract pages<br/>and split overlapping chunks"]
    Parse --> Embed["MiniLM · embed 100 chunks"]
    Embed --> DB[("Persistent ChromaDB<br/>vectors + text + page metadata")]
    Check -->|Yes · reuse| DB

    UI["Web app · CLI · Python API"] --> Q["Question"]
    Q -->|Grounded or local| Vector["MiniLM · embed query"]
    Q -->|Expansion mode only| Rewrite["Gemini · expand question"]
    Rewrite --> Vector
    DB --> Search["Cosine search<br/>4 technical + 1 general chunk at most"]
    Vector --> Search
    Search --> Lines["Remove overlapping evidence lines"]

    Lines -->|Grounded| Gemini["Gemini · select line IDs"]
    Gemini --> Validate{"Valid response?"}
    Validate -->|No| Error["Service error · HTTP 503"]
    Validate -->|Yes| Found{"Evidence selected?"}
    Lines -->|Local or expansion mode| Local["Local text matching"]
    Local --> Found
    Found -->|Yes| Answer["Selected manual text<br/>+ cited PDF pages"]
    Found -->|No| Missing["[not found] · no sources"]

    classDef source fill:#eaf2ff,stroke:#4169bc,color:#102e64
    classDef model fill:#f1ecff,stroke:#8661cd,color:#42247b
    classDef good fill:#e3f7ef,stroke:#239574,color:#134c41
    classDef warn fill:#fff3dd,stroke:#ca8735,color:#693e0a
    class PDF,UI,DB,Search source
    class Gemini,Rewrite,Vector,Embed model
    class Answer good
    class Error,Missing warn
```

1. **Ingestion** — pypdf reads all 50 pages in order. The parser strips recurring headers, footers and audit notices. It separates numbered technical sections from generic module overviews because some module headings describe unrelated topics.
2. **Chunking** — Each chunk contains a heading and up to two consecutive paragraphs or bullet points. Adjacent chunks share one unit. This preserves complete diagnostic instructions and keeps each voltage stage intact. The supplied PDF yields 100 chunks with page, offset and section-type metadata.
3. **Embeddings** — Chroma's default ONNX all-MiniLM-L6-v2 model encodes documents and queries locally into 384-dimensional vectors.
4. **Persistence** — ChromaDB PersistentClient stores a cosine index under `.chroma/` or `X9_DB`. A PDF SHA-256 digest and schema version identify the collection. On restart the saved completion count is checked before any PDF parsing or document embedding. Keep the original PDF available for fingerprinting. A changed PDF gets a new collection.
5. **Retrieval** — ChromaDB searches the original question by cosine similarity. It returns up to four technical chunks and one general chunk so repeated overview text cannot crowd out technical evidence. It removes overlapping lines, preserving the closest matching chunk ID, page and offset.
6. **Grounded generation** — Gemini receives numbered evidence lines and selects a minimal answer as a JSON array of IDs. Python validates the IDs, assembles the selected passages in document order, and derives page citations from their metadata. Free-form model text never enters an answer. An empty selection returns exactly `[not found]` with no sources. A timeout, service error or invalid model response raises ModelUnavailable (HTTP 503) in grounded mode. There is no automatic local retry. The required `answer(question: str) -> dict` returns only `answer` and `sources`. Use `ask(question)` for evidence and engine details.
7. **Limits** — Gemini may select an irrelevant passage even with constrained output. Local-only search uses lexical overlap and vector distance for technical passages. It is less reliable on paraphrases. When no key is configured the application starts in local mode. Generic headings alone cannot establish a specification. Unrecognized wording may yield `[not found]`, and ambiguous questions can return a related passage. Check the cited page for context. A different manual layout requires reviewing the parser and evidence rules.

## Verify the live pipeline

Start the app with Gemini enabled. In another terminal, activate the environment and run `python verify_live.py`. This sends nine fresh questions to the running HTTP endpoint and uses the configured Gemini API. It checks distinct response IDs, token usage, model identity, evidence against stored ChromaDB documents, and page citations. The browser evidence panel also shows retrieval count, model version and tokens.

The live run passed seven supported questions and two missing facts. These covered pre-arming inspection, battery monitoring, the first warning, wind gusts, critical landing, a steady green light, record archival, recharge time and airframe torque. The last two returned `[not found]`. Expected answers live in evaluation scripts. The web server loads only question text from `questions.json`.

Run `python verify_dynamic.py` for three additional live Gemini requests using an isolated in-memory Chroma collection. A fixed question must return each of two newly generated reference numbers in turn, then abstain once the record is deleted. The manual database stays unchanged.

## Assessment

Run `python assessment.py` to print the results and generate `report.html`. Run `python -m unittest -v` for the assessment, additional technical queries, abstention tests and index reuse check. Expected answers below were derived from the supplied PDF. All five live Gemini responses matched the expected facts and page lists. Unit tests use local retrieval and mock the Gemini responses to avoid API usage.

1. What does the diagnostic LED pattern of three rapid red flashes followed by two solid amber flashes indicate on the X9 flight controller?
2. Can the AeroVantage X9 be used for underwater sonar mapping at a depth of 50 metres?
3. At what minimum per-cell voltage, in volts, does the X9 trigger a forced emergency Return-to-Home (RTH) landing?
4. What is the maximum sustained wind speed at which the X9 is certified to operate safely?
5. Who is the current Chief Executive Officer of DJI Innovations?

| Question | Expected from manual | Actual generated answer | Source |
| --- | --- | --- | --- |
| Q1 | Primary IMU Magnetometer Calibration Fault, Compass Interference Lockout, ERR_IMU_MAG_07 | 3 Rapid Red Flashes followed by 2 Solid Amber Flashes: Indicates a Primary IMU Magnetometer Calibration Fault and Compass Interference Lockout (Error Code ERR_IMU_MAG_07). Do not arm motors; relocate the aircraft at least 15 meters away from steel structures and run 6-axis compass calibration. | Page 12 |
| Q2 | [not found] | [not found] | — |
| Q3 | 3.45 Volts per cell | Stage 2 Forced Emergency Return-to-Home (RTH): Triggered automatically when any cell drops to a minimum threshold of 3.45 Volts per cell. | Page 29 |
| Q4 | 38 knots, 70 km/h, 19.5 m/s | The AeroVantage X9 is certified for safe industrial flight operations in maximum sustained wind speeds of 38 knots (equivalent to 70 km/h or 19.5 m/s). Operations must be aborted immediately if wind gusts exceed this certified limit. | Page 44 |
| Q5 | [not found] | [not found] | — |

Q3 asks for the forced return threshold. The manual separately lists critical auto-land as stage 3 on page 29. For Q2 and Q5 the manual provides no supporting evidence.

### Execution screenshot

![Five assessment questions, generated answers and source pages](assessment.png)
