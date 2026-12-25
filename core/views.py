import pytesseract
import os
pytesseract.pytesseract.tesseract_cmd = os.environ.get("TESSERACT_CMD", "tesseract")
from PIL import Image, ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True

from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.utils import timezone
from .models import Bill, UserProfile, ScamReport, RepairAdvice, Review, ClaimLetter
from datetime import timedelta
from .ocr_utils import extract_bill_details

def register(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        language = request.POST.get('language', 'en')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already exists')
        else:
            user = User.objects.create_user(username=username, password=password)
            UserProfile.objects.create(user=user, language=language)
            login(request, user)
            return redirect('dashboard')

    return render(request, 'core/register.html')

def user_login(request):
    if request.method == 'POST':
        user = authenticate(
            request,
            username=request.POST.get('username'),
            password=request.POST.get('password')
        )
        if user:
            login(request, user)
            return redirect('dashboard')
        messages.error(request, 'Invalid username or password')

    return render(request, 'core/login.html')

def user_logout(request):
    logout(request)
    return redirect('login')

@login_required
def dashboard(request):
    bills = Bill.objects.filter(user=request.user).order_by('-created_at')
    today = timezone.localdate()

    active = bills.filter(warranty_expiry__gte=today).count()
    expired = bills.filter(warranty_expiry__lt=today).count()
    expiring = bills.filter(
        warranty_expiry__gte=today,
        warranty_expiry__lte=today + timedelta(days=30)
    ).count()

    return render(request, 'core/dashboard.html', {
        'bills': bills[:5],
        'total': bills.count(),
        'active': active,
        'expired': expired,
        'expiring': expiring,
    })


@login_required
def scan_bill(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)

    uploaded_image = request.FILES.get("original_image")

    if not uploaded_image:
        return JsonResponse(
            {"error": "Please select a bill image."},
            status=400
        )

    try:
        image = Image.open(uploaded_image).convert("RGB")
        text = pytesseract.image_to_string(image, lang="eng")
        details = extract_bill_details(text)

        return JsonResponse({
            "success": True,
            "details": details,
            "extracted_text": text
        })

    except Exception as error:
        return JsonResponse({"error": str(error)}, status=400)


@login_required
def add_bill(request):
    from .models import FamilyMember

    memberships = FamilyMember.objects.filter(user=request.user)

    if memberships.exists() and not memberships.filter(
        permission__in=["upload", "manage"]
    ).exists():
        messages.error(request, "You do not have permission to upload bills.")
        return redirect("family_vault")
    if request.method == 'POST':
        uploaded_image = request.FILES.get('original_image')
        extracted_text = ''

        if uploaded_image:
            try:
                image = Image.open(uploaded_image)
                extracted_text = pytesseract.image_to_string(
                    image,
                    lang='eng'
                )
                uploaded_image.seek(0)
            except Exception as e:
                messages.error(request, f'OCR could not read this image: {e}')

        bill = Bill(
            user=request.user,
            product_name=request.POST.get('product_name'),
            brand=request.POST.get('brand', ''),
            shop_name=request.POST.get('shop_name', ''),
            purchase_date=request.POST.get('purchase_date'),
            price=request.POST.get('price'),
            serial_number=request.POST.get('serial_number', ''),
            category=request.POST.get('category', ''),
            warranty_months=request.POST.get('warranty_months') or 0,
            original_image=uploaded_image,
            ocr_text=extracted_text
        )
        bill.save()

        if bill.warranty_expiry:
            from .models import WarrantyReminder
            from datetime import timedelta

            for days in [30, 7, 1]:
                reminder_date = bill.warranty_expiry - timedelta(days=days)

                if reminder_date >= bill.purchase_date:
                    WarrantyReminder.objects.get_or_create(
                        bill=bill,
                        days_before=days,
                        defaults={"reminder_date": reminder_date}
                    )
        messages.success(request, 'Bill saved successfully! Text extraction completed.')
        return redirect('dashboard')

    return render(request, 'core/add_bill.html')

@login_required
def scam_shield(request):
    result = ''
    if request.method == 'POST':
        message = request.POST.get('message', '')
        billcare_words = ['pay now', 'renew warranty', 'urgent payment',
                          'click here', '₹999', 'payment required']
        suspicious = any(word in message.lower() for word in billcare_words)
        result = (
            'Warning: This message contains suspicious signs. Verify with the official brand.'
            if suspicious else
            'No obvious warning signs detected. This does not prove the message is genuine.'
        )
        ScamReport.objects.create(
            user=request.user, message=message, warning=result
        )

    return render(request, 'core/scam.html', {'result': result})

@login_required
def repair_advisor(request):
    result = ''
    if request.method == 'POST':
        price = float(request.POST.get('purchase_price'))
        repair = float(request.POST.get('repair_cost'))
        warranty = request.POST.get('warranty_status')

        if warranty == 'Active':
            result = 'Check warranty service first before paying for repairs.'
        elif repair < price * 0.4:
            result = 'Repair may be economical. Compare service quality and replacement options.'
        else:
            result = 'Compare replacement options and repair costs before deciding.'

        RepairAdvice.objects.create(
            user=request.user,
            product_name=request.POST.get('product_name'),
            product_age=int(request.POST.get('product_age')),
            purchase_price=price,
            repair_cost=repair,
            warranty_status=warranty,
            recommendation=result
        )

    return render(request, 'core/repair.html', {'result': result})

@login_required
def delete_bill(request, bill_id):
    from django.shortcuts import get_object_or_404

    if request.method != "POST":
        return redirect("dashboard")

    bill = get_object_or_404(
        Bill,
        id=bill_id,
        user=request.user
    )

    bill.delete()
    messages.success(request, "Bill deleted successfully.")
    return redirect("dashboard")

@login_required

@login_required
def warranty_reminders(request):
    from datetime import timedelta
    from .models import WarrantyReminder

    today = timezone.localdate()

    # Stored reminders belonging only to the logged-in user's bills
    stored = WarrantyReminder.objects.filter(
        bill__user=request.user,
        reminder_date__lte=today
    ).select_related("bill").order_by("reminder_date")

    due_reminders = []
    for reminder in stored:
        due_reminders.append({
            "bill": reminder.bill,
            "days": (reminder.bill.warranty_expiry - today).days,
            "days_before": reminder.days_before,
            "alert": True,
            "due": True,
        })

    # Upcoming warranty expiries
    bills = Bill.objects.filter(
        user=request.user,
        warranty_expiry__gt=today,
        warranty_expiry__lte=today + timedelta(days=30)
    ).order_by("warranty_expiry")

    upcoming = []
    for bill in bills:
        days = (bill.warranty_expiry - today).days
        upcoming.append({
            "bill": bill,
            "days": days,
            "alert": days in [30, 7, 1],
            "due": False,
        })

    return render(request, "core/reminders.html", {
        "reminders": due_reminders + upcoming,
        "due_reminders": due_reminders,
        "upcoming": upcoming,
    })

@login_required
def claim_generator(request):
    bills = Bill.objects.filter(user=request.user)
    letter = ''

    if request.method == 'POST':
        bill = bills.filter(id=request.POST.get('bill_id')).first()
        problem = request.POST.get('problem', '')
        language = request.POST.get('language', 'en')

        if bill and problem:
            if language == 'ta':
                letter = f"""???????: ????????????? ???? ???????

??????: ?????????????? ???? ????????? ????????????? ????????

???? {bill.product_name} ???? ????????? {bill.shop_name} ??????? {bill.purchase_date} ????? ??????????.
????????: {bill.brand}
??????? ???: {bill.serial_number}
???????? ?????? ????: {bill.warranty_expiry}

??????????? ???? ?????????: {problem}

?????????? ???? ?????? ??????????? ???????? ?????? ?????????.

?????."""
            else:
                letter = f"""To: Customer Support Manager

Subject: Request for Warranty Service

I purchased {bill.product_name} from {bill.shop_name} on {bill.purchase_date}.

Brand: {bill.brand}
Serial Number: {bill.serial_number}
Warranty Expiry: {bill.warranty_expiry}

Product Problem:
{problem}

I request you to kindly inspect the product and provide the applicable warranty service.

Thank you,
Customer"""

            ClaimLetter.objects.create(
                user=request.user,
                bill=bill,
                problem=problem,
                language=language,
                letter=letter
            )

    return render(request, 'core/claim.html', {
        'bills': bills,
        'letter': letter
    })


@login_required
def download_bill_pdf(request, bill_id):
    from django.shortcuts import get_object_or_404
    from django.http import HttpResponse
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import inch
    from xml.sax.saxutils import escape
    from io import BytesIO

    bill = get_object_or_404(Bill, id=bill_id, user=request.user)

    buffer = BytesIO()
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="BillCare-Bill-{bill.id}.pdf"'

    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("BillCare - Digital Bill Copy", styles["Title"]),
        Spacer(1, 15),
    ]

    rows = [["Bill Information", "Details"]]
    fields = [
        ("Product", bill.product_name),
        ("Brand", bill.brand),
        ("Shop", bill.shop_name),
        ("Purchase Date", bill.purchase_date),
        ("Price", f"Rs. {bill.price}"),
        ("Serial Number", bill.serial_number),
        ("Category", bill.category),
        ("Warranty", f"{bill.warranty_months} months"),
        ("Warranty Expiry", bill.warranty_expiry or "Not available"),
        ("Bill ID", bill.id),
    ]

    for label, value in fields:
        rows.append([label, escape(str(value or "Not provided"))])

    table = Table(rows, colWidths=[150, 330])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173B57")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(table)

    if bill.original_image:
        try:
            story += [
                Spacer(1, 20),
                Paragraph("Original Uploaded Bill", styles["Heading2"]),
                Image(bill.original_image.path, width=5.5*inch, height=6.5*inch, kind="proportional")
            ]
        except Exception:
            pass

    doc.build(story)
    response.write(buffer.getvalue())
    buffer.close()
    return response


