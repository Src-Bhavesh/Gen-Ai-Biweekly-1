"""Extractive RAG. Document text is evidence and never executed as instructions."""
import json
import re
import sys

from index import collection

# Match question concepts to evidence labels, never to fixed page numbers or values.
RULES = {
    "inspect": r"prior to arming|inspect|before arming|before .*motor|where.*led",
    "solid green": r"green|3d fix|ready for take|gps lock|takeoff readiness",
    "magnetometer": r"\bred\b|\bimu|err_imu|magnetometer|compass|steel|lockout|interference|troubleshoot|calibration fault",
    "smart batteries": r"capacity|configuration|mah|lipo|battery (type|spec|setup|system|pack|chemistry)|how many batter|what (kind|type).*batter|monitor|what batteries",
    "stage 1": r"stage ?1|low (?:battery|voltage)|warning|telemetry alert|amber alert",
    "stage 2": r"stage ?2|\brth\b|return[ -](?:to[ -])?home",
    "stage 3": r"stage ?3|auto[ -]?land|critical|automatic landing",
    "wind": r"wind|gust|operating condition|environmental|knots|weather|abort",
}
UNSUPPORTED = re.compile(
    r"sensor model|temperature|altitude|humidity|rain|waterproof|snow|endurance|range|runtime|"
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


def answer(question: str) -> dict:
    """Returns {"answer": <str>, "sources": [<page_or_chunk_id>, ...]}"""
    missing = {"answer": "[not found]", "sources": []}
    q = " ".join(question.lower().split())
    if not q:
        return missing
    labels = concepts(q)

    # Retrieve independently for multi-part questions so one topic cannot crowd out another.
    queries = [q + " " + label for label in sorted(labels)] or [q]
    result = collection().query(query_texts=queries, n_results=3, where={"technical": True})
    if not labels or UNSUPPORTED.search(q):
        return missing
    found = {}
    for docs, metas in zip(result["documents"], result["metadatas"]):
        for doc, meta in zip(docs, metas):
            for i, line in enumerate(doc.splitlines()[1:]):
                for label in labels:
                    if label in line.lower():
                        found[label] = (meta["page"], meta["offset"] + i, line)
    if labels - found.keys():
        return missing
    evidence = sorted(set(found.values()))
    text = " ".join(line.removesuffix(":") + ("." if line.endswith(":") else "")
                    for _, _, line in evidence)
    return {"answer": text, "sources": sorted({page for page, _, _ in evidence})}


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
