# Campus Library Desk (Django)

A Django + SQLite web application replacing the college library paper register with automated session authentication, book issuing, due-date tracking, late-return fine calculation, and role-based dashboards.

## Quick Start

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_library
python manage.py runserver
```

Open `http://127.0.0.1:8000` in your browser.

## Demo Credentials
- **Librarian:** `librarian` / `lib123`
- **Student 1:** `student1` / `stu123` (has 1 pre-seeded overdue book for easy demo)
- **Student 2:** `student2` / `stu123`

## Running Tests

```bash
python manage.py test
```
