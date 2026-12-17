# Cinema Central: OWASP A06:2025 Insecure Design

An offline, fictional cinema booking demonstration of a missing business security requirement. The insecure policy checks each reservation separately; the secure policy checks all active unpaid seats held by the customer. **Never deploy the insecure demonstration publicly.** All customers, films and payments are fictional.

Python 3.11+, Flask, SQLite, Jinja, CSS, vanilla JavaScript and pytest are used. No external services or assets are needed after installation.

## Setup

```
python -m venv .venv
```

Windows PowerShell: `.venv\Scripts\Activate.ps1`  
Linux: `source .venv/bin/activate`

```
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. The database is initialized automatically in `instance/cinema.db`. The development server binds only to localhost with debug mode disabled. Run tests with `python -m pytest -v`.

`app.py` provides routes, `database.py` and `schema.sql` provide persistence, `services/` contains booking policy and transactions, and `templates/`, `static/`, and `tests/` contain the interface and tests. See [DEMO.md](DEMO.md) and [DESIGN.md](DESIGN.md).

The customer selector and presenter controls are local educational substitutes for authentication; anyone with access to the local session can use them. This is not a production booking or payment system. Cancellation releases seats without refunding payments; payment figures are gross simulated receipts.
