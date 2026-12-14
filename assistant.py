"""Extractive RAG. Document text is evidence and never executed as instructions."""
import json
import gemini
import re
import sys

from index import collection


def retrieve(query):
    """Search both section types so repeated generic text cannot crowd out technical passages."""
    table = collection()
    candidates = {}
    hits = {}
    for technical, k in [(True, 4), (False, 1)]:
        result = table.query(query_texts=[query], n_results=k, where={"technical": technical})
        for cid, doc, meta, distance in zip(*(result[field][0] for field in
                                               ("ids", "documents", "metadatas", "distances"))):
            hits[cid] = round(distance, 5)
            title, *lines = doc.splitlines()
            for i, line in enumerate(lines):
                key = (meta["page"], meta["offset"] + i)
                if key not in candidates or distance < candidates[key]["distance"]:
                    candidates[key] = dict(page=key[0], offset=key[1], text=line,
                                           technical=technical, title=title, chunk=cid, distance=distance)
    return sorted(candidates.values(), key=lambda item: item["distance"]), hits


def local_selection(q, candidates):
    """Conservative lexical search for explicitly selected offline mode."""
    stop = set("a an the of on is are for what when why if does did how can i do to it "
               "mean listed at in from as this that and with which who where about minimum maximum".split())

    def words(text):
        return {re.sub(r"ies$", "y", word).rstrip("s") for word in re.findall(r"[a-z0-9_]+(?:\.\d+)?", text.lower())
                if word not in stop}

    terms = words(q)
    if not terms:
        return []
    ranked = []
    for c in candidates:
        if not c["technical"]:
            continue
        content = words(c["text"])
        overlap = terms & content
        context = terms & words(c["title"])
        coverage = len(overlap | context) / len(terms)
        if any("_" in word and word not in content for word in terms):
            continue
        identifier = any("_" in word for word in overlap)
        # A short measurement query may name a quantity represented only by units.
        numeric_match = (context and coverage >= 0.5 and c["distance"] < 0.60 and
                         re.search(r"\d[\d,.]*\s+[a-zA-Z]{2,}", c["text"]))
        if (coverage >= 0.65 or identifier or numeric_match) and overlap:
            ranked.append((coverage + len(overlap) / len(terms), -c["distance"], c))
    return [max(ranked, key=lambda x: x[:2])[2]] if ranked else []


class ModelUnavailable(RuntimeError):
    """A service error is different from missing evidence."""


def ask(question: str, *, engine=None):
    """Detailed response for the UI and live integration checks."""
    q = " ".join(question.split())
    mode = engine or gemini.mode()
    trace = {}
    missing = {"answer": "[not found]", "sources": [], "evidence": [], "trace": trace}
    if not q:
        return {**missing, "engine": "No question"}
    query = q
    errors = (OSError, ValueError, KeyError, IndexError, TypeError)
    if mode == "questions":
        try:
            query += " " + gemini.expand(q)
        except errors as exc:
            raise ModelUnavailable("Gemini query expansion failed") from exc
    candidates, trace["chunks"] = retrieve(query)
    if mode == "grounded":
        name = "Gemini + ChromaDB"
        try:
            ids = gemini.select(q, [c["title"] + " | " + c["text"] for c in candidates], trace)
        except errors as exc:
            raise ModelUnavailable("Gemini request failed. Check the key, quota and connection.") from exc
        trace["selected"] = ids
        chosen = [candidates[i] for i in ids]
    else:
        name = "Gemini query + local" if mode == "questions" else "Local"
        chosen = local_selection(q, candidates)
    if not chosen:
        return {**missing, "engine": name}
    chosen.sort(key=lambda c: (c["page"], c["offset"]))
    text = " ".join(c["text"].removesuffix(":") + ("." if c["text"].endswith(":") else "")
                    for c in chosen)
    return {"answer": text, "sources": sorted({c["page"] for c in chosen}),
            "evidence": chosen, "engine": name, "trace": trace}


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
