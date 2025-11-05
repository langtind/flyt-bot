"""FastAPI application with agent endpoints"""
import uuid
import base64
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from langgraph.types import Command
from typing import Optional

from .models import (
    CreateRunRequest,
    CreateRunResponse,
    GetStatusResponse,
    SubmitAnswerRequest,
    SubmitAnswerResponse
)
from agent.graph import get_agent
from agent.tools import parse_receipt, extract_travel_info_from_receipts
import json

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Reiseregning Agent API", version="0.1.0")


@app.get("/")
def root():
    """Health check endpoint"""
    return {"status": "ok", "version": "0.1.0"}


@app.post("/upload", response_model=CreateRunResponse)
async def upload_receipt(
    receipts: list[UploadFile] = File(...),
    navn: str = Form(...)
):
    """
    Upload receipt file(s) and create expense report run.

    Supports:
    - PDF files
    - Images (JPG, PNG)
    - Text files (TXT)

    Args:
        receipts: List of receipt files (at least 1 required)
        navn: User name

    Returns:
        CreateRunResponse with run_id and initial status
    """
    logger.info(f"📤 Upload request from: {navn}")
    logger.info(f"📁 Received {len(receipts)} file(s): {[r.filename for r in receipts]}")

    # Validate at least one file
    if not receipts or len(receipts) == 0:
        raise HTTPException(
            status_code=422,
            detail="At least one receipt file is required"
        )
    # Supported formats
    SUPPORTED_FORMATS = {
        'application/pdf': 'pdf',
        'image/jpeg': 'image',
        'image/jpg': 'image',
        'image/png': 'image',
        'text/plain': 'text'
    }

    def process_file(upload_file: UploadFile) -> str:
        """Process uploaded file and return formatted data for agent"""
        content_type = upload_file.content_type

        if content_type not in SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file format: {content_type}. Supported: PDF, JPG, PNG, TXT"
            )

        file_data = upload_file.file.read()
        format_type = SUPPORTED_FORMATS[content_type]

        if format_type == 'text':
            # Plain text - return as-is
            return file_data.decode('utf-8')
        else:
            # PDF or image - encode as base64 for parse_receipt
            return base64.b64encode(file_data).decode('utf-8')

    # Process and parse all receipts IN PARALLEL for speed
    def parse_single_receipt(idx, receipt):
        """Parse a single receipt (for parallel execution)"""
        try:
            logger.info(f"📄 Processing file {idx}/{len(receipts)}: {receipt.filename}")

            # Get base64 or text data
            receipt_data = process_file(receipt)

            # Log size and type
            data_size_kb = len(receipt_data) / 1024
            logger.info(f"   Size: {data_size_kb:.1f} KB, Type: {receipt.content_type}")

            # Parse receipt immediately (call tool function directly)
            logger.info(f"   Parsing with AI...")
            parsed = parse_receipt.invoke({"input_data": receipt_data})

            # Log parsed results
            amount_str = f"{parsed.total} {parsed.currency or 'NOK'}" if parsed.total else "amount unknown"
            date_str = f"on {parsed.date}" if parsed.date else "date unknown"
            logger.info(f"   ✅ Parsed: {parsed.merchant or 'unknown merchant'} - {amount_str} ({date_str})")

            return {
                "number": idx,
                "filename": receipt.filename,
                "parsed": parsed
            }
        except Exception as e:
            # Log error but don't fail entire batch
            logger.error(f"❌ Error processing {receipt.filename}: {e}")
            return None

    # Parse receipts in parallel (max 5 workers to avoid rate limits)
    parsed_receipts = []
    with ThreadPoolExecutor(max_workers=min(len(receipts), 5)) as executor:
        # Submit all parsing tasks
        future_to_receipt = {
            executor.submit(parse_single_receipt, idx, receipt): (idx, receipt)
            for idx, receipt in enumerate(receipts, 1)
        }

        # Collect results as they complete
        for future in as_completed(future_to_receipt):
            result = future.result()
            if result is not None:
                parsed_receipts.append(result)

    # Sort by original order (since parallel execution can complete out of order)
    parsed_receipts.sort(key=lambda x: x["number"])

    if not parsed_receipts:
        raise HTTPException(
            status_code=400,
            detail="No valid receipts could be processed"
        )

    # Extract travel info from receipts using AI reflection
    logger.info(f"🔍 Extracting travel info from receipts...")
    receipts_for_reflection = [
        {
            "merchant": r['parsed'].merchant,
            "date": r['parsed'].date,
            "total": r['parsed'].total,
            "currency": r['parsed'].currency,
            "filename": r['filename']
        }
        for r in parsed_receipts
    ]

    travel_info = extract_travel_info_from_receipts.invoke({
        "receipts_json": json.dumps(receipts_for_reflection, indent=2)
    })

    logger.info(f"📊 Extracted travel info: confidence={travel_info.get('confidence', 'unknown')}")
    if travel_info.get('destination'):
        logger.info(f"   Destination: {travel_info.get('destination')}")
    if travel_info.get('purpose'):
        logger.info(f"   Purpose: {travel_info.get('purpose')}")
    if travel_info.get('start_date') and travel_info.get('end_date'):
        logger.info(f"   Dates: {travel_info.get('start_date')} to {travel_info.get('end_date')}")
    if travel_info.get('transport_methods'):
        logger.info(f"   Transport: {', '.join(travel_info.get('transport_methods'))}")

    # Create run
    run_id = str(uuid.uuid4())
    logger.info(f"🆔 Created run: {run_id}")

    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    # Build initial message with both receipts AND extracted travel context
    message = f"Hjelp meg med reiseregning. Mitt navn er {navn}.\n\n"

    # Add extracted context first
    if travel_info.get('confidence') in ['high', 'medium']:
        message += "Fra kvitteringene ser jeg at:\n"
        if travel_info.get('destination'):
            message += f"- Destinasjon: {travel_info['destination']}\n"
        if travel_info.get('purpose'):
            message += f"- Formål: {travel_info['purpose']}\n"
        if travel_info.get('start_date') and travel_info.get('end_date'):
            message += f"- Reisedato: {travel_info['start_date']} til {travel_info['end_date']}\n"
        if travel_info.get('duration_nights'):
            message += f"- Overnatting: {travel_info['duration_nights']} netter\n"
        if travel_info.get('transport_methods'):
            message += f"- Transport: {', '.join(travel_info['transport_methods'])}\n"
        message += "\n"

    # Add receipt summary
    if len(parsed_receipts) == 1:
        r = parsed_receipts[0]
        message += f"""Kvittering:
- Fra: {r['parsed'].merchant or 'ukjent'}
- Beløp: {r['parsed'].total} {r['parsed'].currency or 'NOK'}
- Dato: {r['parsed'].date or 'ikke angitt'}
"""
    else:
        message += f"Kvitteringer ({len(parsed_receipts)} stk):\n"
        for r in parsed_receipts:
            message += f"• {r['parsed'].merchant or 'ukjent'}: {r['parsed'].total} {r['parsed'].currency or 'NOK'} ({r['parsed'].date or 'ukjent dato'})\n"

    # Log initial message preview
    msg_preview = message[:300] + "..." if len(message) > 300 else message
    logger.info(f"💬 Initial message: {msg_preview}")

    # Start agent execution
    logger.info(f"🤖 Starting agent execution...")
    result = agent.invoke(
        {
            "messages": [{
                "role": "user",
                "content": message
            }]
        },
        config
    )

    # Determine status
    state = agent.get_state(config)
    status = "running"

    if state.tasks and len(state.tasks) > 0:
        task = state.tasks[0]
        if task.interrupts and len(task.interrupts) > 0:
            status = "waiting_user"
            interrupt_data = task.interrupts[0].value
            question = interrupt_data.get("question", "")
            logger.info(f"⏸️  Agent paused for user input: {question}")

    # Check if done (has report)
    raw_messages = state.values.get("messages", [])
    for msg in reversed(raw_messages):
        content = str(msg.content)
        if "# Reiseregning" in content:
            status = "done"
            logger.info(f"✅ Agent completed - report generated")
            break

    if status == "running":
        logger.info(f"⏳ Agent still running...")

    logger.info(f"📊 Upload endpoint returning: status={status}, run_id={run_id}")
    return CreateRunResponse(run_id=run_id, status=status)


