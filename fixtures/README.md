# Test Fixtures for Reiseregning Agent

This directory contains test data for the expense report agent.

## Test Scenario

**Trip:** Oslo → San Francisco → Oslo (Round Trip)
**Dates:** October 27-29, 2025 (return Oct 30)
**Purpose:** Attending Snega AI Conference 2025
**Total Expenses:** $2,700.16 USD (~29,500 NOK)

## Test Receipts

Run `python generate_receipts.py` to generate test receipts:

- **snega_ai_conference.pdf** - Conference registration, Professional Pass ($1,099.00)
- **sas_flight_osl_sfo.pdf** - SAS round trip flight Oslo-San Francisco ($1,027.50)
- **hotel_zephyr.pdf** - Hotel Zephyr, 2 nights ($455.92)
- **uber_sfo.pdf** - Airport transportation SFO to hotel ($55.00)
- **tonys_pizza.jpg** - Actual photo of dinner receipt at Tony's Pizza Napoletana ($51.60)
- **blue_bottle_coffee.pdf** - Breakfast at Blue Bottle Coffee ($11.14)

The Tony's Pizza receipt is a real image (175 KB) for testing Vision AI parsing.
All other receipts are generated PDFs with realistic formatting.

This is a **complete realistic expense report** covering:
- ✅ Conference registration (clear business purpose)
- ✅ International flights
- ✅ Hotel accommodation
- ✅ Local transportation
- ✅ Meals

## Usage

### Upload all test fixtures:
```bash
uv run python cli/run.py --test-fixtures --navn "Your Name"
```

### Upload single file:
```bash
uv run python cli/run.py --file fixtures/receipts/tonys_pizza.txt --navn "Your Name"
```

## Expected Agent Behavior

When uploading all fixtures, the agent should:

1. **Parse all 4 receipts** using appropriate tools (text, PDF, image)
2. **Ask for travel context:** "Kan du fortelle litt om reisen?"
3. **Extract from context:**
   - Destination: San Francisco
   - Purpose: Work-related (e.g., "kundebesøk")
   - Duration: 2 nights
   - Transport: Fly or car
4. **Ask for missing information only:**
   - Dates (if not on receipts)
   - Currency conversion (USD to NOK)
   - Diettsatser policy
5. **Validate data** before generating report
6. **Generate professional report** with all expenses in NOK

## Sample Context Answer

When agent asks "Kan du fortelle litt om reisen?", you can respond:

> "Tjenestereise til San Francisco 27-29. oktober for å delta på Snega AI Conference. Fløy tur-retur fra Oslo med SAS, overnattet 2 netter på Hotel Zephyr. Hadde en middag med kunde på Tony's Pizza siste kvelden."

This should give the agent enough context to avoid asking redundant questions!

The agent should automatically infer:
- ✅ Destination: San Francisco
- ✅ Purpose: Konferanse / kundebesøk (work-related)
- ✅ Transport: Fly (SAS)
- ✅ Duration: 2 nights (Oct 27-29)
- ✅ Departure from: Oslo

And should NOT ask about these again! 🎯

The agent should recognize:
- Conference registration ($1,099) = business purpose ✓
- Flight from Oslo = international trip
- Hotel matches the dates
- All expenses align with conference attendance
