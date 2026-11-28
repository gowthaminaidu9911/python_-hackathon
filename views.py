"""Views for Campus Library Desk."""

from datetime import date
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from desk.models import Book, IssuedBook, LibraryProfile
from desk.rules import (
    calculate_due_date,
    calculate_fine,
    is_overdue,
    validate_issue_eligibility,
)

MAX_LOGIN_ATTEMPTS = 3

# Tracks failed login attempts per username across requests.
FAILED_LOGIN_ATTEMPTS: dict[str, int] = {}


def _get_user_role(user) -> str | None:
    """Return 'student' or 'librarian' for an authenticated user, or None."""
    profile = getattr(user, "library_profile", None)
    return profile.role if profile else None


def home_view(request):
    """Redirect authenticated users to catalogue, others to login."""
    if request.user.is_authenticated:
        return redirect("catalogue")
    return redirect("login")


def login_view(request):
    """Authenticate users and block login after 3 failed attempts."""
    if request.user.is_authenticated:
        return redirect("catalogue")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        session_attempts = request.session.get("failed_attempts", 0)
        user_attempts = FAILED_LOGIN_ATTEMPTS.get(username, 0) if username else 0

        if session_attempts >= MAX_LOGIN_ATTEMPTS or user_attempts >= MAX_LOGIN_ATTEMPTS:
            messages.error(
                request,
                "Login blocked after 3 failed attempts. Please contact the librarian.",
            )
            return render(request, "login.html", {"is_blocked": True}, status=403)

        user = authenticate(request, username=username, password=password)
        if user is not None:
            # Clear failure counters and start an authenticated session.
            FAILED_LOGIN_ATTEMPTS.pop(username, None)
            request.session["failed_attempts"] = 0
            login(request, user)
            display_name = user.get_full_name() or user.username
            messages.success(request, f"Welcome, {display_name}!")
            return redirect("catalogue")

        # Record failed attempt for both session and username.
        session_attempts += 1
        request.session["failed_attempts"] = session_attempts
        if username:
            user_attempts += 1
            FAILED_LOGIN_ATTEMPTS[username] = user_attempts

        attempts_used = max(session_attempts, user_attempts)
        if attempts_used >= MAX_LOGIN_ATTEMPTS:
            messages.error(request, "Login blocked after 3 failed attempts.")
            return render(request, "login.html", {"is_blocked": True}, status=403)

        remaining = MAX_LOGIN_ATTEMPTS - attempts_used
        messages.error(
            request,
            f"Invalid username or password. {remaining} attempt(s) remaining.",
        )
        return render(request, "login.html", {"is_blocked": False}, status=401)

    is_blocked = request.session.get("failed_attempts", 0) >= MAX_LOGIN_ATTEMPTS
    return render(request, "login.html", {"is_blocked": is_blocked})


def logout_view(request):
    """End the user's session and redirect to the login page."""
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("login")


def register_view(request):
    """Allow new students to register an account with username and password."""
    if request.user.is_authenticated:
        return redirect("catalogue")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        full_name = request.POST.get("full_name", "").strip()
        password = request.POST.get("password", "")

        if not username or not full_name or not password:
            messages.error(request, "All fields are required.")
            return render(request, "register.html", status=400)

        if User.objects.filter(username=username).exists():
            messages.error(request, "That username is already taken. Please choose another.")
            return render(request, "register.html", status=400)

        name_parts = full_name.split(maxsplit=1)
        first_name = name_parts[0]
        last_name = name_parts[1] if len(name_parts) > 1 else ""

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                password=password,
                first_name=first_name,
                last_name=last_name,
            )
            LibraryProfile.objects.create(
                user=user,
                role=LibraryProfile.ROLE_STUDENT,
            )

        messages.success(request, f"Account created for {full_name}! You can now log in.")
        return redirect("login")

    return render(request, "register.html")


@login_required
def catalogue_view(request):
    """Display all books with Book ID, Title, Author, and Copies Available."""
    books = Book.objects.all()
    role = _get_user_role(request.user)
    held_book_ids: set[str] = set()
    active_loan_count = 0

    if role == LibraryProfile.ROLE_STUDENT:
        held_book_ids = set(
            IssuedBook.objects.filter(student=request.user, return_date__isnull=True)
            .values_list("book_id", flat=True)
        )
        active_loan_count = len(held_book_ids)

    return render(
        request,
        "catalogue.html",
        {
            "books": books,
            "user_role": role,
            "held_book_ids": held_book_ids,
            "active_loan_count": active_loan_count,
        },
    )