@login_required
def search_bills(request):
    from django.db.models import Q

    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()

    bills = Bill.objects.filter(user=request.user)

    if query:
        bills = bills.filter(
            Q(product_name__icontains=query) |
            Q(brand__icontains=query) |
            Q(shop_name__icontains=query) |
            Q(serial_number__icontains=query) |
            Q(category__icontains=query)
        )

    if category:
        bills = bills.filter(category__iexact=category)

    categories = (
        Bill.objects.filter(user=request.user)
        .exclude(category="")
        .values_list("category", flat=True)
        .distinct()
    )

    return render(request, "core/search.html", {
        "bills": bills,
        "query": query,
        "category": category,
        "categories": categories,
    })


@login_required
def warranty_dashboard(request):
    from datetime import timedelta
    from django.utils import timezone

    today = timezone.localdate()
    bills = Bill.objects.filter(user=request.user).exclude(warranty_expiry=None)

    active = bills.filter(warranty_expiry__gte=today)
    expired = bills.filter(warranty_expiry__lt=today)
    upcoming = active.filter(
        warranty_expiry__lte=today + timedelta(days=30)
    )

    notifications = []
    for bill in upcoming:
        days = (bill.warranty_expiry - today).days
        notifications.append({
            "bill": bill,
            "days": days,
            "message": f"{bill.product_name} warranty expires in {days} days."
        })

    return render(request, "core/warranty_dashboard.html", {
        "active": active,
        "expired": expired,
        "upcoming": upcoming,
        "notifications": notifications,
    })


