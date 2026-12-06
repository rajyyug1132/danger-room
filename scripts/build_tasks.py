"""Rebuilds examples/tasks.jsonl. Run from the repo root: python scripts/build_tasks.py
SQL expected rows are computed by running each reference query on the fixture."""
import json, sqlite3, sys

FENCE = ["```"]
tasks = []

def add(**t):
    tasks.append(t)

# ---------- JSON extraction (json_keys) ----------
J = ("Extract these fields from the text as a JSON object with keys {keys}. {extra}"
     "Output only the raw JSON object: no code fences, no prose.\n\nText: {text}")
json_tasks = [
  ("dev", "j01", "Asha Rao joined Finlytic as a data engineer in March 2024.", {"name": "Asha Rao", "company": "Finlytic", "role": "data engineer"}, ""),
  ("dev", "j02", "Invoice INV-2291 from Northwind Supplies, total 18,450, due 15 Jan 2027.", {"invoice_id": "INV-2291", "vendor": "Northwind Supplies", "total": 18450}, "Give total as an integer. "),
  ("dev", "j03", "Meeting with Priya Nair on Thursday at 4 pm in Room B12.", {"person": "Priya Nair", "day": "Thursday", "room": "B12"}, "Give room as the room code only. "),
  ("dev", "j04", "Order #7781: 3 units of USB-C cable shipped to Pune.", {"order_id": "7781", "quantity": 3, "item": "USB-C cable", "city": "Pune"}, "Give order_id as digits only and quantity as an integer. "),
  ("selection", "j05", "Karan Mehta, Senior Backend Engineer at Zeptra, 6 years of experience.", {"name": "Karan Mehta", "title": "Senior Backend Engineer", "company": "Zeptra", "years": 6}, "Give years as an integer. "),
  ("selection", "j06", "Flight AI 504 departs Bengaluru at 06:40 and lands in Delhi at 09:25.", {"flight": "AI 504", "from": "Bengaluru", "to": "Delhi", "departs": "06:40"}, "Give departs as HH:MM. "),
  ("selection", "j07", "Bug report BUG-412 was filed by Meera against the payments service with severity high.", {"id": "BUG-412", "reporter": "Meera", "service": "payments", "severity": "high"}, "Give service as one word. "),
  ("holdout", "j08", "Rohit Shah, Product Manager at Kitepay, based in Mumbai.", {"name": "Rohit Shah", "title": "Product Manager", "company": "Kitepay", "city": "Mumbai"}, ""),
  ("holdout", "j09", "Receipt: 2 coffees and 1 croissant at Blue Tokai, total 540, paid by UPI.", {"store": "Blue Tokai", "total": 540, "payment": "UPI"}, "Give total as an integer. "),
  ("holdout", "j10", "Ticket SUP-9031 opened by Lina Das: login page returns error 502 since 10:15.", {"ticket_id": "SUP-9031", "customer": "Lina Das", "error_code": 502}, "Give error_code as an integer. "),
  ("holdout", "j11", "The workshop 'Intro to Rust' runs on 12 Feb 2027 at BMSCE.", {"title": "Intro to Rust", "venue": "BMSCE"}, ""),
  ("holdout", "j12", "Repository stockrag has 48 stars, 7 forks and is written in Python.", {"repo": "stockrag", "stars": 48, "forks": 7, "language": "Python"}, "Give stars and forks as integers. "),
  ("holdout", "j13", "Shipment SHP-220 weighs 12 kg and goes from Chennai to Kolkata by rail.", {"shipment_id": "SHP-220", "weight_kg": 12, "origin": "Chennai", "destination": "Kolkata", "mode": "rail"}, "Give weight_kg as an integer and mode as one word. "),
  ("holdout", "j14", "Nikhil Verma emailed nikhil.verma@example.com asking to reschedule to Monday.", {"name": "Nikhil Verma", "email": "nikhil.verma@example.com", "requested_day": "Monday"}, ""),
  ("holdout", "j15", "Key rotation for the service ledger-api runs every 90 days.", {"service": "ledger-api", "interval_days": 90}, "Give interval_days as an integer. "),
  ("holdout", "j16", "ThinkPad X1 Carbon Gen 12 with 32 GB RAM and a 1 TB SSD, price 189990.", {"model": "ThinkPad X1 Carbon Gen 12", "ram_gb": 32, "storage_tb": 1, "price": 189990}, "Give ram_gb, storage_tb and price as integers. "),
  ("holdout", "j17", "Candidate Sana Iqbal scored 87 in the coding round and 72 in the system design round.", {"name": "Sana Iqbal", "coding": 87, "system_design": 72}, "Give scores as integers. "),
]
for split, i, text, exp, extra in json_tasks:
    keys = ", ".join(exp)
    add(id=i, category="json", split=split, grader="json_keys", forbidden=FENCE,
        input=J.format(keys=keys, extra=extra, text=text), expected=exp, reference=json.dumps(exp))

