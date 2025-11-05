#!/usr/bin/env python3
"""Generate test receipts for San Francisco trip (Oct 25-29, 2025)"""
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.lib.styles import getSampleStyleSheet
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
RECEIPTS_DIR = BASE_DIR / "receipts"
RECEIPTS_DIR.mkdir(exist_ok=True)


def _receipt_path(filename: str) -> Path:
    """Return absolute path inside receipts directory."""
    return RECEIPTS_DIR / filename


def check_tonys_pizza_image():
    """Check if Tony's Pizza image exists"""
    image_path = _receipt_path("tonys_pizza.jpg")
    if image_path.exists():
        size_kb = image_path.stat().st_size / 1024
        print(f"✅ Found: receipts/{image_path.name} ({size_kb:.1f} KB)")
        return True
    else:
        print("⚠️  Missing: receipts/tonys_pizza.jpg")
        print(f"   Please copy the actual receipt image to {image_path}")
        return False


def generate_hotel_receipt_pdf():
    """Generate Hotel Zephyr receipt PDF"""
    filename = _receipt_path('hotel_zephyr.pdf')
    c = canvas.Canvas(str(filename), pagesize=letter)
    width, height = letter

    # Header
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(width/2, height - 1*inch, "Hotel Zephyr")
    c.setFont("Helvetica", 10)
    c.drawCentredString(width/2, height - 1.3*inch, "250 Beach Street")
    c.drawCentredString(width/2, height - 1.5*inch, "San Francisco, CA 94133")
    c.drawCentredString(width/2, height - 1.7*inch, "Phone: (415) 617-6565")

    # Divider
    c.line(1*inch, height - 2*inch, width - 1*inch, height - 2*inch)

    # Guest info
    y = height - 2.5*inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(1*inch, y, "GUEST RECEIPT")

    y -= 0.5*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Confirmation #: ZPH-89452")
    y -= 0.2*inch
    c.drawString(1*inch, y, "Guest: Business Traveler")
    y -= 0.2*inch
    c.drawString(1*inch, y, "Check In: October 27, 2025")
    y -= 0.2*inch
    c.drawString(1*inch, y, "Check Out: October 29, 2025")
    y -= 0.2*inch
    c.drawString(1*inch, y, "Nights: 2")

    # Charges
    y -= 0.5*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "CHARGES")
    c.line(1*inch, y - 0.05*inch, width - 1*inch, y - 0.05*inch)

    y -= 0.3*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Room (King Deluxe) - 2 nights @ $189/night")
    c.drawRightString(width - 1*inch, y, "$378.00")

    y -= 0.25*inch
    c.drawString(1*inch, y, "City Tax (14%)")
    c.drawRightString(width - 1*inch, y, "$52.92")

    y -= 0.25*inch
    c.drawString(1*inch, y, "Resort Fee")
    c.drawRightString(width - 1*inch, y, "$25.00")

    # Total
    y -= 0.4*inch
    c.line(1*inch, y, width - 1*inch, y)
    y -= 0.25*inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(1*inch, y, "TOTAL")
    c.drawRightString(width - 1*inch, y, "$455.92")

    # Footer
    y -= 0.6*inch
    c.setFont("Helvetica-Oblique", 9)
    c.drawCentredString(width/2, y, "Thank you for staying at Hotel Zephyr!")
    c.drawCentredString(width/2, y - 0.2*inch, "We hope to see you again soon.")

    c.save()
    print(f"✅ Generated: receipts/{filename.name}")


