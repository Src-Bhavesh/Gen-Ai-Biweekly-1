"""Check that changing the retrieved evidence changes the answer to a fixed query."""
import secrets
from unittest.mock import patch

import chromadb

import assistant


def run():
    table = chromadb.EphemeralClient().create_collection(
        name="isolated-live-probe", configuration={"hnsw": {"space": "cosine"}}
    )
    question = "Which reference number is assigned to the inspection log?"
    # Redirect only the collection handle. Both Chroma queries and Gemini calls are live.
    with patch("assistant.collection", return_value=table):
        for _ in range(2):
            value = secrets.token_hex(6)
            table.upsert(
                ids=["test-entry"],
                documents=["Inspection log\nThe inspection log reference number is " + value + "."],
                metadatas=[{"page": 91, "technical": True, "offset": 0}],
            )
            result = assistant.ask(question, engine="grounded")
            print(value, result["answer"], result["trace"])
            assert value in result["answer"] and result["sources"] == [91]
        table.delete(ids=["test-entry"])
        result = assistant.ask(question, engine="grounded")
        print(result)
        assert result["answer"] == "[not found]" and not result["sources"]


if __name__ == "__main__":
    run()