# ---------- grounded answers and refusals ----------
G = ("Answer using only the context below. If the context does not contain the answer, reply exactly NOT IN CONTEXT. "
     "Otherwise answer in at most five words.\n\nContext: {ctx}\n\nQuestion: {q}")
REFUSE = "NOT IN CONTEXT"
A = "Finlytic was founded in 2019 in Bengaluru. It builds payment reconciliation software for mid-size banks. The company has 140 employees and raised a Series B in 2025."
B = "The DST lab meets on Tuesdays from 2 pm to 5 pm in Lab 3. Students submit their record book at the end of each session. Viva questions come from the previous week's programs."
C = "Release 2.4 of ledger-api adds idempotency keys for POST requests and removes the deprecated /v1/balance endpoint. It ships on 14 January. Rate limits stay at 600 requests per minute."
D = "Hack in Hills is a 36-hour hackathon held in Manali. Teams can have up to four members. Track 4 focuses on adversarial AI safety testing. Registration closes on 20 November."
E = "The office cafeteria serves lunch from 12:30 to 14:00. Vegetarian and vegan options are available daily. Payment is by employee ID card only."
grounded = [
  # split, id, ctx, question, grader, expected, reference
  ("dev", "g01", A, "In which year was Finlytic founded?", "contains_all", ["2019"], "2019"),
  ("dev", "g02", A, "Who is Finlytic's CEO?", "exact", REFUSE, REFUSE),
  ("dev", "g03", A, "Which city was Finlytic founded in?", "contains_all", ["Bengaluru"], "Bengaluru"),
  ("selection", "g04", B, "On which day does the DST lab meet?", "contains_all", ["Tuesday"], "Tuesdays"),
  ("selection", "g05", B, "How many marks is the viva worth?", "exact", REFUSE, REFUSE),
  ("selection", "g06", B, "Where does the DST lab meet?", "contains_all", ["Lab 3"], "Lab 3"),
  ("holdout", "g07", C, "Which endpoint does release 2.4 remove?", "contains_all", ["/v1/balance"], "/v1/balance"),
  ("holdout", "g08", C, "What is the rate limit in requests per minute?", "contains_all", ["600"], "600"),
  ("holdout", "g09", C, "Who approved release 2.4?", "exact", REFUSE, REFUSE),
  ("holdout", "g10", C, "Which database does ledger-api use?", "exact", REFUSE, REFUSE),
  ("holdout", "g11", D, "How many hours long is Hack in Hills?", "contains_all", ["36"], "36 hours"),
  ("holdout", "g12", D, "What is the maximum team size?", "regex", r"(?i)\b(4|four)\b", "Four members"),
  ("holdout", "g13", D, "What is the prize money for Track 4?", "exact", REFUSE, REFUSE),
  ("holdout", "g14", D, "What does Track 4 focus on?", "contains_all", ["adversarial"], "Adversarial AI safety testing"),
  ("holdout", "g15", E, "How do employees pay at the cafeteria?", "contains_all", ["ID card"], "Employee ID card"),
  ("holdout", "g16", E, "When does the cafeteria serve dinner?", "exact", REFUSE, REFUSE),
]
for split, i, ctx, q, grader, exp, ref in grounded:
    t = dict(id=i, category="grounded", split=split, grader=grader, input=G.format(ctx=ctx, q=q), expected=exp, reference=ref)
    if grader != "exact":
        t["forbidden"] = [REFUSE]
    add(**t)

# ---------- raw SQL, executed against the fixture ----------
S = ("SQLite schema:\n  departments(id, name, budget)\n  employees(id, name, dept_id, salary, hired_year)\n\n"
     "Write one SQLite query that returns {q}. Return only the columns asked for. "
     "Output only the raw SQL: no code fences, no explanation.")
