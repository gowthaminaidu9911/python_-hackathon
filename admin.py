"""Django admin registrations for Campus Library Desk."""

from django.contrib import admin
from desk.models import Book, IssuedBook, LibraryProfile

admin.site.register(LibraryProfile)
admin.site.register(Book)
admin.site.register(IssuedBook)
