"""Tests for the lab0 watch (oracle implementation signals from job posts).

Offline: the board files in tests/fixtures/lab0/ are made-up companies saved
in each api's real json shape (greenhouse ?content=true, ashby, lever).

Run with:  python -m pytest tests/test_lab0.py -v
"""
import pytest

from scripts.run_lab0_watch import main as watch_main
from src.lab0 import classify_board, classify_posting, load_rule, plain_text
from src.lab0_fetch import load_fixture, parse_greenhouse

RULE = load_rule()
DEMO = "tests/fixtures/lab0"


def signals(title, text, kind):
    return {(s["signal"], s["label"]) for s in classify_posting({"title": title, "text": text}, kind, RULE)}


# (title, description, kind, expected {(signal, label)})
CASES = [
    # --- si delivery hires ----------------------------------------------------
    ("Oracle Fusion Financials Functional Consultant", "", "si", {("si_delivery_hire", "hit")}),
    ("Solution Architect", "Design Oracle Fusion SCM solutions.", "si", {("si_delivery_hire", "hit")}),
    ("Techno-Functional Consultant - Oracle HCM", "", "si", {("si_delivery_hire", "hit")}),
    ("Senior Recruiter", "Hire Oracle Fusion consultants.", "si", set()),        # hiring for it isn't doing it
    ("Sales Director, Oracle Cloud", "", "si", set()),
    ("Oracle Fusion Functional Consultant", "", "client", set()),               # a client's own consultant isn't an SI hire
    ("SAP FICO Consultant", "", "si", set()),                                   # not the platform

    # --- the client managing its si -------------------------------------------
    ("ERP Program Manager", "Oracle Fusion rollout. Coordinate with system integrators (SI).", "client",
     {("client_manages_si", "hit")}),
    ("Finance Systems Lead", "Oracle Cloud ERP. Main contact for our implementation partner.", "client",
     {("client_manages_si", "hit")}),
    ("ERP Lead", "Oracle Fusion. Own hypercare after go-live.", "client", {("client_manages_si", "hit")}),
    ("Finance Systems Lead", "Oracle Cloud ERP with our implementation partner.", "", {("client_manages_si", "review")}),
    ("Oracle Fusion Project Manager", "Work with the client's system integrator.", "si",
     {("si_delivery_hire", "hit")}),                                            # an si saying it isn't the client signal
    ("ERP Program Manager", "Coordinate with system integrators.", "client", set()),   # no platform, no signal

    # --- e-invoicing ----------------------------------------------------------
    ("E-Invoicing Lead", "UAE e-invoicing on Oracle Fusion Financials.", "client", {("einvoicing_rush", "hit")}),
    ("Finance Analyst", "Support E Invoicing for Oracle ERP.", "", {("einvoicing_rush", "hit")}),
    ("E-Invoicing Analyst", "Support e-invoicing on SAP S/4HANA.", "client", set()),
    ("Oracle Fusion Financials Lead", "Run month end close.", "client", set()),
]


@pytest.mark.parametrize("title,text,kind,expected", CASES)
def test_classify_posting(title, text, kind, expected):
    assert signals(title, text, kind) == expected


def test_einvoicing_is_high_when_urgent():
    urgent = classify_posting({"title": "E-Invoicing Lead",
                               "text": "Oracle Fusion e-invoicing. Immediate joiners."}, "client", RULE)[0]
    calm = classify_posting({"title": "E-Invoicing Lead",
                             "text": "Oracle Fusion e-invoicing."}, "client", RULE)[0]
    assert urgent["priority"] == "high" and "immediate" in urgent["matched"]
    assert calm["priority"] == "medium"


def test_snippet_quotes_the_sentence_from_the_body():
    s = classify_posting({"title": "ERP Program Manager",
                          "text": "We run Oracle Fusion. Coordinate with system integrators (SI) and business teams. Travel 20%."},
                         "client", RULE)[0]
    assert s["snippet"] == "Coordinate with system integrators (SI) and business teams"


def test_surge_needs_three_delivery_roles_at_an_si():
    roles = [{"title": t, "text": ""} for t in
             ("Oracle Fusion Functional Consultant", "Oracle HCM Technical Consultant", "Oracle EPM Implementation Lead")]
    assert "si_hiring_surge" in {s["signal"] for s in classify_board(roles, "si", RULE)}
    assert "si_hiring_surge" not in {s["signal"] for s in classify_board(roles[:2], "si", RULE)}
    assert "si_hiring_surge" not in {s["signal"] for s in classify_board(roles, "client", RULE)}


def test_plain_text_handles_greenhouse_escaped_html():
    assert plain_text("&lt;p&gt;Oracle &amp;amp; SAP&lt;/p&gt;&lt;li&gt;one&lt;/li&gt;") == "Oracle & SAP. one."


def test_parsers_read_each_api_shape():
    gh = load_fixture(DEMO, "greenhouse", "sample-si")
    assert gh[0]["title"] == "Oracle Fusion Financials Functional Consultant" and "GL, AP and AR" in gh[0]["text"]
    ashby = load_fixture(DEMO, "ashby", "sample-retail")
    assert [p["external_id"] for p in ashby] == ["r-1", "r-2", "r-3"]                 # unlisted r-4 skipped
    lever = load_fixture(DEMO, "lever", "sample-logistics")
    assert "implementation partner" in lever[0]["text"]                             # read from the lists block
    assert parse_greenhouse({"jobs": []}) == []


def test_demo_run_end_to_end(capsys):
    results = watch_main(["--demo"])
    got = sorted((row["name"], s["signal"], s["label"]) for row, s in results)
    assert got == sorted([
        ("Sample Oracle Partner", "si_delivery_hire", "hit"),
        ("Sample Oracle Partner", "si_delivery_hire", "hit"),
        ("Sample Oracle Partner", "si_delivery_hire", "hit"),
        ("Sample Oracle Partner", "si_hiring_surge", "hit"),
        ("Sample Retail Group", "client_manages_si", "hit"),
        ("Sample Retail Group", "einvoicing_rush", "hit"),
        ("Sample Logistics", "client_manages_si", "review"),
    ])
    assert results[0][1]["priority"] == "high"                                      # most urgent first
    assert "checked 3 boards, 7 signals" in capsys.readouterr().out


def test_empty_boards_file_says_so(tmp_path, capsys):
    f = tmp_path / "boards.csv"
    f.write_text("name,domain,source,board_token,kind\n# nothing yet\n")
    assert watch_main(["--boards", str(f)]) == []
    assert "no boards" in capsys.readouterr().out
