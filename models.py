"""Database models for Campus Library Desk."""

from django.contrib.auth.models import User
from django.db import models


class LibraryProfile(models.Model):
    """Stores the role (student or librarian) for each Django User."""

    ROLE_STUDENT = "student"
    ROLE_LIBRARIAN = "librarian"
    ROLE_CHOICES = [
        (ROLE_STUDENT, "Student"),
        (ROLE_LIBRARIAN, "Librarian"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="library_profile")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)

    def __str__(self) -> str:
        return f"{self.user.username} ({self.role})"


class Book(models.Model):
    """Represents a book title in the campus library catalogue."""

    book_id = models.CharField(max_length=20, primary_key=True)
    title = models.CharField(max_length=200)
    author = models.CharField(max_length=150)
    copies_available = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["book_id"]

    def __str__(self) -> str:
        return f"{self.book_id} - {self.title}"


class IssuedBook(models.Model):
    """Tracks a book issued to a student, its due date, return date, and fine."""

    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="issued_books")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="issues")
    issue_date = models.DateField()
    due_date = models.DateField()
    return_date = models.DateField(null=True, blank=True)
    fine_rs = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["due_date"]

    def __str__(self) -> str:
        status = f"Returned {self.return_date}" if self.return_date else "Active"
        return f"{self.student.username} -> {self.book.book_id} ({status})"