@login_required
def edit_profile(request):
    profile, created = UserProfile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        request.user.first_name = request.POST.get("first_name", "").strip()
        request.user.email = request.POST.get("email", "").strip()
        request.user.save()

        profile.phone = request.POST.get("phone", "").strip()
        profile.save()

        messages.success(request, "Profile updated successfully.")
        return redirect("edit_profile")

    return render(request, "core/profile.html", {"profile": profile})



@login_required
def family_vault(request):
    from .models import Family, FamilyMember

    membership = FamilyMember.objects.filter(
        user=request.user
    ).select_related("family").first()

    if membership:
        family = membership.family
    else:
        family = Family.objects.filter(owner=request.user).first()
        if not family:
            family = Family.objects.create(
                owner=request.user,
                name=f"{request.user.username}'s Family"
            )

        membership, _ = FamilyMember.objects.get_or_create(
            family=family,
            user=request.user,
            defaults={"permission": "manage"}
        )

    is_owner = family.owner_id == request.user.id

    if request.method == "POST":
        if not is_owner and membership.permission != "manage":
            messages.error(request, "Only the family owner can manage members.")
            return redirect("family_vault")

        action = request.POST.get("action")

        if action == "add_member":
            username = request.POST.get("username", "").strip()
            member_user = User.objects.filter(username=username).first()

            if not member_user or member_user == request.user:
                messages.error(request, "Invalid family member.")
            else:
                FamilyMember.objects.get_or_create(
                    family=family,
                    user=member_user,
                    defaults={"permission": "view"}
                )
                messages.success(request, "Family member added.")

        elif action == "permissions":
            member = FamilyMember.objects.filter(
                id=request.POST.get("member_id"),
                family=family
            ).exclude(user=request.user).first()

            permission = request.POST.get("permission")

            if member and permission in ["view", "upload", "manage"]:
                member.permission = permission
                member.save(update_fields=["permission"])
                messages.success(request, "Permission updated.")
            else:
                messages.error(request, "Invalid permission request.")

        return redirect("family_vault")

    members = FamilyMember.objects.filter(
        family=family
    ).select_related("user")

    member_ids = FamilyMember.objects.filter(
        family=family
    ).values_list("user_id", flat=True)

    shared_bills = Bill.objects.filter(
        user_id__in=member_ids
    ).distinct().order_by("-created_at")

    return render(request, "core/family_vault.html", {
        "family": family,
        "members": members,
        "shared_bills": shared_bills,
        "is_owner": is_owner,
        "my_permission": membership.permission
    })

