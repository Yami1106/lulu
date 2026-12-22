"""Academic records lookup and the private-papers filter, with made-up data. Run: python -m tests.test_academics"""
import tempfile
from pathlib import Path

from lulu import academics, chat, private_docs, store, style

FAKE = {
    "undergraduate": {
        "institution": "Example Institute", "degree": "B.Tech. in Computer Science", "classification": "First Class",
        "passed": "May 2020", "degree_dated": "Aug 2020", "provisional_certificate_dated": "May 2020", "cgpa": 9.1,
        "scale": 10, "credits": 11, "us_equivalent": "3.9/4.0", "grade_scale": "O = 10, A+ = 9", "documents": ["Grade card"],
        "semesters": [
            {"semester": 1, "exam": "Dec 2016", "credits": 7, "sgpa": 9.43, "courses": [
                {"code": "CS101", "title": "Operating Systems", "credits": 4, "grade": "A+"},
                {"code": "MA101", "title": "Linear Algebra", "credits": 3, "grade": "O"}]},
            {"semester": 2, "exam": "May 2017", "credits": 4, "sgpa": 8.0, "courses": [
                {"code": "CS102", "title": "Compiler Design", "credits": 4, "grade": "A"}]}]},
    "school": [{"level": "12th", "board": "Example Board", "year": "2016", "result": "900/1000", "subjects": ["Physics 90"]}],
    "certificates": [{"name": "Linux Admin", "issuer": "Acme", "date": "2019", "kind": "course"},
                     {"name": "Robotics internship", "issuer": "Bots Co", "date": "", "kind": "internship"}],
    "letters": [{"author": "Dr. Pat Rivera", "title": "Professor", "institution": "Example Institute", "email": "",
                 "relationship": "Taught Operating Systems", "purpose": "graduate program", "points": ["Top 5%"],
                 "text": "I recommend them without reservation."}]}


def test_lookup():
    data = {"academics": FAKE, "grades": None}
    old, store.load = store.load, lambda name, default=None: data.get(name, default)
    try:
        ug = academics.lookup("undergraduate")
        assert all(t in ug for t in ("Operating Systems", "Linear Algebra", "Compiler Design", "9.1/10"))
        for q in ("operating systems", "What grade did I get in Operating Systems"):
            one = academics.lookup("undergraduate", q)
            assert "Operating Systems: A+" in one and "Compiler" not in one, one
        for q in ("semester 2", "2nd sem", "sem 2"):
            two = academics.lookup("undergraduate", q)
            assert "Compiler Design" in two and "Linear Algebra" not in two, (q, two)
        assert "no semester 9" in academics.lookup("undergraduate", "semester 9")
        school = academics.lookup("school")
        for q in ["12th grade", "class 10 marks", "my school percentage"]:   # wrong section picked
            assert academics.lookup("undergraduate", q) == school, q
        assert academics.lookup("undergraduate", "semester 2") != school
        none = academics.lookup("undergraduate", "pottery")
        assert "No undergraduate subject matches" in none and "Compiler Design" in none
        assert "without reservation" not in academics.lookup("letters")
        assert "without reservation" in academics.lookup("letters", "Dr. Rivera's letter".replace("'s", ""))
        assert "Robotics" in academics.lookup("certificates", "internship") \
            and "Linux" not in academics.lookup("certificates", "internship")
        assert "900/1000" in academics.lookup("school") and "Dr. Pat Rivera" in academics.lookup()
        assert "Operating Systems: A+" in chat._run_tool("academic_records", {"section": "undergraduate", "query": "operating"})
        data["academics"] = None
        assert "vault" in academics.lookup("undergraduate")
    finally:
        store.load = old
    tool = next(t for t in chat.TOOLS if t["name"] == "academic_records")
    assert tool["input_schema"]["properties"]["section"]["enum"] == academics.SECTIONS
    print("academics ok: subjects, semesters, letters, certificates, missing data")


def item(source, subject, text):
    return {"source": source, "subject": subject, "text": text, "label": "mine"}


def test_private_filter():
    ok = [item("downloads", "Compiler report", "The parser builds a tree."),
          item("mail-pst", "Lab", "Can we adopt the new planner?"),
          item("prompts", "", "Explain the option pattern in my code.")]
    bad = [item("downloads", "scan_001", "First page, nothing special."),
           item("downloads", "scan_001", "SEVIS ID and date of issue"),          # one page drops the document
           item("downloads", "Education loan sanction letter", "Dear customer"),
           item("downloads", "Immunizations", "MMR dose 1"),
           item("mail-pst", "Forms", "I attached my I-20 and passport."),
           item("prompts", "", "my number is 123-45-6789")]
    assert private_docs.keep(ok + bad) == ok
    old = style.STYLE_DIR, style.CORPUS
    with tempfile.TemporaryDirectory() as d:                                     # every save is filtered
        style.STYLE_DIR, style.CORPUS = Path(d), Path(d) / "corpus.jsonl"
        try:
            style._save_corpus(ok + bad)
            assert style._load_corpus() == ok
        finally:
            style.STYLE_DIR, style.CORPUS = old
    print("private papers ok: dropped by title, by text, whole document, on every save")


if __name__ == "__main__":
    test_lookup()
    test_private_filter()
# Cups_Y1106