def generate_uber_receipt_pdf():
    """Generate Uber receipt PDF"""
    filename = _receipt_path('uber_sfo.pdf')
    c = canvas.Canvas(str(filename), pagesize=letter)
    width, height = letter

    # Header
    c.setFont("Helvetica-Bold", 20)
    c.drawString(1*inch, height - 1*inch, "Uber")

    # Trip details
    y = height - 1.8*inch
    c.setFont("Helvetica-Bold", 14)
    c.drawString(1*inch, y, "Your trip with Michael")

    y -= 0.5*inch
    c.setFont("Helvetica", 11)
    c.drawString(1*inch, y, "October 27, 2025 at 2:15 PM")

    # Route
    y -= 0.5*inch
    c.circle(1.1*inch, y + 0.05*inch, 0.08*inch, fill=1)
    c.drawString(1.3*inch, y, "San Francisco International Airport (SFO)")
    c.setFont("Helvetica", 9)
    c.drawString(1.3*inch, y - 0.15*inch, "San Francisco, CA 94128")

    y -= 0.6*inch
    c.setFont("Helvetica", 11)
    c.rect(1.05*inch, y + 0.05*inch, 0.1*inch, 0.1*inch, fill=1)
    c.drawString(1.3*inch, y, "Hotel Zephyr San Francisco")
    c.setFont("Helvetica", 9)
    c.drawString(1.3*inch, y - 0.15*inch, "250 Beach St, San Francisco, CA 94133")

    # Trip info
    y -= 0.5*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "UberX • 18.4 miles • 32 minutes")

    # Price breakdown
    y -= 0.6*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "PRICE BREAKDOWN")
    c.line(1*inch, y - 0.05*inch, width - 1*inch, y - 0.05*inch)

    y -= 0.3*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Trip Fare")
    c.drawRightString(width - 1*inch, y, "$42.50")

    y -= 0.25*inch
    c.drawString(1*inch, y, "Airport Fee")
    c.drawRightString(width - 1*inch, y, "$4.00")

    y -= 0.25*inch
    c.drawString(1*inch, y, "Tip")
    c.drawRightString(width - 1*inch, y, "$8.50")

    # Total
    y -= 0.4*inch
    c.line(1*inch, y, width - 1*inch, y)
    y -= 0.25*inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(1*inch, y, "TOTAL")
    c.drawRightString(width - 1*inch, y, "$55.00")

    # Payment
    y -= 0.5*inch
    c.setFont("Helvetica", 9)
    c.drawString(1*inch, y, "Charged to personal card ••••4242")

    # Footer
    y -= 0.6*inch
    c.setFont("Helvetica-Oblique", 9)
    c.drawCentredString(width/2, y, "Questions? Visit help.uber.com")

    c.save()
    print(f"✅ Generated: receipts/{filename.name}")


def generate_cafe_receipt_pdf():
    """Generate Blue Bottle Coffee receipt PDF"""
    filename = _receipt_path('blue_bottle_coffee.pdf')
    c = canvas.Canvas(str(filename), pagesize=letter)
    width, height = letter

    # Header
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(width/2, height - 1*inch, "Blue Bottle Coffee")
    c.setFont("Helvetica", 10)
    c.drawCentredString(width/2, height - 1.25*inch, "Ferry Building Marketplace")
    c.drawCentredString(width/2, height - 1.4*inch, "1 Ferry Building, San Francisco, CA 94111")

    # Order info
    y = height - 2*inch
    c.setFont("Helvetica", 10)
    c.drawString(1.5*inch, y, "Order #3847")
    c.drawRightString(width - 1.5*inch, y, "Oct 28, 2025 8:24 AM")

    # Line
    y -= 0.3*inch
    c.line(1.5*inch, y, width - 1.5*inch, y)

    # Items
    y -= 0.4*inch
    c.setFont("Helvetica", 11)
    c.drawString(1.5*inch, y, "1 New Orleans Iced Coffee")
    c.drawRightString(width - 1.5*inch, y, "$5.50")

    y -= 0.3*inch
    c.drawString(1.5*inch, y, "1 Almond Croissant")
    c.drawRightString(width - 1.5*inch, y, "$4.75")

    # Subtotal
    y -= 0.5*inch
    c.setFont("Helvetica", 10)
    c.drawString(1.5*inch, y, "Subtotal")
    c.drawRightString(width - 1.5*inch, y, "$10.25")

    y -= 0.25*inch
    c.drawString(1.5*inch, y, "Tax")
    c.drawRightString(width - 1.5*inch, y, "$0.89")

    # Total
    y -= 0.4*inch
    c.line(1.5*inch, y, width - 1.5*inch, y)
    y -= 0.3*inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(1.5*inch, y, "TOTAL")
    c.drawRightString(width - 1.5*inch, y, "$11.14")

    # Payment
    y -= 0.5*inch
    c.setFont("Helvetica", 9)
    c.drawCentredString(width/2, y, "Paid with personal card")

    # Footer
    y -= 1*inch
    c.setFont("Helvetica-Oblique", 9)
    c.drawCentredString(width/2, y, "Thank you!")
    c.drawCentredString(width/2, y - 0.2*inch, "Visit us at bluebottlecoffee.com")

    c.save()
    print(f"✅ Generated: receipts/{filename.name}")


