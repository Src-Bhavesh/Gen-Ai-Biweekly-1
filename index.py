"""Local, content-addressed vector index for the X9 PDF."""
import hashlib
import os
import re
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings
from dotenv import load_dotenv
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
PDF = ROOT / os.getenv("X9_PDF", "aerovantage_x9_drone_manual_50p.pdf")
DB = ROOT / os.getenv("X9_DB", ".chroma")


def chunks(path):
    for page, sheet in enumerate(PdfReader(path).pages, 1):
        raw = sheet.extract_text()
        body = re.split(r"={10,}\s*", raw)[-1]
        body = re.split(r"\n\s*(?:Operational Compliance Note|Page \d+ of)", body)[0]
        technical = body.startswith("SECTION ")
        if technical:
            title, text = body.split("\n", 1)
            units = re.split(r"\n- ", text)
        else:
            title = "Module " + str(page)
            units = re.split(r"\n(?=\d+\. )", body)
        units = [" ".join(u.split()) for u in units if u.strip()]
        if not units:
            raise ValueError(f"No text on page {page}")
        # Adjacent two-unit windows share one intact paragraph or list item.
        for i in range(max(1, len(units) - 1)):
            yield (f"p{page:02}-c{i+1}", "\n".join([title, *units[i:i+2]]),
                   {"page": page, "technical": technical, "offset": i})


@lru_cache(maxsize=1)
def collection():
    digest = hashlib.sha256(PDF.read_bytes()).hexdigest()
    client = chromadb.PersistentClient(path=str(DB), settings=Settings(anonymized_telemetry=False))
    table = client.get_or_create_collection(
        name="x9-minilm-v1-" + digest,
        configuration={"hnsw": {"space": "cosine"}},
    )
    expected = (table.metadata or {}).get("complete")
    if expected and table.count() == expected:
        return table
    ids, docs, metadata = zip(*chunks(PDF))
    # Chroma's default local ONNX embedding function handles both add and query.
    table.upsert(ids=list(ids), documents=list(docs), metadatas=list(metadata))
    table.modify(metadata={"complete": len(ids)})
    return table


if __name__ == "__main__":
    print(f"{collection().count()} chunks ready in {DB}")
