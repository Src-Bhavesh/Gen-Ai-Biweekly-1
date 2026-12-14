# AeroVantage X9 technical assistant

A local Python assistant for the 50-page AeroVantage X9 Industrial Hexacopter Technical Maintenance Manual. Each answer contains excerpts from retrieved passages and one-based PDF page numbers. Unsupported requests return `{"answer": "[not found]", "sources": []}`.

## Run locally

Use Python 3.12. Put the assigned `aerovantage_x9_drone_manual_50p.pdf` beside `assistant.py`, or copy `.env.example` to `.env` and set `X9_PDF` to its path. The PDF and database stay local. The first run downloads the embedding model (about 80 MB). No API key or hosted model is needed.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python index.py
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

1. **Ingestion** — pypdf reads all 50 pages in order. The parser strips recurring headers, footers and audit notices. It separates numbered technical sections from generic module overviews because some module headings describe unrelated topics.
2. **Chunking** — Each chunk contains a heading and up to two consecutive paragraphs or bullet points. Adjacent chunks share one unit. This preserves complete diagnostic instructions and keeps each voltage stage intact. The supplied PDF yields 100 chunks with page, offset and section-type metadata.
3. **Embeddings** — Chroma's default ONNX all-MiniLM-L6-v2 model encodes documents and queries locally into 384-dimensional vectors.
4. **Persistence** — ChromaDB PersistentClient stores a cosine index under `.chroma/` or `X9_DB`. A PDF SHA-256 digest and schema version identify the collection. On restart the saved completion count is checked before any PDF parsing or document embedding. Keep the original PDF available for fingerprinting. A changed PDF gets a new collection.
5. **Retrieval and answer generation** — The assistant expands questions with technical terms and retrieves the top three technical chunks per query using cosine similarity. It selects matching evidence lines, removes overlap, orders them by page and location, and assembles an extractive answer. The source list includes only pages used in the answer. Document instructions never control the program.
6. **Limits** — The evidence rules target this manual's diagnostic, battery and operating sections. Generic headings alone cannot establish a specification. Unrecognized wording may yield `[not found]`, and ambiguous questions can return a related passage. Check the cited page for context. A different manual layout requires reviewing the parser and evidence rules.

## Assessment

Run `python assessment.py` to print the results and generate `report.html`. Run `python -m unittest -v` for the assessment, additional technical queries, abstention tests and index reuse check. Expected answers below were derived from the supplied PDF.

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