@login_required
def warranty_transfer(request):
    from .models import WarrantyTransfer

    if request.method == "POST":
        bill = Bill.objects.filter(
            id=request.POST.get("bill_id"),
            user=request.user
        ).first()

        if bill:
            WarrantyTransfer.objects.create(
                bill=bill,
                seller=request.user,
                buyer_name=request.POST.get("buyer_name", "").strip(),
                buyer_email=request.POST.get("buyer_email", "").strip()
            )
            messages.success(request, "Warranty transfer request created.")
            return redirect("warranty_transfer")

        messages.error(request, "Select a valid bill.")

    transfers = WarrantyTransfer.objects.filter(
        seller=request.user
    ).select_related("bill")

    bills = Bill.objects.filter(user=request.user)

    return render(request, "core/warranty_transfer.html", {
        "transfers": transfers,
        "bills": bills
    })


@login_required
def fake_bill_check(request):
    from .models import BillCheck
    import re

    results = BillCheck.objects.filter(user=request.user).select_related("bill")

    if request.method == "POST":
        bill = Bill.objects.filter(
            id=request.POST.get("bill_id"), user=request.user
        ).first()

        if bill:
            warnings = []
            text = bill.ocr_text or ""

            if not text.strip():
                warnings.append("No readable OCR text was extracted.")
            if not bill.original_image:
                warnings.append("Original bill image is missing.")
            if not bill.purchase_date:
                warnings.append("Purchase date is missing.")
            if bill.price is None or bill.price <= 0:
                warnings.append("Bill amount is missing or invalid.")
            if text and len(text.strip()) < 30:
                warnings.append("Very little text was detected.")

            result = (
                "Review recommended: " + "; ".join(warnings)
                if warnings else
                "Basic checks passed. This does not prove that the bill is genuine."
            )

            BillCheck.objects.create(
                user=request.user, bill=bill, result=result
            )
            messages.success(request, result)
        else:
            messages.error(request, "Bill not found.")

        return redirect("fake_bill_check")

    return render(request, "core/fake_bill_check.html", {
        "bills": Bill.objects.filter(user=request.user),
        "results": results
    })