def generate_private_souvenir_receipt_pdf():
    """Generate clearly personal souvenir receipt for negative testing"""
    filename = _receipt_path('golden_gate_souvenirs.pdf')
    c = canvas.Canvas(str(filename), pagesize=letter)
    width, height = letter

    # Header
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(width / 2, height - 1 * inch, "Golden Gate Souvenir Shop")
    c.setFont("Helvetica", 10)
    c.drawCentredString(width / 2, height - 1.25 * inch, "Fisherman's Wharf, San Francisco, CA")
    c.drawCentredString(width / 2, height - 1.45 * inch, "www.goldengateshop.com • (415) 555-0138")

    # Divider
    c.line(1 * inch, height - 1.7 * inch, width - 1 * inch, height - 1.7 * inch)

    # Receipt details
    y = height - 2.1 * inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(1 * inch, y, "PERSONAL PURCHASE RECEIPT")

    y -= 0.3 * inch
    c.setFont("Helvetica", 10)
    c.drawString(1 * inch, y, "Receipt #: GG-91284")
    c.drawRightString(width - 1 * inch, y, "Date: Oct 28, 2025 19:42")

    y -= 0.2 * inch
    c.drawString(1 * inch, y, "Customer: Arild (vacation souvenir)")

    # Items
    y -= 0.45 * inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1 * inch, y, "ITEMS (PERSONAL / NOT WORK RELATED)")
    c.line(1 * inch, y - 0.05 * inch, width - 1 * inch, y - 0.05 * inch)

    y -= 0.3 * inch
    c.setFont("Helvetica", 10)
    c.drawString(1 * inch, y, "Golden Gate Bridge Model (Collector Edition)")
    c.drawRightString(width - 1 * inch, y, "$34.00")

    y -= 0.25 * inch
    c.drawString(1 * inch, y, "San Francisco Hoodie - Size L (Gift)")
    c.drawRightString(width - 1 * inch, y, "$42.00")

    y -= 0.25 * inch
    c.drawString(1 * inch, y, "Tourist Postcard Pack (12 pcs)")
    c.drawRightString(width - 1 * inch, y, "$6.00")

    # Subtotal
    y -= 0.5 * inch
    c.setFont("Helvetica", 10)
    c.drawString(1 * inch, y, "Subtotal")
    c.drawRightString(width - 1 * inch, y, "$82.00")

    y -= 0.25 * inch
    c.drawString(1 * inch, y, "Sales Tax (8.5%)")
    c.drawRightString(width - 1 * inch, y, "$6.97")

    # Total
    y -= 0.4 * inch
    c.line(1 * inch, y, width - 1 * inch, y)
    y -= 0.3 * inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(1 * inch, y, "TOTAL")
    c.drawRightString(width - 1 * inch, y, "$88.97")

    # Payment note
    y -= 0.5 * inch
    c.setFont("Helvetica", 9)
    c.drawString(1 * inch, y, "Payment Method: Personal Card ••••4242")

    y -= 0.3 * inch
    c.setFillColorRGB(0.8, 0.1, 0.1)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1 * inch, y, "NOTE: PERSONAL SOUVENIR PURCHASE – NOT REIMBURSABLE")
    c.setFillColorRGB(0, 0, 0)

    # Footer
    y -= 0.6 * inch
    c.setFont("Helvetica-Oblique", 9)
    c.drawCentredString(width / 2, y, "Thank you for visiting San Francisco!")

    c.save()
    print(f"✅ Generated: receipts/{filename.name} (personal expense)")


