
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import date, timedelta

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    language = models.CharField(max_length=10, default='en')
    phone = models.CharField(max_length=15, blank=True)

    def __str__(self):
        return self.user.username

class Family(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)

class FamilyMember(models.Model):
    family = models.ForeignKey(Family, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    permission = models.CharField(max_length=20, default='view')

class Bill(models.Model):
    ocr_text = models.TextField(blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    product_name = models.CharField(max_length=200)
    brand = models.CharField(max_length=100, blank=True)
    shop_name = models.CharField(max_length=200, blank=True)
    purchase_date = models.DateField()
    price = models.DecimalField(max_digits=12, decimal_places=2)
    serial_number = models.CharField(max_length=100, blank=True)
    category = models.CharField(max_length=100, blank=True)
    original_image = models.ImageField(upload_to='bills/')
    enhanced_image = models.ImageField(upload_to='bills/enhanced/', blank=True, null=True)
    warranty_months = models.PositiveIntegerField(default=0)
    warranty_expiry = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if isinstance(self.purchase_date, str):
            self.purchase_date = date.fromisoformat(self.purchase_date)

        self.warranty_months = int(self.warranty_months or 0)

        if self.purchase_date and self.warranty_months:
            import calendar

            total_months = self.purchase_date.month - 1 + self.warranty_months
            year = self.purchase_date.year + total_months // 12
            month = total_months % 12 + 1
            day = min(
                self.purchase_date.day,
                calendar.monthrange(year, month)[1]
            )

            self.warranty_expiry = date(year, month, day)

        super().save(*args, **kwargs)

    def __str__(self):
        return self.product_name

class WarrantyReminder(models.Model):
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE)
    reminder_date = models.DateField()
    days_before = models.PositiveIntegerField()

class ClaimLetter(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE)
    problem = models.TextField()
    language = models.CharField(max_length=10, default='en')
    letter = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class WarrantyTransfer(models.Model):
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE)
    seller = models.ForeignKey(User, on_delete=models.CASCADE)
    buyer_name = models.CharField(max_length=100)
    buyer_email = models.EmailField()
    buyer_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="received_transfers")
    confirmed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

class ScamReport(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    message = models.TextField()
    warning = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class RepairAdvice(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    product_name = models.CharField(max_length=200)
    product_age = models.PositiveIntegerField()
    purchase_price = models.DecimalField(max_digits=12, decimal_places=2)
    repair_cost = models.DecimalField(max_digits=12, decimal_places=2)
    warranty_status = models.CharField(max_length=50)
    recommendation = models.TextField(blank=True)

class Review(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    bill = models.ForeignKey(Bill, on_delete=models.SET_NULL, null=True, blank=True)
    brand = models.CharField(max_length=100)
    product = models.CharField(max_length=100)
    service_centre = models.CharField(max_length=200, blank=True)
    experience = models.TextField()
    rating = models.PositiveIntegerField(default=3)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'bill')

class BillCheck(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE)
    result = models.TextField(blank=True)
    checked_at = models.DateTimeField(auto_now_add=True)
