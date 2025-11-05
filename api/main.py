"""FastAPI application with agent endpoints"""

import uuid
import base64
import logging
import asyncio
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import (
    JSONResponse,
    StreamingResponse,
    HTMLResponse,
    FileResponse,
)
from fastapi.middleware.cors import CORSMiddleware
from langgraph.types import Command
from typing import Optional, AsyncIterator

from .models import (
    CreateRunRequest,
    CreateRunResponse,
    GetStatusResponse,
    SubmitAnswerRequest,
    SubmitAnswerResponse,
    StreamRunRequest,
    StreamAnswerRequest,
)
from agent.graph import get_agent
from agent.tools import parse_receipt, extract_travel_info_from_receipts
import json

# Setup logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Reiseregning Agent API", version="0.1.0")

# Add CORS middleware for web interface
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    """Health check endpoint"""
    return {"status": "ok", "version": "0.1.0"}


@app.get("/demo", response_class=HTMLResponse)
async def streaming_demo():
    """
    Serve the streaming demo HTML interface.

    This allows you to test streaming directly from the browser
    without needing to open the HTML file separately.

    Navigate to: http://localhost:8000/demo
    """
    html_path = Path(__file__).parent.parent / "test_streaming.html"

    if not html_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Demo HTML file not found. Make sure test_streaming.html exists in the project root.",
        )

    return FileResponse(html_path)