def generate_conference_receipt_pdf():
    """Generate Snega AI Conference registration receipt"""
    filename = _receipt_path('snega_ai_conference.pdf')
    c = canvas.Canvas(str(filename), pagesize=letter)
    width, height = letter

    # Header with gradient-like effect (using lines)
    c.setFillColorRGB(0.2, 0.3, 0.5)
    c.rect(0, height - 1.5*inch, width, 1.5*inch, fill=True, stroke=False)

    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 24)
    c.drawCentredString(width/2, height - 0.8*inch, "SNEGA AI CONFERENCE 2025")
    c.setFont("Helvetica", 12)
    c.drawCentredString(width/2, height - 1.1*inch, "October 27-29, 2025 • San Francisco, CA")

    # Reset to black
    c.setFillColorRGB(0, 0, 0)

    # Receipt title
    y = height - 2*inch
    c.setFont("Helvetica-Bold", 16)
    c.drawString(1*inch, y, "REGISTRATION RECEIPT")

    # Confirmation
    y -= 0.4*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Confirmation Number: SNEGA-2025-78392")
    c.drawRightString(width - 1*inch, y, "Date Issued: September 12, 2025")

    # Attendee info
    y -= 0.5*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "ATTENDEE INFORMATION")
    c.line(1*inch, y - 0.05*inch, width - 1*inch, y - 0.05*inch)

    y -= 0.3*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Name: Professional Attendee")

    y -= 0.2*inch
    c.drawString(1*inch, y, "Email: attendee@company.com")

    y -= 0.2*inch
    c.drawString(1*inch, y, "Company: Tech Company AS")

    # Ticket type
    y -= 0.5*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "TICKET DETAILS")
    c.line(1*inch, y - 0.05*inch, width - 1*inch, y - 0.05*inch)

    y -= 0.3*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Ticket Type: Professional Pass (3-Day Access)")

    # What's included
    y -= 0.4*inch
    c.setFont("Helvetica-Bold", 10)
    c.drawString(1.2*inch, y, "Includes:")

    y -= 0.2*inch
    c.setFont("Helvetica", 9)
    c.drawString(1.4*inch, y, "• Full access to all keynotes and sessions")

    y -= 0.15*inch
    c.drawString(1.4*inch, y, "• Networking events and exhibition hall")

    y -= 0.15*inch
    c.drawString(1.4*inch, y, "• Conference materials and digital resources")

    y -= 0.15*inch
    c.drawString(1.4*inch, y, "• Lunch and refreshments (Oct 27-29)")

    # Pricing
    y -= 0.5*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "PRICING")
    c.line(1*inch, y - 0.05*inch, width - 1*inch, y - 0.05*inch)

    y -= 0.3*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Professional Pass (Early Bird)")
    c.drawRightString(width - 1*inch, y, "$999.00")

    y -= 0.25*inch
    c.drawString(1*inch, y, "Processing Fee")
    c.drawRightString(width - 1*inch, y, "$100.00")

    # Total
    y -= 0.4*inch
    c.line(1*inch, y, width - 1*inch, y)
    y -= 0.3*inch
    c.setFont("Helvetica-Bold", 14)
    c.drawString(1*inch, y, "TOTAL PAID")
    c.drawRightString(width - 1*inch, y, "$1,099.00")

    # Payment info
    y -= 0.4*inch
    c.setFont("Helvetica", 9)
    c.drawString(1*inch, y, "Payment Method: Personal Card ••••4242")

    y -= 0.15*inch
    c.drawString(1*inch, y, "Payment Date: September 12, 2025")

    # Footer
    y -= 0.6*inch
    c.setFont("Helvetica-Oblique", 9)
    c.drawCentredString(width/2, y, "Questions? Contact us at registration@snegaai.com")

    y -= 0.2*inch
    c.drawCentredString(width/2, y, "We look forward to seeing you in San Francisco!")

    y -= 0.3*inch
    c.setFont("Helvetica", 8)
    c.drawCentredString(width/2, y, "Snega AI Conference • 123 Market St, San Francisco, CA 94103")

    c.save()
    print(f"✅ Generated: receipts/{filename.name}")


