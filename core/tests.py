
from datetime import date
from io import BytesIO

from PIL import Image
from django.test import TestCase
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from .models import Bill


class BillCareTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            password="TestPassword123"
        )
        self.other = User.objects.create_user(
            username="otheruser",
            password="TestPassword123"
        )

        image_buffer = BytesIO()
        Image.new("RGB", (100, 100), "white").save(
            image_buffer, format="PNG"
        )

        self.bill = Bill.objects.create(
            user=self.user,
            product_name="Laptop",
            brand="HP",
            shop_name="Test Shop",
            purchase_date=date(2026, 1, 15),
            price=50000,
            category="Electronics",
            warranty_months=12,
            original_image=SimpleUploadedFile(
                "bill.png",
                image_buffer.getvalue(),
                content_type="image/png"
            )
        )

    def test_login_required_for_dashboard(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)

    def test_user_can_login(self):
        result = self.client.login(
            username="testuser",
            password="TestPassword123"
        )
        self.assertTrue(result)

    def test_search_finds_own_bill(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("search_bills"),
            {"q": "Laptop"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Laptop")

    def test_search_does_not_show_other_users_bills(self):
        self.client.force_login(self.other)
        response = self.client.get(
            reverse("search_bills"),
            {"q": "Laptop"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<td>Laptop</td>")

    def test_other_user_cannot_access_bill_file(self):
        self.client.force_login(self.other)
        response = self.client.get(
            reverse(
                "secure_bill_file",
                args=[self.bill.id, "original"]
            )
        )
        self.assertEqual(response.status_code, 404)

    def test_warranty_expiry_uses_calendar_months(self):
        self.assertEqual(
            self.bill.warranty_expiry,
            date(2027, 1, 15)
        )

    def test_other_user_cannot_download_bill_pdf(self):
        self.client.force_login(self.other)
        response = self.client.get(
            reverse("download_bill_pdf", args=[self.bill.id])
        )
        self.assertEqual(response.status_code, 404)