@app.post("/runs", response_model=CreateRunResponse)
def create_run(body: CreateRunRequest):
    """
    Create new agent run.

    Starts agent execution with the provided receipt text and metadata.
    Agent may immediately complete, or pause for user input (HIL).
    """
    run_id = str(uuid.uuid4())
    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    # Start agent execution
    result = agent.invoke(
        {
            "messages": [{
                "role": "user",
                "content": f"Hjelp meg med reiseregning. Her er kvittering: {body.raw_text}. "
                          f"Metadata: {body.metadata}"
            }]
        },
        config
    )

    # Determine status
    status = "waiting_user" if "__interrupt__" in result else "done"

    return CreateRunResponse(run_id=run_id, status=status)


@app.get("/runs/{run_id}/status", response_model=GetStatusResponse)
def get_status(run_id: str):
    """
    Get current status of agent run.

    Returns current state including messages, interrupt data, and report if complete.
    """
    logger.info(f"📡 Status check for run: {run_id}")

    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    try:
        # Get state from checkpointer
        state = agent.get_state(config)

        if state is None or not state.values:
            logger.warning(f"⚠️  Run not found: {run_id}")
            raise HTTPException(status_code=404, detail="Run not found")

        # Extract status info
        # Convert LangChain messages to dicts
        raw_messages = state.values.get("messages", [])
        messages = [
            {"role": getattr(msg, "type", "unknown"), "content": str(msg.content)}
            for msg in raw_messages
        ]

        # Check if interrupted (LangGraph 1.0: interrupts are in state.tasks)
        interrupt_data = None
        status = "running"

        # Check state.tasks for interrupts
        if state.tasks and len(state.tasks) > 0:
            task = state.tasks[0]
            if task.interrupts and len(task.interrupts) > 0:
                # Get first interrupt
                first_interrupt = task.interrupts[0]
                interrupt_data = first_interrupt.value
                status = "waiting_user"

        # Check if done (has report in messages)
        report_md = None

        # Look for report in ANY message type (tool or ai)
        for msg in reversed(raw_messages):
            content = str(msg.content)
            # Check if this looks like a report (contains # Reiseregning)
            if "# Reiseregning" in content:
                report_md = content
                status = "done"
                break

        logger.info(f"   Status: {status}, Messages: {len(messages)}, Has report: {report_md is not None}")

        return GetStatusResponse(
            run_id=run_id,
            status=status,
            messages=messages,
            interrupt=interrupt_data,
            report_md=report_md
        )
    except Exception as e:
        logger.error(f"❌ Error getting status for {run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/runs/{run_id}/answer", response_model=SubmitAnswerResponse)