@login_required
@require_POST
def issue_book_view(request, book_id: str):
    """Issue a book to the logged-in student if library rules are met."""
    if _get_user_role(request.user) != LibraryProfile.ROLE_STUDENT:
        messages.error(request, "Only students can issue books.")
        return redirect("catalogue")

    with transaction.atomic():
        book = get_object_or_404(Book.objects.select_for_update(), book_id=book_id)
        active_loans = IssuedBook.objects.filter(
            student=request.user, return_date__isnull=True
        )
        already_borrowed = active_loans.filter(book=book).exists()

        eligible, reason = validate_issue_eligibility(
            copies_available=book.copies_available,
            active_loan_count=active_loans.count(),
            already_borrowed_same_book=already_borrowed,
        )
        if not eligible:
            messages.error(request, reason)
            return redirect("catalogue")

        today = date.today()
        due_date = calculate_due_date(today)

        IssuedBook.objects.create(
            student=request.user,
            book=book,
            issue_date=today,
            due_date=due_date,
        )
        book.copies_available -= 1
        book.save(update_fields=["copies_available"])

    messages.success(
        request,
        f"Issued '{book.title}'. Due date is {due_date.isoformat()}.",
    )
    return redirect("student_dashboard")


@login_required
@require_POST
def return_book_view(request, issue_id: int):
    """Return a borrowed book on the entered return date and calculate fine."""
    if _get_user_role(request.user) != LibraryProfile.ROLE_STUDENT:
        messages.error(request, "Only students can return books.")
        return redirect("catalogue")

    return_date_str = request.POST.get("return_date", "").strip()
    if not return_date_str:
        messages.error(request, "Please enter a return date.")
        return redirect("student_dashboard")

    try:
        entered_return_date = date.fromisoformat(return_date_str)
    except ValueError:
        messages.error(request, "Invalid return date format. Please use YYYY-MM-DD.")
        return redirect("student_dashboard")

    with transaction.atomic():
        loan = get_object_or_404(
            IssuedBook.objects.select_related("book"),
            id=issue_id,
            student=request.user,
            return_date__isnull=True,
        )

        if entered_return_date < loan.issue_date:
            messages.error(request, "Return date cannot be earlier than the issue date.")
            return redirect("student_dashboard")

        fine_rs = calculate_fine(loan.due_date, entered_return_date)
        loan.return_date = entered_return_date
        loan.fine_rs = fine_rs
        loan.save(update_fields=["return_date", "fine_rs"])

        loan.book.copies_available += 1
        loan.book.save(update_fields=["copies_available"])

    if fine_rs > 0:
        messages.info(
            request,
            f"Returned '{loan.book.title}'. Late-return fine: Rs. {fine_rs}.",
        )
    else:
        messages.success(
            request,
            f"Returned '{loan.book.title}' on time. No fine charged.",
        )
    return redirect("student_dashboard")


@login_required
def student_dashboard_view(request):
    """Show books held by the logged-in student, marking overdue books."""
    if _get_user_role(request.user) != LibraryProfile.ROLE_STUDENT:
        messages.error(request, "You do not have permission to view the student dashboard.")
        return redirect("catalogue")

    today = date.today()
    active_loans = IssuedBook.objects.filter(
        student=request.user, return_date__isnull=True
    ).select_related("book")

    held_books = []
    for loan in active_loans:
        held_books.append(
            {
                "id": loan.id,
                "book_id": loan.book.book_id,
                "title": loan.book.title,
                "author": loan.book.author,
                "issue_date": loan.issue_date.isoformat(),
                "due_date": loan.due_date.isoformat(),
                "is_overdue": is_overdue(loan.due_date, today),
                "estimated_fine": calculate_fine(loan.due_date, today),
            }
        )

    history_books = IssuedBook.objects.filter(
        student=request.user, return_date__isnull=False
    ).select_related("book").order_by("-return_date")

    return render(
        request,
        "student_dashboard.html",
        {
            "held_books": held_books,
            "history_books": history_books,
            "today_iso": today.isoformat(),
            "user_role": LibraryProfile.ROLE_STUDENT,
        },
    )


@login_required
def librarian_dashboard_view(request):
    """Show all currently issued books with student name and due date."""
    if _get_user_role(request.user) != LibraryProfile.ROLE_LIBRARIAN:
        messages.error(request, "You do not have permission to view the librarian dashboard.")
        return redirect("catalogue")

    today = date.today()
    active_loans = IssuedBook.objects.filter(
        return_date__isnull=True
    ).select_related("student", "book")

    issued_books = []
    overdue_count = 0
    for loan in active_loans:
        overdue = is_overdue(loan.due_date, today)
        if overdue:
            overdue_count += 1
        issued_books.append(
            {
                "id": loan.id,
                "student_name": loan.student.get_full_name() or loan.student.username,
                "username": loan.student.username,
                "book_id": loan.book.book_id,
                "title": loan.book.title,
                "issue_date": loan.issue_date.isoformat(),
                "due_date": loan.due_date.isoformat(),
                "is_overdue": overdue,
            }
        )

    return render(
        request,
        "librarian_dashboard.html",
        {
            "issued_books": issued_books,
            "overdue_count": overdue_count,
            "user_role": LibraryProfile.ROLE_LIBRARIAN,
        },
    )