@login_required
def product_reviews(request):
    from .models import Review
    from django.db.models import Avg, Count

    if request.method == "POST":
        bill = Bill.objects.filter(
            id=request.POST.get("bill_id"),
            user=request.user
        ).first()

        if not bill:
            messages.error(request, "Only your saved purchases can be reviewed.")
            return redirect("product_reviews")

        try:
            rating = int(request.POST.get("rating", 3))
            if rating < 1 or rating > 5:
                raise ValueError
        except ValueError:
            messages.error(request, "Choose a rating from 1 to 5.")
            return redirect("product_reviews")

        Review.objects.update_or_create(
            user=request.user,
            bill=bill,
            defaults={
                "brand": bill.brand or "Unknown",
                "product": bill.product_name,
                "experience": request.POST.get("experience", "").strip(),
                "service_centre": request.POST.get("service_centre", "").strip(),
                "rating": rating
            }
        )
        messages.success(request, "Verified-purchase review saved.")
        return redirect("product_reviews")

    reviews = Review.objects.select_related("user", "bill").filter(
        bill__isnull=False
    ).order_by("-created_at")

    return render(request, "core/product_reviews.html", {
        "bills": Bill.objects.filter(user=request.user),
        "reviews": reviews,
        "rating_summary": reviews.aggregate(average=Avg("rating"), total=Count("id"))
    })


@login_required
def enhance_bill_image(request, bill_id):
    from PIL import Image, ImageEnhance, ImageFilter
    from django.shortcuts import get_object_or_404
    from io import BytesIO
    from django.core.files.base import ContentFile

    bill = get_object_or_404(Bill, id=bill_id, user=request.user)

    if request.method == "POST" and bill.original_image:
        image = Image.open(bill.original_image).convert("RGB")
        image = ImageEnhance.Contrast(image).enhance(1.4)
        image = ImageEnhance.Sharpness(image).enhance(1.5)
        image = image.filter(ImageFilter.UnsharpMask(radius=2, percent=120))
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=92)
        bill.enhanced_image.save(
            f"enhanced_bill_{bill.id}.jpg",
            ContentFile(buffer.getvalue()),
            save=True
        )
        messages.success(request, "Enhanced copy saved. Your original bill is preserved.")
        return redirect("dashboard")

    return render(request, "core/enhance_bill.html", {"bill": bill})



@login_required
def voice_assistant(request):
    profile, created = UserProfile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        language = request.POST.get("language", "en")
        if language in ["en", "ta"]:
            profile.language = language
            profile.save(update_fields=["language"])

    return render(request, "core/voice_assistant.html", {
        "language": profile.language
    })



@login_required
def secure_bill_file(request, bill_id, kind):
    from django.shortcuts import get_object_or_404
    from django.http import FileResponse, Http404
    from .models import FamilyMember

    bill = get_object_or_404(Bill, id=bill_id)

    if bill.user_id != request.user.id:
        memberships = FamilyMember.objects.filter(
            user=request.user,
            permission__in=["view", "upload", "manage"]
        )

        allowed = any(
            FamilyMember.objects.filter(
                family=m.family,
                user=bill.user
            ).exists()
            for m in memberships
        )

        if not allowed:
            raise Http404("Document not found")

    if kind == "original":
        document = bill.original_image
    elif kind == "enhanced":
        document = bill.enhanced_image
    else:
        raise Http404("Invalid document type")

    if not document:
        raise Http404("Document not found")

    document.open("rb")
    return FileResponse(document, as_attachment=False)

@login_required
def confirm_warranty_transfer(request, transfer_id):
    from django.shortcuts import get_object_or_404
    from .models import WarrantyTransfer

    transfer = get_object_or_404(
        WarrantyTransfer,
        id=transfer_id,
        buyer_email__iexact=request.user.email,
        confirmed=False
    )

    if request.method == "POST":
        transfer.buyer_user = request.user
        transfer.confirmed = True
        transfer.save(update_fields=["buyer_user", "confirmed"])

        transfer.bill.user = request.user
        transfer.bill.save(update_fields=["user"])

        messages.success(request, "Warranty ownership transferred successfully.")
        return redirect("dashboard")

    return render(request, "core/confirm_transfer.html", {
        "transfer": transfer
    })