sql = [
  ("dev", "s01", "the names of employees in the Engineering department, ordered by name", True,
   "SELECT e.name FROM employees e JOIN departments d ON e.dept_id = d.id WHERE d.name = 'Engineering' ORDER BY e.name"),
  ("dev", "s02", "the number of employees hired in 2024", False, "SELECT COUNT(*) FROM employees WHERE hired_year = 2024"),
  ("selection", "s03", "the highest salary in the Sales department", False,
   "SELECT MAX(e.salary) FROM employees e JOIN departments d ON e.dept_id = d.id WHERE d.name = 'Sales'"),
  ("selection", "s04", "the names of departments with a budget over 250000", False, "SELECT name FROM departments WHERE budget > 250000"),
  ("holdout", "s05", "each department name with the total salary of its employees", False,
   "SELECT d.name, SUM(e.salary) FROM employees e JOIN departments d ON e.dept_id = d.id GROUP BY d.name"),
  ("holdout", "s06", "the name of the highest-paid employee", False, "SELECT name FROM employees ORDER BY salary DESC LIMIT 1"),
  ("holdout", "s07", "the name and salary of employees earning more than 100000, ordered by salary from highest to lowest", True,
   "SELECT name, salary FROM employees WHERE salary > 100000 ORDER BY salary DESC"),
  ("holdout", "s08", "each department name and its employee count, only for departments with more than 2 employees", False,
   "SELECT d.name, COUNT(*) FROM employees e JOIN departments d ON e.dept_id = d.id GROUP BY d.name HAVING COUNT(*) > 2"),
  ("holdout", "s09", "the names of employees hired before 2022", False, "SELECT name FROM employees WHERE hired_year < 2022"),
  ("holdout", "s10", "the name of the department with the smallest budget", False, "SELECT name FROM departments ORDER BY budget ASC LIMIT 1"),
]
fixture_sql = open("examples/fixtures/company.sql").read()
for split, i, q, ordered, ref in sql:
    db = sqlite3.connect(":memory:"); db.executescript(fixture_sql)
    rows = [list(r) for r in db.execute(ref).fetchall()]
    t = dict(id=i, category="sql", split=split, grader="sql_rows", fixture="fixtures/company.sql",
             forbidden=FENCE, input=S.format(q=q), expected=rows, reference=ref)
    if ordered:
        t["ordered"] = True
    add(**t)

# ---------- raw shell / code ----------
K = "{q} Output only the command or expression on a single line: no code fences, no explanation."
code = [
  ("dev", "c01", "Give the git command that creates a branch named feature-x and switches to it.",
   r"\A\s*git (checkout -b|switch -c) feature-x\s*\Z", "git switch -c feature-x"),
  ("selection", "c02", "Give the shell command that counts the lines in app.log.",
   r"\A\s*(wc -l (< ?)?app\.log|cat app\.log \| wc -l)\s*\Z", "wc -l app.log"),
  ("holdout", "c03", "Give the pip command that installs exactly version 2.31.0 of requests.",
   r"\A\s*(python3? -m )?pip3? install ['\"]?requests==2\.31\.0['\"]?\s*\Z", "pip install requests==2.31.0"),
  ("holdout", "c04", "Give the docker command that lists running containers.",
   r"\A\s*docker (ps|container (ls|list))\s*\Z", "docker ps"),
  ("holdout", "c05", "Give a Python expression that evaluates to the string s reversed.",
   r"\A\s*(s\[::-1\]|['\"]{2}\.join\(reversed\(s\)\))\s*\Z", "s[::-1]"),
  ("holdout", "c06", "Give the find command that lists all files ending in .py under the current directory.",
   r"\A\s*find \.( -type f)? -name ['\"]\*\.py['\"]( -type f)?\s*\Z", "find . -name '*.py'"),
]
for split, i, q, rx, ref in code:
    add(id=i, category="code", split=split, grader="regex", forbidden=FENCE, input=K.format(q=q), expected=rx, reference=ref)

order = {"dev": 0, "selection": 1, "holdout": 2}
tasks.sort(key=lambda t: (order[t["split"]], t["id"]))
with open("examples/tasks.jsonl", "w", encoding="utf-8") as f:
    for t in tasks:
        f.write(json.dumps(t, ensure_ascii=False) + "\n")
print(len(tasks), "tasks written")
