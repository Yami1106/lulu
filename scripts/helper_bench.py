"""Is a bigger local model worth it for Lulu? Scores one Ollama model on two jobs her own model does on
job forms: telling what an oddly worded box asks for, and spotting answers that don't fit their question.
Everything here is made up; it needs nothing from data/ and only talks to Ollama on this machine.

  python scripts/helper_bench.py qwen3.5:9b
"""
import json
import sys
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:11434"
KINDS = ["first name", "full name", "phone number", "street address", "city", "postal code", "country", "LinkedIn profile", "code portfolio (GitHub)", "personal website",
         "visa or permit type", "needs visa sponsorship", "earliest start date", "pay expectation", "field of study", "highest degree", "graduation date", "grade average",
         "how you heard about the job", "relatives at the company", "worked here before", "applied here before", "willing to move", "none of these"]
BOXES = [("Web presence", 9), ("What should we call you on your badge? (given name)", 0), ("Delivery code for your area", 5), ("Where could we see your commits?", 8), ("Current permit", 10),
         ("Will we need to file paperwork for you to work here, now or later?", 11), ("When could you hit the ground running?", 12), ("What number would make you say yes?", 13), ("Discipline", 14),
         ("Top qualification earned", 15), ("When do you walk the stage?", 16), ("Cumulative marks out of 4", 17), ("What led you to us?", 18), ("Family employed by Acme?", 19),
         ("Is this a homecoming? (past Acme staff)", 20), ("Is this your first time in our pipeline?", 21), ("Open to a new zip code for the right role?", 22), ("House number and road", 3), ("Municipality", 4),
         ("Nation of residence", 6), ("Best line to reach you on", 2), ("Name as printed on your passport", 1), ("Professional network URL", 7), ("Favourite programming joke", 23), ("Do you have a forklift licence?", 23),
         ("Immigration status, if any", 10), ("Compensation you have in mind", 13), ("Any kin on our payroll?", 19), ("Notice period / availability", 12), ("Who or what pointed you here?", 18), ("Area of concentration", 14),
         ("Have we met before as an applicant?", 21), ("Emergency contact's relationship to you", 23), ("Repository link", 8), ("Expected completion of studies", 16), ("Town", 4)]
PAIRS = [("Current city", "Perception Intern", 1), ("Why do you want to work at Acme?", "I like building robots that help people, and Acme's perception team does that.", 0), ("Earliest start date", "https://example.test", 1),
         ("Highest degree", "Master's Degree", 0), ("Why do you want to work at Acme?", "I have admired Globex for years and would love to join Globex.", 1), ("How did you hear about us?", "Company website", 0),
         ("Describe a hard bug you fixed", "A race condition in a camera driver: I found it by logging timestamps.", 0), ("Describe a hard bug you fixed", "I am looking for a summer internship in Boston.", 1), ("Phone type", "Mobile", 0),
         ("Expected graduation date", "Yes", 1), ("Field of study", "Robotics", 0), ("Preferred work location", "Boston, MA", 0), ("LinkedIn profile", "Company website", 1), ("What are you proud of?", "I would bring [insert skill] to", 1),
         ("Languages you speak", "English and Hindi", 0), ("Notice period", "I can start on May 24, 2027", 0), ("Tell us about a team project", "Our team of four built a drone that maps rooms.", 0), ("Postal code", "Massachusetts", 1)]


def ask(model: str, prompt: str, schema: dict) -> dict:
    body = {"model": model, "stream": False, "think": False, "format": schema, "keep_alive": "2m", "options": {"temperature": 0, "num_predict": 200, "num_ctx": 4096}, "messages": [{"role": "user", "content": prompt}]}
    for b in (body, {k: v for k, v in body.items() if k != "think"}):        # some models don't know "think"
        try:
            with urllib.request.urlopen(urllib.request.Request(URL + "/api/chat", json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=300) as r:
                return json.loads(json.loads(r.read())["message"]["content"])
        except urllib.error.HTTPError:
            continue
        except ValueError:
            return {}
    raise SystemExit(f"Ollama wouldn't run {model}")


def main():
    model = sys.argv[1]
    num = {"type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"]}
    ask(model, "Answer 1.", num)                                               # loads the model: not timed
    t, wrong = time.time(), []
    listing = "\n".join(f"{i}. {k}" for i, k in enumerate(KINDS))
    for label, want in BOXES:
        got = ask(model, f'A job application form has a box labelled: "{label}"\nWhich of these does it ask for?\n{listing}\nAnswer with the number.', num).get("number")
        if got != want:
            wrong.append(f"  '{label}' -> {KINDS[got] if isinstance(got, int) and 0 <= got < len(KINDS) else got} (is: {KINDS[want]})")
    mid, missed, false = time.time(), 0, 0
    for q, a, odd in PAIRS:
        fits = ask(model, f"Application to Acme. Question: {q}\nAnswer given: {a}\nIs this the right kind of answer to that question, finished, and about the right company?\nAnswer in JSON with number 1 for yes or 0 for no.", num).get("number")
        missed += bool(odd and fits != 0)
        false += bool(not odd and fits != 1)
    end = time.time()
    print("\n".join(wrong))
    bad = sum(o for _, _, o in PAIRS)
    print(f"{model}: boxes {len(BOXES) - len(wrong)}/{len(BOXES)}; bad answers caught {bad - missed}/{bad}; good answers wrongly doubted {false}/{len(PAIRS) - bad}; "
          f"{(mid - t) / len(BOXES):.1f}s a box, {(end - mid) / len(PAIRS):.1f}s an answer")


if __name__ == "__main__":
    main()
# Cups_Y1106