def submit_answer(run_id: str, body: SubmitAnswerRequest):
    """
    Submit answer to interrupted agent run.

    Resumes agent execution with the user's answer.
    """
    answer_preview = body.answer[:100] + "..." if len(body.answer) > 100 else body.answer
    logger.info(f"💬 Answer submitted for {run_id}: {answer_preview}")

    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    try:
        # Resume agent with user's answer
        logger.info(f"🤖 Resuming agent execution...")
        result = agent.invoke(
            Command(resume=body.answer),
            config
        )

        # Get updated state after invoke to check for new interrupts
        state = agent.get_state(config)

        # Check for interrupts in state.tasks (LangGraph 1.0)
        interrupt_data = None
        status = "running"

        if state.tasks and len(state.tasks) > 0:
            task = state.tasks[0]
            if task.interrupts and len(task.interrupts) > 0:
                first_interrupt = task.interrupts[0]
                interrupt_data = first_interrupt.value
                status = "waiting_user"

        # Convert messages to dicts
        raw_messages = result.get("messages", [])
        messages = [
            {"role": getattr(msg, "type", "unknown"), "content": str(msg.content)}
            for msg in raw_messages
        ]

        # Look for report in ANY message (tool or ai)
        report_md = None
        for msg in reversed(raw_messages):
            content = str(msg.content)
            if "# Reiseregning" in content:
                report_md = content
                status = "done"
                logger.info(f"✅ Report generated after user response")
                break

        if status == "waiting_user":
            logger.info(f"⏸️  Agent paused again for more input")
        elif status == "running":
            logger.info(f"⏳ Agent still processing...")

        logger.info(f"📊 Submit answer returning: status={status}")

        return SubmitAnswerResponse(
            status=status,
            messages=messages,
            interrupt=interrupt_data,
            report_md=report_md
        )
    except Exception as e:
        logger.error(f"❌ Error submitting answer for {run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
