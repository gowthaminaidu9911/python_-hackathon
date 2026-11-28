"""Pure business rules for Campus Library Desk."""

from datetime import date, timedelta

MAX_BOOKS_PER_STUDENT = 3
LOAN_DURATION_DAYS = 7
FINE_PER_DAY_RS = 2
MAX_FINE_PER_BOOK_RS = 50


def calculate_due_date(issue_date: date) -> date:
    """Return the due date, which is 7 days after the issue date."""
    return issue_date + timedelta(days=LOAN_DURATION_DAYS)


def calculate_fine(due_date: date, return_date: date) -> int:
    """Calculate the late-return fine in Rs.

    Fine is Rs. 2 for every day after the due date, capped at Rs. 50 per book.
    """
    if return_date <= due_date:
        return 0
    overdue_days = (return_date - due_date).days
    return min(overdue_days * FINE_PER_DAY_RS, MAX_FINE_PER_BOOK_RS)


def is_overdue(due_date: date, reference_date: date | None = None) -> bool:
    """Return True if the reference date (default: today) is past the due date."""
    check_date = reference_date or date.today()
    return check_date > due_date


def validate_issue_eligibility(
    copies_available: int,
    active_loan_count: int,
    already_borrowed_same_book: bool,
) -> tuple[bool, str]:
    """Validate whether a student can issue a given book."""
    if copies_available <= 0:
        return False, "This book is currently not available."
    if already_borrowed_same_book:
        return False, "You have already issued this book and cannot borrow the same book twice."
    if active_loan_count >= MAX_BOOKS_PER_STUDENT:
        return (
            False,
            f"You have reached the maximum limit of {MAX_BOOKS_PER_STUDENT} issued books.",
        )
    return True, ""