@app.post("/upload", response_model=CreateRunResponse)
async def upload_receipt(receipts: list[UploadFile] = File(...), navn: str = Form(...)):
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
    logger.info(
        f"📁 Received {len(receipts)} file(s): {[r.filename for r in receipts]}"
    )

    # Validate at least one file
    if not receipts or len(receipts) == 0:
        raise HTTPException(
            status_code=422, detail="At least one receipt file is required"
        )
    # Supported formats
    SUPPORTED_FORMATS = {
        "application/pdf": "pdf",
        "image/jpeg": "image",
        "image/jpg": "image",
        "image/png": "image",
        "text/plain": "text",
    }

    def process_file(upload_file: UploadFile) -> str:
        """Process uploaded file and return formatted data for agent"""
        content_type = upload_file.content_type

        if content_type not in SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file format: {content_type}. Supported: PDF, JPG, PNG, TXT",
            )

        file_data = upload_file.file.read()
        format_type = SUPPORTED_FORMATS[content_type]

        if format_type == "text":
            # Plain text - return as-is
            return file_data.decode("utf-8")
        else:
            # PDF or image - encode as base64 for parse_receipt
            return base64.b64encode(file_data).decode("utf-8")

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
            amount_str = (
                f"{parsed.total} {parsed.currency or 'NOK'}"
                if parsed.total
                else "amount unknown"
            )
            date_str = f"on {parsed.date}" if parsed.date else "date unknown"
            logger.info(
                f"   ✅ Parsed: {parsed.merchant or 'unknown merchant'} - {amount_str} ({date_str})"
            )

            return {"number": idx, "filename": receipt.filename, "parsed": parsed}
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
            status_code=400, detail="No valid receipts could be processed"
        )

    # Extract travel info from receipts using AI reflection
    logger.info(f"🔍 Extracting travel info from receipts...")
    receipts_for_reflection = [
        {
            "merchant": r["parsed"].merchant,
            "date": r["parsed"].date,
            "total": r["parsed"].total,
            "currency": r["parsed"].currency,
            "filename": r["filename"],
        }
        for r in parsed_receipts
    ]

    travel_info = extract_travel_info_from_receipts.invoke(
        {"receipts_json": json.dumps(receipts_for_reflection, indent=2)}
    )

    logger.info(
        f"📊 Extracted travel info: confidence={travel_info.get('confidence', 'unknown')}"
    )
    if travel_info.get("destination"):
        logger.info(f"   Destination: {travel_info.get('destination')}")
    if travel_info.get("purpose"):
        logger.info(f"   Purpose: {travel_info.get('purpose')}")
    if travel_info.get("start_date") and travel_info.get("end_date"):
        logger.info(
            f"   Dates: {travel_info.get('start_date')} to {travel_info.get('end_date')}"
        )
    if travel_info.get("transport_methods"):
        logger.info(f"   Transport: {', '.join(travel_info.get('transport_methods'))}")

    # Create run
    run_id = str(uuid.uuid4())
    logger.info(f"🆔 Created run: {run_id}")

    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    # Build initial message with both receipts AND extracted travel context
    message = f"Hjelp meg med reiseregning. Mitt navn er {navn}.\n\n"

    # Add extracted context first
    if travel_info.get("confidence") in ["high", "medium"]:
        message += "Fra kvitteringene ser jeg at:\n"
        if travel_info.get("destination"):
            message += f"- Destinasjon: {travel_info['destination']}\n"
        if travel_info.get("purpose"):
            message += f"- Formål: {travel_info['purpose']}\n"
        if travel_info.get("start_date") and travel_info.get("end_date"):
            message += f"- Reisedato: {travel_info['start_date']} til {travel_info['end_date']}\n"
        if travel_info.get("duration_nights"):
            message += f"- Overnatting: {travel_info['duration_nights']} netter\n"
        if travel_info.get("transport_methods"):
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
    result = agent.invoke({"messages": [{"role": "user", "content": message}]}, config)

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
            "messages": [
                {
                    "role": "user",
                    "content": f"Hjelp meg med reiseregning. Her er kvittering: {body.raw_text}. "
                    f"Metadata: {body.metadata}",
                }
            ]
        },
        config,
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

        logger.info(
            f"   Status: {status}, Messages: {len(messages)}, Has report: {report_md is not None}"
        )

        return GetStatusResponse(
            run_id=run_id,
            status=status,
            messages=messages,
            interrupt=interrupt_data,
            report_md=report_md,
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
    answer_preview = (
        body.answer[:100] + "..." if len(body.answer) > 100 else body.answer
    )
    logger.info(f"💬 Answer submitted for {run_id}: {answer_preview}")

    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    try:
        # Resume agent with user's answer
        logger.info(f"🤖 Resuming agent execution...")
        result = agent.invoke(Command(resume=body.answer), config)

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
            report_md=report_md,
        )
    except Exception as e:
        logger.error(f"❌ Error submitting answer for {run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# STREAMING ENDPOINTS
# ============================================================================


@app.post("/runs/stream")
async def stream_run(request: Request):
    """
    Start or continue an agent run with real-time streaming.
    Supports both JSON and multipart/form-data (with file uploads).

    If thread_id is provided, continues the existing conversation.
    Otherwise, starts a new conversation.

    Streams events in Server-Sent Events (SSE) format:
    - node_start: When a node begins execution
    - node_end: When a node completes
    - token: LLM tokens as they're generated
    - tool_call: When a tool is invoked
    - interrupt: When agent pauses for user input
    - error: If an error occurs
    - done: Final completion event

    Returns:
        StreamingResponse with text/event-stream content
    """
    content_type = request.headers.get("content-type", "")

    # Parse based on content type
    if "application/json" in content_type:
        # JSON request
        body = await request.json()
        message_text = body.get("message")
        user_navn = body.get("navn")
        tid = body.get("thread_id")
        uploaded_files = []
    elif "multipart/form-data" in content_type:
        # FormData request (with possible files)
        form = await request.form()
        message_text = form.get("message")
        user_navn = form.get("navn")
        tid = form.get("thread_id")
        # Get files and filter out non-UploadFile items
        files_raw = form.getlist("files")
        uploaded_files = [f for f in files_raw if isinstance(f, UploadFile)]
    else:
        raise HTTPException(
            status_code=400,
            detail="Content-Type must be application/json or multipart/form-data",
        )

    # Validate required fields
    if not message_text or not user_navn:
        logger.error(
            f"❌ Missing fields - message: {bool(message_text)}, navn: {bool(user_navn)}"
        )
        raise HTTPException(
            status_code=400,
            detail="Missing required fields: 'message' and 'navn' are required",
        )

    msg_preview = message_text[:50] + "..." if len(message_text) > 50 else message_text
    logger.info(
        f"📨 Received - message: '{msg_preview}', navn: {user_navn}, files: {len(uploaded_files)}"
    )

    thread_id = tid or str(uuid.uuid4())
    is_continuation = tid is not None

    if is_continuation:
        logger.info(f"🌊 Continuing streaming for thread: {thread_id}")
    else:
        logger.info(
            f"🌊 Starting new streaming run for {user_navn}, thread: {thread_id}"
        )

    # Process uploaded files if any
    parsed_receipts = []
    if uploaded_files:
        logger.info(f"📎 Processing {len(uploaded_files)} uploaded files")
        for file in uploaded_files:
            try:
                content = await file.read()
                # Convert to base64 for parse_receipt tool
                base64_content = base64.b64encode(content).decode("utf-8")
                result = parse_receipt.invoke({"image_data": base64_content})
                if result:
                    parsed_receipts.append(result)
                    logger.info(
                        f"✅ Parsed receipt: {result.get('merchant', 'Unknown')}"
                    )
            except Exception as e:
                logger.error(f"❌ Error parsing file {file.filename}: {e}")

    # Build initial message with parsed receipts context
    logger.info("🔨 Building initial message...")
    if parsed_receipts:
        logger.info("🔨 Found %s parsed receipts", len(parsed_receipts))
        receipts_summary = "\n".join(
            [
                f"• {r.get('merchant', 'Unknown')}: {r.get('total', 0)} {r.get('currency', 'NOK')}"
                + (f" ({r.get('date', 'ingen dato')})" if r.get("date") else "")
                for r in parsed_receipts
            ]
        )
        initial_message = (
            f"{message_text}\n\n[Opplastede kvitteringer:\n{receipts_summary}]"
        )
        logger.info("🔨 Initial message with receipts: %s", initial_message[:200])
    else:
        initial_message = message_text
        logger.info("🔨 Initial message (no receipts): %s", initial_message[:200])

    logger.info("🔨 Creating event_generator...")

    async def event_generator() -> AsyncIterator[str]:
        """Generate Server-Sent Events from agent execution"""
        logger.info("🏁 event_generator() started")
        try:
            logger.info("🏁 Getting agent...")
            agent = get_agent()
            logger.info("🏁 Creating config...")
            config = {"configurable": {"thread_id": thread_id}}

            # Send initial event
            logger.info("🚀 Step 1: Sending start event")
            yield "event: start\n"
            yield "data: " + json.dumps(
                {"thread_id": thread_id, "status": "started"}
            ) + "\n\n"

            # Stream the agent execution
            # We use multiple stream modes to capture different types of events
            logger.info("🚀 Step 2: Starting agent.astream()")
            async for chunk in agent.astream(
                {"messages": [("user", initial_message)]},
                config=config,
                stream_mode=["values", "updates", "messages"],
            ):
                # chunk is a tuple: (stream_mode, data)
                stream_mode, data = chunk
                logger.debug("🔄 Received chunk: stream_mode=%s", stream_mode)

                if stream_mode == "messages":
                    # LLM tokens - stream these in real-time
                    message_chunk, metadata = data
                    if hasattr(message_chunk, "content") and message_chunk.content:
                        event_data = {
                            "type": "token",
                            "content": str(message_chunk.content),
                            "node": metadata.get("langgraph_node", "unknown"),
                        }
                        yield f"event: token\n"
                        yield "data: " + json.dumps(event_data) + "\n\n"

                elif stream_mode == "updates":
                    # Node updates - show progress
                    for node_name, node_data in data.items():
                        event_data = {
                            "type": "node_update",
                            "node": node_name,
                            "data": str(node_data)[:500],  # Truncate for safety
                        }
                        yield f"event: node_update\n"
                        yield "data: " + json.dumps(event_data) + "\n\n"

                elif stream_mode == "values":
                    # Full state values - useful for debugging
                    logger.debug("📊 Received values update")
                    pass  # Skip full state in stream to reduce noise

            # Check final state for interrupts or completion
            logger.info("🚀 Step 3: Stream completed, checking final state")
            state = agent.get_state(config)

            # Check for interrupts
            logger.info("🚀 Step 4: Checking for interrupts")
            if state.tasks and len(state.tasks) > 0:
                logger.info("🚀 Step 4.1: Found tasks, checking for interrupts")
                task = state.tasks[0]
                if task.interrupts and len(task.interrupts) > 0:
                    logger.info("🚀 Step 4.2: Found interrupt, processing...")
                    interrupt_value = task.interrupts[0].value
                    logger.info(
                        "📋 Raw interrupt value type: %s", type(interrupt_value)
                    )
                    logger.info(
                        "📋 Raw interrupt value: %s", repr(interrupt_value)[:500]
                    )

                    # Convert interrupt data to JSON-serializable format
                    # The interrupt value might be a complex object, so we need to handle it carefully
                    logger.info("🚀 Step 4.3: Converting to JSON-serializable format")
                    try:
                        # If it's a dict, ensure all values are JSON-serializable
                        if isinstance(interrupt_value, dict):
                            interrupt_data = {}
                            for key, val in interrupt_value.items():
                                logger.debug(
                                    "  Processing key '%s' with type %s", key, type(val)
                                )
                                # Convert any non-serializable values to strings
                                if isinstance(val, (str, int, float, bool, type(None))):
                                    interrupt_data[key] = val
                                elif isinstance(val, list):
                                    # Handle lists (like clarifications)
                                    logger.debug("  List has %s items", len(val))
                                    interrupt_data[key] = [
                                        item if isinstance(item, dict) else str(item)
                                        for item in val
                                    ]
                                else:
                                    interrupt_data[key] = str(val)
                        else:
                            interrupt_data = {"data": str(interrupt_value)}

                        logger.info("✅ Serialized interrupt data successfully")
                        json_str = json.dumps(interrupt_data, indent=2)
                        logger.info(
                            "📤 Sending interrupt JSON (%s chars):\n%s",
                            len(json_str),
                            json_str[:300],
                        )

                        yield "event: interrupt\n"
                        yield "data: " + json_str + "\n\n"
                        logger.info("⏸️  Stream paused for user input")
                    except Exception as json_err:
                        logger.error(
                            "❌ Failed to serialize interrupt data: %s", json_err
                        )
                        logger.error("Interrupt value type: %s", type(interrupt_value))
                        # Use repr() to safely log complex objects
                        logger.error("Interrupt value: %s", repr(interrupt_value)[:500])
                        # Send a simplified version
                        fallback_json = json.dumps({"question": str(interrupt_value)})
                        yield "event: interrupt\n"
                        yield "data: " + fallback_json + "\n\n"

            # Check for completion (report generated)
            raw_messages = state.values.get("messages", [])
            report_found = False
            for msg in reversed(raw_messages):
                content = str(msg.content)
                if "# Reiseregning" in content:
                    yield f"event: report\n"
                    yield "data: " + json.dumps({"report": content}) + "\n\n"
                    report_found = True
                    logger.info(f"✅ Stream completed with report")
                    break

            # Send completion event
            yield f"event: done\n"
            yield "data: " + json.dumps(
                {"thread_id": thread_id, "has_report": report_found}
            ) + "\n\n"

        except Exception as e:
            logger.error(f"❌ Streaming error: {e}")
            yield f"event: error\n"
            yield "data: " + json.dumps({"error": str(e)}) + "\n\n"

    logger.info("🔨 Returning StreamingResponse...")
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


@app.post("/runs/{thread_id}/stream")
async def stream_answer(thread_id: str, body: StreamAnswerRequest):
    """
    Continue an interrupted agent run with streaming.

    Resumes execution after user provides an answer to an interrupt,
    streaming all subsequent events.

    Args:
        thread_id: Thread ID of the interrupted run
        body: StreamAnswerRequest with user's answer

    Returns:
        StreamingResponse with text/event-stream content
    """
    answer_preview = (
        body.answer[:100] + "..." if len(body.answer) > 100 else body.answer
    )
    logger.info(f"🌊 Streaming answer for thread {thread_id}: {answer_preview}")

    async def event_generator() -> AsyncIterator[str]:
        """Generate Server-Sent Events from resumed agent execution"""
        try:
            agent = get_agent()
            config = {"configurable": {"thread_id": thread_id}}

            # Send resume event
            yield f"event: resume\n"
            yield "data: " + json.dumps(
                {"thread_id": thread_id, "status": "resuming"}
            ) + "\n\n"

            # Stream the resumed agent execution
            async for chunk in agent.astream(
                Command(resume=body.answer),
                config=config,
                stream_mode=["values", "updates", "messages"],
            ):
                stream_mode, data = chunk

                if stream_mode == "messages":
                    # LLM tokens
                    message_chunk, metadata = data
                    if hasattr(message_chunk, "content") and message_chunk.content:
                        event_data = {
                            "type": "token",
                            "content": str(message_chunk.content),
                            "node": metadata.get("langgraph_node", "unknown"),
                        }
                        yield f"event: token\n"
                        yield "data: " + json.dumps(event_data) + "\n\n"

                elif stream_mode == "updates":
                    # Node updates
                    for node_name, node_data in data.items():
                        event_data = {
                            "type": "node_update",
                            "node": node_name,
                            "data": str(node_data)[:500],
                        }
                        yield f"event: node_update\n"
                        yield "data: " + json.dumps(event_data) + "\n\n"

            # Check final state
            state = agent.get_state(config)

            # Check for new interrupts
            if state.tasks and len(state.tasks) > 0:
                task = state.tasks[0]
                if task.interrupts and len(task.interrupts) > 0:
                    interrupt_data = task.interrupts[0].value
                    yield f"event: interrupt\n"
                    yield "data: " + json.dumps(interrupt_data) + "\n\n"
                    logger.info(f"⏸️  Stream paused again for user input")

            # Check for report
            raw_messages = state.values.get("messages", [])
            report_found = False
            for msg in reversed(raw_messages):
                content = str(msg.content)
                if "# Reiseregning" in content:
                    yield f"event: report\n"
                    yield "data: " + json.dumps({"report": content}) + "\n\n"
                    report_found = True
                    logger.info(f"✅ Stream completed with report")
                    break

            # Send completion
            yield f"event: done\n"
            yield "data: " + json.dumps(
                {"thread_id": thread_id, "has_report": report_found}
            ) + "\n\n"

        except Exception as e:
            logger.error(f"❌ Streaming error: {e}")
            yield f"event: error\n"
            yield "data: " + json.dumps({"error": str(e)}) + "\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