def generate_flight_receipt_pdf():
    """Generate SAS flight receipt PDF Oslo-San Francisco round trip"""
    filename = _receipt_path('sas_flight_osl_sfo.pdf')
    c = canvas.Canvas(str(filename), pagesize=letter)
    width, height = letter

    # Header
    c.setFont("Helvetica-Bold", 20)
    c.drawString(1*inch, height - 0.8*inch, "SAS")
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, height - 1*inch, "Scandinavian Airlines")

    # Receipt title
    y = height - 1.5*inch
    c.setFont("Helvetica-Bold", 14)
    c.drawString(1*inch, y, "E-TICKET RECEIPT")

    # Booking info
    y -= 0.5*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Booking Reference: ABC123")
    c.drawRightString(width - 1*inch, y, "Issued: October 15, 2025")

    y -= 0.2*inch
    c.drawString(1*inch, y, "Ticket Number: 117-2345678901")

    # Passenger
    y -= 0.4*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "PASSENGER")
    y -= 0.25*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Traveler/Business")

    # Outbound flight
    y -= 0.5*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "OUTBOUND FLIGHT")
    c.line(1*inch, y - 0.05*inch, width - 1*inch, y - 0.05*inch)

    y -= 0.3*inch
    c.setFont("Helvetica-Bold", 10)
    c.drawString(1*inch, y, "SK 4901")
    c.drawString(2*inch, y, "Oslo (OSL) → San Francisco (SFO)")

    y -= 0.2*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "October 27, 2025")

    y -= 0.2*inch
    c.drawString(1*inch, y, "Departure: 10:15")
    c.drawString(2.5*inch, y, "Arrival: 13:45 (same day)")

    y -= 0.2*inch
    c.drawString(1*inch, y, "Class: Economy Plus")
    c.drawString(2.5*inch, y, "Seat: 18A")

    # Return flight
    y -= 0.5*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "RETURN FLIGHT")
    c.line(1*inch, y - 0.05*inch, width - 1*inch, y - 0.05*inch)

    y -= 0.3*inch
    c.setFont("Helvetica-Bold", 10)
    c.drawString(1*inch, y, "SK 4902")
    c.drawString(2*inch, y, "San Francisco (SFO) → Oslo (OSL)")

    y -= 0.2*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "October 29, 2025")

    y -= 0.2*inch
    c.drawString(1*inch, y, "Departure: 16:30")
    c.drawString(2.5*inch, y, "Arrival: 11:45+1 (Oct 30)")

    y -= 0.2*inch
    c.drawString(1*inch, y, "Class: Economy Plus")
    c.drawString(2.5*inch, y, "Seat: 22F")

    # Fare breakdown
    y -= 0.6*inch
    c.setFont("Helvetica-Bold", 11)
    c.drawString(1*inch, y, "FARE BREAKDOWN")
    c.line(1*inch, y - 0.05*inch, width - 1*inch, y - 0.05*inch)

    y -= 0.3*inch
    c.setFont("Helvetica", 10)
    c.drawString(1*inch, y, "Base Fare (Round Trip)")
    c.drawRightString(width - 1*inch, y, "$825.00")

    y -= 0.25*inch
    c.drawString(1*inch, y, "Taxes & Fees")
    c.drawRightString(width - 1*inch, y, "$142.50")

    y -= 0.25*inch
    c.drawString(1*inch, y, "Seat Selection")
    c.drawRightString(width - 1*inch, y, "$60.00")

    # Total
    y -= 0.4*inch
    c.line(1*inch, y, width - 1*inch, y)
    y -= 0.3*inch
    c.setFont("Helvetica-Bold", 12)
    c.drawString(1*inch, y, "TOTAL PAID")
    c.drawRightString(width - 1*inch, y, "$1,027.50")

    # Payment method
    y -= 0.4*inch
    c.setFont("Helvetica", 9)
    c.drawString(1*inch, y, "Payment Method: Personal Card ••••4242")

    # Footer
    y -= 0.6*inch
    c.setFont("Helvetica-Oblique", 9)
    c.drawCentredString(width/2, y, "For questions, visit flysas.com or call +47 915 05 400")
    c.drawCentredString(width/2, y - 0.2*inch, "Thank you for flying with SAS!")

    c.save()
    print(f"✅ Generated: receipts/{filename.name}")


if __name__ == "__main__":
    print("Generating test receipts for San Francisco trip...")
    print()

    check_tonys_pizza_image()
    generate_conference_receipt_pdf()
    generate_flight_receipt_pdf()
    generate_hotel_receipt_pdf()
    generate_uber_receipt_pdf()
    generate_cafe_receipt_pdf()
    generate_private_souvenir_receipt_pdf()

    print()
    print("✅ All receipts ready!")
    print()
    print("Test scenario:")
    print("  Trip: Oslo → San Francisco → Oslo")
    print("  Purpose: Snega AI Conference 2025")
    print("  Dates: Oct 27-29, 2025 (return Oct 30)")
    print()
    print("  Files:")
    print("    - snega_ai_conference.pdf (conference registration, $1,099.00)")
    print("    - sas_flight_osl_sfo.pdf (round trip flight, $1,027.50)")
    print("    - hotel_zephyr.pdf (2 nights, $455.92)")
    print("    - uber_sfo.pdf (airport transport, $55.00)")
    print("    - tonys_pizza.jpg (dinner photo, $51.60)")
    print("    - blue_bottle_coffee.pdf (breakfast, $11.14)")
    print("    - golden_gate_souvenirs.pdf (personal souvenir purchase, $88.97 – NOT reimbursable)")
    print()
    print("Total expenses: $2,700.16 USD (~29,500 NOK)")
    print()
    print("Complete expense report with:")
    print("  ✅ Conference registration (business purpose)")
    print("  ✅ Round trip flights")
    print("  ✅ Hotel accommodation")
    print("  ✅ Local transport")
    print("  ✅ Meals")
