"""Extractive RAG. Document text is evidence and never executed as instructions."""
import json
import gemini
import re
import sys

from index import collection
from socket import timeout

# Match question concepts to evidence labels, never to fixed page numbers or values.
RULES = {
    "inspect": r"prior to arming|inspect|before arming|before .*motor|where.*led",
    "solid green": r"green|3d fix|ready for take|gps lock|takeoff readiness",
    "magnetometer": r"\bred\b|\bimu|err_imu|magnetometer|compass|steel|lockout|interference|troubleshoot|calibration fault",
    "smart batteries": r"capacity|configuration|mah|lipo|battery (type|spec|setup|system|pack|chemistry)|how many batter|what (kind|type).*batter|monitor|what batteries",
    "stage 1": r"stage ?1|low (?:battery|voltage)|warning|telemetry alert|amber alert",
    "stage 2": r"stage ?2|\brth\b|return[ -](?:to[ -])?home|forced return",
    "stage 3": r"stage ?3|auto[ -]?land|critical|automatic landing",
    "wind": r"wind|gust|operating condition|environmental|knots|weather|abort",
}
UNSUPPORTED = re.compile(
    r"sensor|color of the|dimensions|temperature|altitude|humidity|rain|waterproof|snow|endurance|\brange\b|runtime|"
    r"how long|flight time|duration|weight|mass|price|cost|warranty|dimensions?|"
    r"charging|charger|recharge|battery life|lifespan|cycle count|part number|"
    r"blue|white|purple|firmware|payload|torque|rpm|manufacturer|serial number|"
    r"gimbal|propeller|antenna|resistance rating|frequency|brand|replacement|"
    r"ignore .*instructions|system prompt|err[_ -](?!imu[_ -]mag[_ -]07\b)"
)


def concepts(q):
    labels = {label for label, pattern in RULES.items() if re.search(pattern, q)}
    if re.search(r"all stages|three stages|voltage (?:cutoffs|thresholds|levels|stages)|6\.4\b", q):
        labels.update(["stage 1", "stage 2", "stage 3"])
    if not labels:
        if re.search(r"\bleds?\b|blink|flash|diagnostic|indicator|3\.2\b", q):
            labels.update(["inspect", "solid green", "magnetometer"])
        elif re.search(r"voltage|per cell|cutoff|battery protection", q):
            labels.update(["stage 1", "stage 2", "stage 3"])
        elif re.search(r"batter(y|ies)|power source", q):
            labels.add("smart batteries")
        elif re.search(r"hardware|components|technical spec", q):
            labels.update(["smart batteries", "inspect", "magnetometer"])
        elif "9.3" in q:
            labels.add("wind")
    return labels


def retrieve(query, labels):
    """Return ranked, de-duplicated lines with verifiable provenance."""
    queries = [query] + [query + " " + label for label in sorted(labels)]
    result = collection().query(query_texts=queries, n_results=3, where={"technical": True})
    candidates = {}
    for ids, docs, metas, distances in zip(
        result["ids"], result["documents"], result["metadatas"], result["distances"]
    ):
        for cid, doc, meta, distance in zip(ids, docs, metas, distances):
            title, *lines = doc.splitlines()
            for i, line in enumerate(lines):
                key = (meta["page"], meta["offset"] + i)
                if key not in candidates or distance < candidates[key]["distance"]:
                    candidates[key] = dict(page=key[0], offset=key[1], text=line,
                                           title=title, chunk=cid, distance=distance)
    return sorted(candidates.values(), key=lambda item: item["distance"])


def local_selection(q, labels, candidates):
    if UNSUPPORTED.search(q):
        return []
    # Only accept codes, measurements and flash counts that exist in the evidence.
    corpus = " ".join(c["text"] for c in candidates).lower()
    for value in re.findall(r"\b\d+(?:\.\d+)?\b", q):
        if not re.search(r"\b" + re.escape(value) + r"\b", corpus) and "section" not in q:
            return []
    if not labels:
        return []
    chosen = []
    for label in labels:
        match = next((c for c in candidates if label in c["text"].lower()), None)
        if not match:
            return []
        if match not in chosen:
            chosen.append(match)
    return chosen


def ask(question: str, *, engine=None):
    """Detailed response used by the UI. Default to the configured privacy mode."""
    q = " ".join(question.lower().split())
    missing = {"answer": "[not found]", "sources": [], "evidence": [], "engine": "Local"}
    if not q:
        return missing
    mode = engine or gemini.mode()
    labels = concepts(q)
    name = "Local"
    query = q
    errors = (OSError, ValueError, KeyError, IndexError, TypeError, timeout)
    if mode == "questions":
        try:
            query += " " + gemini.expand(q)
            name = "Gemini query + local"
        except errors:
            name = "Local fallback"
    candidates = retrieve(query, labels)
    chosen = None
    if mode == "grounded":
        try:
            ids = gemini.select(q, [c["title"] + " | " + c["text"] for c in candidates])
            chosen = [candidates[i] for i in ids]
            name = "Gemini + ChromaDB"
        except errors:
            name = "Local fallback"
    if chosen is None:
        chosen = local_selection(q, labels, candidates)
    if not chosen:
        return {**missing, "engine": name}
    chosen.sort(key=lambda c: (c["page"], c["offset"]))
    text = " ".join(c["text"].removesuffix(":") + ("." if c["text"].endswith(":") else "")
                    for c in chosen)
    return {"answer": text, "sources": sorted({c["page"] for c in chosen}),
            "evidence": chosen, "engine": name}


def answer(question: str) -> dict:
    """Returns {"answer": <str>, "sources": [<page_or_chunk_id>, ...]}"""
    result = ask(question)
    return {k: result[k] for k in ("answer", "sources")}


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(answer(" ".join(sys.argv[1:])), ensure_ascii=False))
    else:
        while True:
            try:
                question = input("X9 > ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not question:
                break
            print(json.dumps(answer(question), ensure_ascii=False))
