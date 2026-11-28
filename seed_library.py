"""Management command to seed sample users, books, and an overdue loan."""

from datetime import date, timedelta
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from desk.models import Book, IssuedBook, LibraryProfile
from desk.rules import calculate_due_date


def seed_demo_data() -> None:
    """Create initial librarian, student accounts, books, and one overdue loan."""
    users_spec = [
        ("librarian", "lib123", "Ms. Priya", "Sharma", LibraryProfile.ROLE_LIBRARIAN, True),
        ("student1", "stu123", "Aarav", "Kumar", LibraryProfile.ROLE_STUDENT, False),
        ("student2", "stu123", "Diya", "Nair", LibraryProfile.ROLE_STUDENT, False),
    ]
    for username, password, first_name, last_name, role, is_staff in users_spec:
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "first_name": first_name,
                "last_name": last_name,
                "is_staff": is_staff,
                "is_superuser": is_staff,
            },
        )
        if created:
            user.set_password(password)
            user.save()
        LibraryProfile.objects.get_or_create(user=user, defaults={"role": role})

    books_spec = [
        ("BK101", "Python Crash Course", "Eric Matthes", 4),
        ("BK102", "Clean Code", "Robert C. Martin", 2),
        ("BK103", "Introduction to Algorithms", "Thomas H. Cormen", 0),
        ("BK104", "Fluent Python", "Luciano Ramalho", 3),
        ("BK105", "Database System Concepts", "Abraham Silberschatz", 1),
        ("BK106", "Computer Networking", "James F. Kurose", 2),
    ]
    for book_id, title, author, copies in books_spec:
        Book.objects.get_or_create(
            book_id=book_id,
            defaults={
                "title": title,
                "author": author,
                "copies_available": copies,
            },
        )

    student1 = User.objects.get(username="student1")
    clean_code = Book.objects.get(book_id="BK102")
    if not IssuedBook.objects.filter(student=student1, book=clean_code, return_date__isnull=True).exists():
        past_issue = date.today() - timedelta(days=10)
        IssuedBook.objects.create(
            student=student1,
            book=clean_code,
            issue_date=past_issue,
            due_date=calculate_due_date(past_issue),
        )


class Command(BaseCommand):
    help = "Seed initial demo users, books, and sample overdue loan."

    def handle(self, *args, **options):
        seed_demo_data()
        self.stdout.write(self.style.SUCCESS("Successfully seeded Campus Library Desk data."))
