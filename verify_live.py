"""Exercise the real /ask endpoint and independently verify its ChromaDB evidence."""
import json
from urllib.request import Request, urlopen

import os
from index import collection

CASES = [
    ("What must technicians inspect prior to arming the motors?", "rear status LED", 12),
    ("How is the smart battery monitored?", "individual cell level", 29),
    ("What alert accompanies the first low-voltage warning?", "amber telemetry alert", 29),
    ("What should happen if a gust exceeds the certified limit?", "aborted immediately", 44),
    ("What per-cell threshold triggers the last landing stage?", "3.30 Volts", 29),
    ("What does a steady green light communicate?", "3D Fix", 12),
    ("Where are routine records archived at the end of an operational cycle?", "central repository", None),
    ("How many minutes does it take to recharge the smart batteries?", "[not found]", None),
    ("What is the specified torque in Nm for the carbon-fiber frame?", "[not found]", None),
]


def run(cases=CASES):
    url = "http://127.0.0.1:" + os.getenv("X9_PORT", "8765") + "/ask"
    seen = set()
    db = collection()
    for question, expected, page in cases:
        request = Request(url, data=json.dumps({"question": question}).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=40) as response:
            result = json.load(response)
        trace = result["trace"]
        print(question, result["answer"], result["sources"], trace, sep="\n", flush=True)
        assert result["engine"] == "Gemini + ChromaDB"
        assert trace["model"] and trace["tokens"] > 0 and trace["response_id"]
        assert trace["response_id"] not in seen
        seen.add(trace["response_id"])
        assert trace["chunks"]
        assert len(trace["selected"]) == len(result["evidence"])
        for line in result["evidence"]:
            assert line["chunk"] in trace["chunks"]
            source = db.get(ids=[line["chunk"]])
            assert line["text"] in source["documents"][0].splitlines()
            assert line["page"] == source["metadatas"][0]["page"]
        assert result["sources"] == sorted({line["page"] for line in result["evidence"]})
        if expected == "[not found]":
            assert result["answer"] == expected and not result["sources"]
        else:
            assert expected in result["answer"] and result["sources"]
            if page:
                assert result["sources"] == [page]
    print(f"Passed {len(seen)} live questions")


if __name__ == "__main__":
    run()
