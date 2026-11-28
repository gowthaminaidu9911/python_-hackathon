"""Automated tests for Campus Library Desk (Django)."""

from datetime import date, timedelta
from django.test import TestCase
from django.urls import reverse

from desk.management.commands.seed_library import seed_demo_data
from desk.models import IssuedBook
from desk.rules import calculate_due_date, calculate_fine
from desk.views import FAILED_LOGIN_ATTEMPTS


class LibraryRulesTests(TestCase):
    """Unit tests for pure library business rules."""

    def test_due_date_is_seven_days_after_issue(self):
        self.assertEqual(calculate_due_date(date(2026, 11, 1)), date(2026, 11, 8))

    def test_fine_calculation_and_cap(self):
        due_dt = date(2026, 11, 8)
        self.assertEqual(calculate_fine(due_dt, date(2026, 11, 8)), 0)
        self.assertEqual(calculate_fine(due_dt, date(2026, 11, 11)), 6)
        self.assertEqual(calculate_fine(due_dt, date(2026, 12, 18)), 50)


class CampusLibraryDjangoTests(TestCase):
    """Integration tests covering auth, catalogue, issuing, returning, and dashboards."""

    def setUp(self):
        FAILED_LOGIN_ATTEMPTS.clear()
        seed_demo_data()

    def test_protected_routes_require_login(self):
        resp = self.client.get(reverse("catalogue"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp.url)

    def test_blocks_login_after_three_failed_attempts(self):
        for _ in range(2):
            resp = self.client.post(
                reverse("login"), {"username": "student2", "password": "wrong"}
            )
            self.assertEqual(resp.status_code, 401)

        third = self.client.post(
            reverse("login"), {"username": "student2", "password": "wrong"}
        )
        self.assertEqual(third.status_code, 403)
        self.assertContains(third, "Login blocked after 3 failed attempts", status_code=403)

        fourth = self.client.post(
            reverse("login"), {"username": "student2", "password": "stu123"}
        )
        self.assertEqual(fourth.status_code, 403)

    def test_catalogue_shows_not_available_for_zero_copies(self):
        self.client.login(username="student2", password="stu123")
        resp = self.client.get(reverse("catalogue"))
        self.assertContains(resp, "BK103")
        self.assertContains(resp, "Not available")

    def test_issue_limits_and_duplicate_prevention(self):
        self.client.login(username="student2", password="stu123")

        resp1 = self.client.post(reverse("issue_book", args=["BK101"]), follow=True)
        self.assertContains(resp1, "Issued &#x27;Python Crash Course&#x27;")

        dup = self.client.post(reverse("issue_book", args=["BK101"]), follow=True)
        self.assertContains(dup, "already issued this book")

        self.client.post(reverse("issue_book", args=["BK104"]), follow=True)
        self.client.post(reverse("issue_book", args=["BK106"]), follow=True)

        fourth = self.client.post(reverse("issue_book", args=["BK105"]), follow=True)
        self.assertContains(fourth, "maximum limit of 3 issued books")

    def test_return_book_and_fine_calculation(self):
        self.client.login(username="student2", password="stu123")
        self.client.post(reverse("issue_book", args=["BK101"]), follow=True)

        loan = IssuedBook.objects.get(student__username="student2", book__book_id="BK101")
        late_return = (date.today() + timedelta(days=10)).isoformat()
        resp = self.client.post(
            reverse("return_book", args=[loan.id]),
            {"return_date": late_return},
            follow=True,
        )
        self.assertContains(resp, "Late-return fine: Rs. 6")

    def test_dashboards_and_logout(self):
        self.client.login(username="student1", password="stu123")
        stu_dash = self.client.get(reverse("student_dashboard"))
        self.assertContains(stu_dash, "Overdue")

        self.client.post(reverse("logout"))
        after_logout = self.client.get(reverse("student_dashboard"))
        self.assertEqual(after_logout.status_code, 302)

        self.client.login(username="librarian", password="lib123")
        lib_dash = self.client.get(reverse("librarian_dashboard"))
        self.assertContains(lib_dash, "Aarav Kumar")
        self.assertContains(lib_dash, "Clean Code")

    def test_student_registration_and_login(self):
        reg_resp = self.client.post(
            reverse("register"),
            {"full_name": "Rohan Verma", "username": "student3", "password": "pass123"},
            follow=True,
        )
        self.assertContains(reg_resp, "Account created for Rohan Verma")

        login_resp = self.client.post(
            reverse("login"),
            {"username": "student3", "password": "pass123"},
            follow=True,
        )
        self.assertContains(login_resp, "Book Catalogue")
