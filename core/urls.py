from django.urls import path
from . import views

urlpatterns = [
    path('warranty-transfer/confirm/<int:transfer_id>/', views.confirm_warranty_transfer, name='confirm_warranty_transfer'),
    path('bill/<int:bill_id>/file/<str:kind>/', views.secure_bill_file, name='secure_bill_file'),
    path('assistant/', views.voice_assistant, name='voice_assistant'),
    path('bill/<int:bill_id>/enhance/', views.enhance_bill_image, name='enhance_bill_image'),
    path('product-reviews/', views.product_reviews, name='product_reviews'),
    path('fake-bill-check/', views.fake_bill_check, name='fake_bill_check'),
    path('warranty-transfer/', views.warranty_transfer, name='warranty_transfer'),
    path('family-vault/', views.family_vault, name='family_vault'),
    path('profile/', views.edit_profile, name='edit_profile'),
    path('warranty-dashboard/', views.warranty_dashboard, name='warranty_dashboard'),
    path('search-bills/', views.search_bills, name='search_bills'),
    path('bill/<int:bill_id>/download-pdf/', views.download_bill_pdf, name='download_bill_pdf'),

    path('warranty-reminders/', views.warranty_reminders, name='reminders'),
    path('claim-letter/', views.claim_generator, name='claim'),
    path('', views.dashboard, name='dashboard'),
    path('register/', views.register, name='register'),
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('add-bill/', views.add_bill, name='add_bill'),
    path('scan-bill/', views.scan_bill, name='scan_bill'),
    path('scam-shield/', views.scam_shield, name='scam'),
    path('repair-advisor/', views.repair_advisor, name='repair'),
    path('delete-bill/<int:bill_id>/', views.delete_bill, name='delete_bill'),
]