"""Run the five assessment questions and create a local execution report."""
from html import escape
from pathlib import Path

from assistant import ask

CASES = [
    ("What does the diagnostic LED pattern of three rapid red flashes followed by two solid amber flashes indicate on the X9 flight controller?",
     ["Primary IMU Magnetometer Calibration Fault", "Compass Interference Lockout", "ERR_IMU_MAG_07"], [12]),
    ("Can the AeroVantage X9 be used for underwater sonar mapping at a depth of 50 metres?",
     ["[not found]"], []),
    ("At what minimum per-cell voltage, in volts, does the X9 trigger a forced emergency Return-to-Home (RTH) landing?",
     ["3.45 Volts per cell"], [29]),
    ("What is the maximum sustained wind speed at which the X9 is certified to operate safely?",
     ["38 knots", "70 km/h", "19.5 m/s"], [44]),
    ("Who is the current Chief Executive Officer of DJI Innovations?",
     ["[not found]"], []),
]


def run():
    rows = []
    passed = 0
    for n, (question, expected, pages) in enumerate(CASES, 1):
        response = ask(question)
        result = {k: response[k] for k in ("answer", "sources")}
        engine = response["engine"]
        print(engine)
        actual = result["answer"]
        ok = (all(term in actual for term in expected) if pages else actual == "[not found]")
        ok = ok and result["sources"] == pages
        passed += int(ok)
        print(f"Q{n}. {question}\n{result}\n")
        source = ", ".join(f"Page {p}" for p in result["sources"]) or "No source"
        rows.append(f"""<article><b>Q{n}</b><div><strong>{escape(question)}</strong>
            <p>{escape(actual)}</p><small>{escape(engine)}</small></div><aside>{source}<br>
            <span>{'PASS' if ok else 'FAIL'}</span></aside></article>""")
    html = f"""<!doctype html><meta charset="utf-8"><title>X9 assessment</title>
    <style>
    body{{margin:0;background:#eef2f6;color:#132739;font:16px/1.45 system-ui}}
    main{{max-width:1060px;margin:30px auto}}
    header{{background:#132739;color:white;padding:26px 30px;border-radius:16px}}
    h1{{margin:5px 0 0;font-size:29px;letter-spacing:-.8px}}
    small,b,span{{font:bold 14px monospace;letter-spacing:1px;color:#08785f}}
    header small{{color:#76e4bf}} article small{{font-size:10px}}em{{float:right;font:600 22px system-ui;margin-top:14px}}
    article{{display:grid;grid-template-columns:40px auto 105px;padding:19px 26px;
    background:white;margin-top:11px;border-radius:12px;border:1px solid #dae2ea}}
    p{{margin:7px 0 0;color:#3b5266}}aside{{text-align:right;font-size:14px}}
    </style><main><header><em>{passed} / {len(CASES)} passed</em>
    <small>AEROVANTAGE X9 &nbsp; / &nbsp; RAG ASSESSMENT</small>
    <h1>Manual assessment results</h1></header>{''.join(rows)}</main>"""
    Path("report.html").write_text(html, encoding="utf-8")
    assert passed == len(CASES), "Assessment failed"


if __name__ == "__main__":
    run()
