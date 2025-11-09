"""FastAPI application with agent endpoints"""

import uuid
import base64
import logging
import asyncio
import re
import traceback
from pathlib import Path
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor, as_completed
from fastapi import FastAPI, HTTPException, File, Form, Request
from fastapi import UploadFile as FastAPIUploadFile  # For type hints in endpoints
from fastapi.responses import (
    JSONResponse,
    StreamingResponse,
    HTMLResponse,
    FileResponse,
)
from starlette.datastructures import UploadFile  # For isinstance checks
from fastapi.middleware.cors import CORSMiddleware
from langgraph.types import Command
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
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
from agent.graph import get_agent, set_checkpointer
from agent.tools import parse_receipt, extract_travel_info_from_receipts
from agent.logger import ThreadLogger
import json

# Setup logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# Global checkpointer lifecycle management
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and cleanup async resources"""
    # Startup: Initialize AsyncSqliteSaver
    logger.info("🚀 Initializing AsyncSqliteSaver checkpointer...")
    async with AsyncSqliteSaver.from_conn_string("../checkpoints.db") as checkpointer:
        # Setup database tables (only needed first time)
        await checkpointer.setup()
        logger.info("✅ Checkpointer initialized and tables created")

        # Make checkpointer available to agent
        set_checkpointer(checkpointer)

        yield  # Server runs here

    # Shutdown: Checkpointer closes automatically via context manager
    logger.info("🛑 Checkpointer closed")


app = FastAPI(title="Reiseregning Agent API", version="0.1.0", lifespan=lifespan)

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
    html_path = Path(__file__).parent.parent.parent / "frontend" / "reference" / "test_streaming.html"

    if not html_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Demo HTML file not found. Make sure test_streaming.html exists in frontend/reference/.",
        )

    return FileResponse(html_path)


@app.get("/files/{thread_id}/outputs/{filename}")
async def download_file(thread_id: str, filename: str):
    """
    Download generated expense report files (PDF or JSON).

    Files are stored in thread-specific folders to support multiple users
    and conversations. Each thread has its own isolated file storage.

    Args:
        thread_id: Thread ID of the conversation
        filename: Name of the file to download (e.g., "reiseregning.pdf" or "reiseregning.json")

    Returns:
        FileResponse with the requested file

    Raises:
        HTTPException 404: If file doesn't exist
        HTTPException 400: If filename is invalid (path traversal attempt)
    """
    # Validate filename to prevent path traversal attacks
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(
            status_code=400,
            detail="Invalid filename",
        )

    # Validate thread_id to prevent path traversal
    if ".." in thread_id or "/" in thread_id or "\\" in thread_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid thread_id",
        )

    # Construct safe file path
    file_path = Path("../files") / thread_id / "outputs" / filename

    # Check if file exists
    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"File not found: {filename}",
        )

    # Determine media type based on extension
    media_type = None
    if filename.endswith(".pdf"):
        media_type = "application/pdf"
    elif filename.endswith(".json"):
        media_type = "application/json"

    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        filename=filename,
    )


@app.post("/api/log/frontend")
async def log_frontend_event(request: Request):
    """
    Receive frontend console logs and save to thread log.

    This allows debugging by capturing all browser console output
    in the thread's JSONL log file.

    Request body:
    {
        "thread_id": "thread_123",
        "level": "log" | "info" | "warn" | "error" | "debug",
        "message": "Log message",
        "data": {...},  // Optional additional data
        "timestamp": "2025-01-01T12:00:00.000Z"  // Optional frontend timestamp
    }
    """
    try:
        body = await request.json()
        thread_id = body.get("thread_id")
        level = body.get("level", "log")
        message = body.get("message", "")
        data = body.get("data")
        timestamp = body.get("timestamp")

        if not thread_id:
            return JSONResponse(
                status_code=400,
                content={"error": "thread_id is required"}
            )

        # Log to thread JSONL file
        ThreadLogger.log_frontend_event(
            thread_id=thread_id,
            level=level,
            message=message,
            data=data,
            timestamp=timestamp,
        )

        return JSONResponse(content={"status": "logged"})
    except Exception as e:
        logger.error(f"Failed to log frontend event: {e}")
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )


@app.post("/upload", response_model=CreateRunResponse)
async def upload_receipt(
    receipts: list[FastAPIUploadFile] = File(...), navn: str = Form(...)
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
    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": message}]}, config
    )

    # Determine status
    state = await agent.aget_state(config)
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
async def create_run(body: CreateRunRequest):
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
async def get_status(run_id: str):
    """
    Get current status of agent run.

    Returns current state including messages, interrupt data, and report if complete.
    """
    logger.info(f"📡 Status check for run: {run_id}")

    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    try:
        # Get state from checkpointer
        state = await agent.aget_state(config)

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
async def submit_answer(run_id: str, body: SubmitAnswerRequest):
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
        result = await agent.ainvoke(Command(resume=body.answer), config)

        # Get updated state after invoke to check for new interrupts
        state = await agent.aget_state(config)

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
async def stream_run(request: Request, debug: bool = False):
    """
    Start or continue an agent run with real-time streaming.
    Supports both JSON and multipart/form-data (with file uploads).

    If thread_id is provided, continues the existing conversation.
    Otherwise, starts a new conversation.

    Args:
        debug: If True, includes tool outputs and raw data in stream (default: False)

    Streams events in Server-Sent Events (SSE) format:
    - node_start: When a node begins execution
    - node_end: When a node completes
    - token: LLM tokens as they're generated
    - tool-call-start: When a tool invocation begins
    - tool-call-end: When a tool invocation completes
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
        logger.info("📦 Parsing multipart/form-data")
        form = await request.form()
        logger.info(f"📦 Form keys: {list(form.keys())}")
        message_text = form.get("message")
        user_navn = form.get("navn")
        tid = form.get("thread_id")
        # Get files and filter out non-UploadFile items
        files_raw = form.getlist("files")
        logger.info(f"📦 Raw files list: {files_raw}")
        logger.info(f"📦 Files list length: {len(files_raw)}")
        for idx, f in enumerate(files_raw):
            logger.info(
                f"📦 File {idx}: type={type(f)}, isinstance(UploadFile)={isinstance(f, UploadFile)}"
            )
        uploaded_files = [f for f in files_raw if isinstance(f, UploadFile)]
        logger.info(f"📦 Filtered uploaded_files: {len(uploaded_files)}")
    else:
        raise HTTPException(
            status_code=400,
            detail="Content-Type must be application/json or multipart/form-data",
        )

    # Validate required fields - message is optional if files are provided
    if not user_navn:
        logger.error(f"❌ Missing navn field")
        raise HTTPException(
            status_code=400,
            detail="Missing required field: 'navn' is required",
        )

    if not message_text and not uploaded_files:
        logger.error(f"❌ No message or files provided")
        raise HTTPException(
            status_code=400,
            detail="Either 'message' or file uploads are required",
        )

    # Use default message if only files provided
    if not message_text and uploaded_files:
        message_text = "Her er noen kvitteringer"
        logger.info(f"📝 No message text - using default: '{message_text}'")

    msg_text = str(message_text) if message_text else ""
    msg_preview = (msg_text[:50] + "...") if len(msg_text) > 50 else msg_text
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

        # Create uploads directory for this thread
        uploads_dir = Path("../files") / thread_id / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)

        for file in uploaded_files:
            try:
                content = await file.read()
                file_size = len(content)

                # Save file to thread folder
                file_path = uploads_dir / file.filename
                with open(file_path, "wb") as f:
                    f.write(content)
                logger.info(f"💾 Saved file to {file_path}")

                # Convert to base64 for parse_receipt tool
                base64_content = base64.b64encode(content).decode("utf-8")
                result = parse_receipt.invoke({"input_data": base64_content})

                if result:
                    # Convert Pydantic model to dict for consistent handling
                    result_dict = (
                        result.model_dump() if hasattr(result, "model_dump") else result
                    )
                    parsed_receipts.append(result_dict)
                    logger.info(
                        f"✅ Parsed receipt: {result_dict.get('merchant', 'Unknown')}"
                    )

                    # Log file upload with parse result
                    ThreadLogger.log_file_upload(
                        thread_id=thread_id,
                        filename=file.filename,
                        size=file_size,
                        parse_result=result_dict,
                        saved_path=str(file_path)
                    )
                else:
                    # Log file upload even if parsing failed
                    ThreadLogger.log_file_upload(
                        thread_id=thread_id,
                        filename=file.filename,
                        size=file_size,
                        saved_path=str(file_path)
                    )
            except Exception as e:
                logger.error(f"❌ Error parsing file {file.filename}: {e}")
                # Log error
                ThreadLogger.log_error(
                    thread_id=thread_id,
                    error=f"Failed to process file {file.filename}: {str(e)}",
                    context={"filename": file.filename}
                )

    # Build initial message with parsed receipts context
    logger.info("🔨 Building initial message...")

    # Add thread_id to message so agent can use it for file operations
    thread_metadata = f"[system: thread_id={thread_id}]"

    # Add navn to context if this is a new conversation (not a continuation)
    # For continuations, the agent already knows the name from previous messages
    navn_context = ""
    if not is_continuation and user_navn:
        navn_context = f"Mitt navn er {user_navn}. "

    if parsed_receipts:
        logger.info("🔨 Found %s parsed receipts", len(parsed_receipts))
        receipts_summary = "\n".join(
            [
                f"• {r.get('merchant', 'Unknown')}: {r.get('total', 0)} {r.get('currency', 'NOK')}"
                + (
                    f" ({r.get('date', 'ingen dato')})"
                    if r.get("date")
                    else (
                        f" (betalt {r.get('payment_date')})"
                        if r.get("payment_date")
                        else ""
                    )
                )
                + (f" - {r.get('end_date')}" if r.get("end_date") else "")
                for r in parsed_receipts
            ]
        )
        initial_message = (
            f"{thread_metadata}\n{navn_context}{message_text}\n\n[Opplastede kvitteringer:\n{receipts_summary}]"
        )
        logger.info("🔨 Initial message with receipts: %s", str(initial_message)[:200])
    else:
        initial_message = f"{thread_metadata}\n{navn_context}{message_text}"
        logger.info("🔨 Initial message (no receipts): %s", str(initial_message)[:200])

    # Log user message
    ThreadLogger.log_message(
        thread_id=thread_id,
        role="user",
        content=message_text,
        metadata={
            "files_count": len(uploaded_files),
            "receipts_parsed": len(parsed_receipts)
        }
    )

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

            # Check if this is resuming an interrupt or mid-execution
            if is_continuation:
                logger.info("🔍 Checking for existing interrupt...")
                state = await agent.aget_state(config)  # type: ignore
                logger.info(
                    f"📊 State info: next={state.next}, tasks={len(state.tasks) if state.tasks else 0}"
                )

                has_interrupt = (
                    state.tasks
                    and len(state.tasks) > 0
                    and state.tasks[0].interrupts
                    and len(state.tasks[0].interrupts) > 0
                )
                is_mid_execution = state.next and len(state.next) > 0

                # Check for malformed message history (AIMessage with tool_calls but no ToolMessage)
                messages = state.values.get("messages", [])
                has_unanswered_tool_calls = False
                if messages:
                    logger.info(
                        f"📧 Checking {len(messages)} messages for unanswered tool calls"
                    )
                    for i, msg in enumerate(reversed(messages)):
                        msg_type = type(msg).__name__
                        has_tc = hasattr(msg, "tool_calls") and msg.tool_calls  # type: ignore
                        has_tcid = hasattr(msg, "tool_call_id")  # type: ignore
                        logger.info(
                            f"  Message {len(messages)-i-1}: {msg_type}, has_tool_calls={has_tc}, has_tool_call_id={has_tcid}"
                        )

                        if has_tc:
                            # Found AI message with tool calls - check if there's a ToolMessage after it
                            logger.warning(
                                f"  ⚠️  Found AIMessage with tool_calls at position {len(messages)-i-1}"
                            )
                            has_unanswered_tool_calls = True
                            break
                        elif has_tcid:
                            # Found ToolMessage - tool calls are answered
                            logger.info(
                                f"  ✅ Found ToolMessage - tool calls are answered"
                            )
                            has_unanswered_tool_calls = False
                            break

                if has_unanswered_tool_calls:
                    # AUTO-REPAIR: User sent interrupt answer to wrong endpoint (/runs/stream instead of /runs/{threadId}/stream)
                    # Instead of terminating, treat this message as an interrupt answer
                    logger.warning(
                        "⚠️  Found unanswered tool calls - likely interrupt answer sent to wrong endpoint"
                    )
                    logger.info(
                        "🔧 AUTO-REPAIR: Treating message as interrupt answer (using Command(resume=...))"
                    )
                    # Log auto-repair
                    ThreadLogger.log_auto_repair(
                        thread_id=thread_id,
                        issue="Found unanswered tool calls - interrupt answer sent to wrong endpoint",
                        action="Using Command(resume=...) to treat message as interrupt answer"
                    )
                    ThreadLogger.log_resume(thread_id=thread_id, answer=initial_message)
                    # Use Command(resume=...) to answer the interrupt
                    input_data = Command(resume=initial_message)
                elif has_interrupt:
                    logger.info(
                        "✅ Resuming interrupted conversation with Command(resume=...)"
                    )
                    # Log resume
                    ThreadLogger.log_resume(thread_id=thread_id, answer=initial_message)
                    # Use Command(resume=...) to properly answer the interrupt
                    input_data = Command(resume=initial_message)
                elif is_mid_execution:
                    logger.info(
                        "⏩ Graph is mid-execution - resuming with None to continue"
                    )
                    # Graph is in the middle of execution (has next nodes to run)
                    # Don't send new input - just let it continue by passing None
                    input_data = None  # type: ignore
                else:
                    logger.info("📝 Continuing conversation with new message")
                    # Regular continuation with new user message
                    input_data = {"messages": [("user", initial_message)]}
            else:
                logger.info("🆕 Starting new conversation")
                input_data = {"messages": [("user", initial_message)]}

            # Stream the agent execution
            # We use multiple stream modes to capture different types of events
            # Track accumulated assistant response for logging
            accumulated_response = ""

            # Track active tool calls for completion detection
            active_tool_calls = {}  # {tool_call_id: {name, args, start_time}}

            logger.info("🚀 Step 2: Starting agent.astream() [debug=%s]", debug)
            async for chunk in agent.astream(  # type: ignore
                input_data,  # type: ignore
                config=config,  # type: ignore
                stream_mode=[
                    "messages"
                ],  # Only stream actual messages, not updates or values
            ):
                # chunk is a tuple: (stream_mode, data)
                stream_mode, data = chunk
                logger.debug("🔄 Received chunk: stream_mode=%s", stream_mode)

                if stream_mode == "messages":
                    # LLM tokens - stream these in real-time
                    message_chunk, metadata = data

                    # TOOL CALL DETECTION: Emit tool-call-start events
                    if hasattr(message_chunk, "tool_calls") and message_chunk.tool_calls:  # type: ignore
                        for tool_call in message_chunk.tool_calls:  # type: ignore
                            tool_call_id = tool_call.get("id")
                            tool_name = tool_call.get("name", "")

                            # Validate: Skip if tool_call_id or tool_name is missing/invalid
                            if not tool_call_id or tool_call_id == "None" or not tool_name:
                                logger.warning(f"⚠️ Skipping invalid tool call: id={tool_call_id}, name={tool_name}, tool_call={tool_call}")
                                continue

                            # Skip if we've already emitted start event for this tool_call_id
                            # (LangGraph sends multiple chunks for the same tool call)
                            if tool_call_id in active_tool_calls:
                                continue

                            tool_args = tool_call.get("args", {})

                            logger.info(f"🔧 Tool call started: {tool_name} (id={tool_call_id})")

                            # Store for completion tracking
                            active_tool_calls[tool_call_id] = {
                                "name": tool_name,
                                "args": tool_args,
                                "start_time": asyncio.get_event_loop().time()
                            }

                            # Emit tool-call-start event
                            tool_start_event = {
                                "tool_call_id": tool_call_id,
                                "tool_name": tool_name,
                                "args": tool_args,
                            }
                            yield "event: tool-call-start\n"
                            yield "data: " + json.dumps(tool_start_event) + "\n\n"

                    # TOOL RESULT DETECTION: Emit tool-call-end events
                    if hasattr(message_chunk, "tool_call_id"):  # type: ignore
                        tool_call_id = message_chunk.tool_call_id  # type: ignore
                        tool_result = message_chunk.content  # type: ignore

                        # Get tool info from tracking
                        tool_info = active_tool_calls.pop(tool_call_id, None)

                        # Handle case where tool_call_id is not in active_tool_calls
                        # This can happen with interrupt answers via Command(resume=...)
                        if tool_info is None:
                            logger.warning(f"⚠️ Tool result for unknown tool_call_id: {tool_call_id}")
                            logger.debug(f"   This is normal for interrupt answers via Command(resume=...)")
                            # Skip logging and emitting event for unknown tool calls
                            continue

                        tool_name = tool_info.get("name", "unknown_tool")
                        start_time = tool_info.get("start_time", 0)
                        duration_ms = int((asyncio.get_event_loop().time() - start_time) * 1000)

                        logger.info(f"✅ Tool call completed: {tool_name} (id={tool_call_id}, {duration_ms}ms)")

                        # Log to thread logger
                        ThreadLogger.log_tool_call(
                            thread_id=thread_id,
                            tool_name=tool_name,
                            args=tool_info.get("args", {}),
                            result=tool_result,
                            duration_ms=duration_ms
                        )

                        # Emit tool-call-end event
                        tool_end_event = {
                            "tool_call_id": tool_call_id,
                            "tool_name": tool_name,
                            "result": tool_result,
                            "duration_ms": duration_ms,
                        }
                        yield "event: tool-call-end\n"
                        yield "data: " + json.dumps(tool_end_event) + "\n\n"

                    # Only stream AIMessage content, skip ToolMessage unless debug=True
                    if hasattr(message_chunk, "content") and message_chunk.content:
                        # Check if this is a ToolMessage (has tool_call_id)
                        is_tool_message = hasattr(message_chunk, "tool_call_id")

                        # Check if this is a ToolCall being made (tool_calls attribute)
                        has_tool_calls = hasattr(message_chunk, "tool_calls") and message_chunk.tool_calls  # type: ignore

                        # Skip tool messages in normal mode
                        if is_tool_message and not debug:
                            logger.debug("🔧 Skipping ToolMessage (debug=False)")
                            continue

                        # Get the content
                        content = str(message_chunk.content)  # type: ignore

                        # In debug mode, prefix tool messages
                        if is_tool_message and debug:
                            content = f"[TOOL OUTPUT] {content}"

                        # Skip if this chunk ONLY contains tool_calls (no actual text content)
                        # This happens when LLM makes a tool call - we don't want to show the JSON args
                        if has_tool_calls and not content.strip():
                            logger.debug("🔧 Skipping empty content with tool_calls")
                            continue

                        # Filter out content that looks like tool call arguments (JSON blobs)
                        # These sometimes appear as content before the actual human-readable text
                        if (
                            not debug
                            and content.strip().startswith("{")
                            and content.strip().endswith("}")
                        ):
                            # Try to parse as JSON - if it succeeds and looks like tool args, skip it
                            try:
                                parsed = json.loads(content.strip())
                                # Check if it has keys typical of our tool arguments
                                if isinstance(parsed, dict) and any(
                                    key in parsed
                                    for key in [
                                        "destination",
                                        "start_date",
                                        "end_date",
                                        "purpose",
                                        "confidence",
                                    ]
                                ):
                                    logger.debug("🔧 Skipping tool argument JSON blob")
                                    continue
                            except json.JSONDecodeError:
                                pass  # Not JSON, keep it

                        # In debug mode, show tool calls
                        if has_tool_calls and debug:
                            tool_calls_json = json.dumps([tc for tc in message_chunk.tool_calls])  # type: ignore
                            content = f"{content}\n[TOOL CALLS] {tool_calls_json}"

                        event_data = {
                            "type": "token",
                            "content": content,
                            "node": metadata.get("langgraph_node", "unknown"),  # type: ignore
                        }
                        yield f"event: token\n"
                        yield "data: " + json.dumps(event_data) + "\n\n"

                        # Accumulate assistant responses for logging (skip tool messages)
                        if not is_tool_message:
                            accumulated_response += content

            # Check final state for interrupts or completion
            logger.info("🚀 Step 3: Stream completed, checking final state")
            state = await agent.aget_state(config)

            # Log accumulated assistant response
            if accumulated_response.strip():
                ThreadLogger.log_message(
                    thread_id=thread_id,
                    role="assistant",
                    content=accumulated_response,
                    metadata={"streaming": True}
                )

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
                        json_str = json.dumps(interrupt_data)  # No indent for SSE
                        logger.info(
                            "📤 Sending interrupt JSON (%s chars): %s",
                            len(json_str),
                            json_str[:300],
                        )

                        # Log interrupt
                        ThreadLogger.log_interrupt(
                            thread_id=thread_id,
                            question=interrupt_data.get("question", str(interrupt_value)),
                            clarifications=interrupt_data.get("clarifications"),
                            context=interrupt_data.get("context")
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

                    # Extract URLs from content for logging
                    pdf_match = re.search(r'/files/[^/]+/outputs/[^)\s]+\.pdf', content)
                    json_match = re.search(r'/files/[^/]+/outputs/[^)\s]+\.json', content)

                    if pdf_match or json_match:
                        ThreadLogger.log_report_generated(
                            thread_id=thread_id,
                            pdf_url=pdf_match.group(0) if pdf_match else "",
                            json_url=json_match.group(0) if json_match else ""
                        )
                    break

            # Send completion event
            logger.info(f"🚀 Step 5: Sending done event (has_report={report_found})")
            yield f"event: done\n"
            yield "data: " + json.dumps(
                {"thread_id": thread_id, "has_report": report_found}
            ) + "\n\n"

            # CRITICAL: Ensure the done event is flushed before stream closes
            # Without this, the connection may close before client receives final event
            await asyncio.sleep(0.1)  # Small delay to ensure delivery
            logger.info(f"✅ Done event sent successfully")

        except Exception as e:
            logger.error(f"❌ Streaming error: {e}")
            # Log error
            ThreadLogger.log_error(
                thread_id=thread_id,
                error=str(e),
                stack_trace=traceback.format_exc()
            )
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

            # Validate that there's actually an active interrupt before resuming
            state = await agent.aget_state(config)
            has_interrupt = (
                state.tasks
                and len(state.tasks) > 0
                and state.tasks[0].interrupts
                and len(state.tasks[0].interrupts) > 0
            )

            if not has_interrupt:
                logger.warning(
                    f"⚠️  No active interrupt found for thread {thread_id}, "
                    f"but resume endpoint was called. This may indicate a frontend routing bug."
                )
                # Error out - this endpoint should only be used for interrupt resume
                yield f"event: error\n"
                yield "data: " + json.dumps(
                    {
                        "error": "No active interrupt to resume. Please use /runs/stream endpoint instead.",
                        "thread_id": thread_id,
                    }
                ) + "\n\n"
                return

            # Send resume event
            yield f"event: resume\n"
            yield "data: " + json.dumps(
                {"thread_id": thread_id, "status": "resuming"}
            ) + "\n\n"

            # Inject thread_id into answer for agent context
            answer_with_context = f"[system: thread_id={thread_id}]\n{body.answer}"

            # Stream the resumed agent execution
            async for chunk in agent.astream(
                Command(resume=answer_with_context),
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
            state = await agent.aget_state(config)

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


# ============================================================================
# VERCEL AI SDK ADAPTER ENDPOINT
# ============================================================================


@app.post("/api/ai/chat")
async def vercel_ai_chat(request: Request):
    """
    Vercel AI SDK compatible chat endpoint.

    Accepts Vercel AI SDK message format and streams responses
    compatible with @ai-sdk/react useChat() hook.

    This endpoint is an adapter that:
    1. Accepts Vercel AI SDK request format (JSON or FormData with files)
    2. Calls /runs/stream internally
    3. Converts SSE events to Vercel AI SDK streaming protocol

    Request format (from Vercel AI SDK):
    {
        "messages": [
            {
                "role": "user",
                "parts": [{"type": "text", "text": "..."}]
            }
        ]
    }

    OR FormData with:
    - message: text
    - navn: user name
    - thread_id: optional thread ID
    - files: optional files

    Response format (Vercel AI SDK Data Stream Protocol):
    0:"text"
    data: {"text":"..."}

    0:"tool-{toolName}"
    data: {"toolCallId":"...","state":"...","input/output":"..."}
    """
    content_type = request.headers.get("content-type", "")
    files_to_forward = []

    # Check if this is FormData (with files)
    if "multipart/form-data" in content_type:
        logger.info("📎 Received FormData request with files")
        form = await request.form()
        message_text = form.get("message", "")
        user_name = form.get("navn", "User")
        thread_id = form.get("thread_id")

        # Extract files
        files_to_forward = []
        for key, value in form.multi_items():
            if key == "files" and isinstance(value, UploadFile):
                files_to_forward.append(value)
                logger.info(f"📎 Received file: {value.filename}")

        logger.info(f"📨 FormData request: message='{message_text[:50] if message_text else ''}...', files={len(files_to_forward)}, thread_id={thread_id}")
    else:
        # JSON request
        body = await request.json()

        # Extract messages from Vercel AI SDK format
        messages = body.get("messages", [])

        # Get thread_id from SDK's built-in id field
        thread_id = body.get("id")

        # Get user name from body (or use default)
        user_name = body.get("user_name", "User")

        logger.info(f"📨 Vercel AI SDK request: user_name={user_name}, thread_id={thread_id}")

        # Extract last user message text
        message_text = ""
        if messages:
            last_message = messages[-1]
            parts = last_message.get("parts", [])
            for part in parts:
                if part.get("type") == "text":
                    message_text = part.get("text", "")
                    break

        logger.info(f"📨 Vercel AI SDK request: message='{message_text[:50] if message_text else ''}...', thread_id={thread_id}")

    if not message_text:
        raise HTTPException(
            status_code=400,
            detail="No message text found in request"
        )

    # Build request for /runs/stream
    stream_request_data = {
        "message": message_text,
        "navn": user_name,
        "thread_id": thread_id,
    }

    async def vercel_stream_adapter():
        """
        Convert SSE stream to Vercel AI SDK format.

        Vercel AI SDK Data Stream Protocol format:
        - Text: 0:"text"\ndata: {"text":"..."}\n\n
        - Tool: 0:"tool-{name}"\ndata: {...}\n\n
        """
        # Capture thread_id from outer scope
        captured_thread_id = thread_id

        logger.info(f"🔄 Starting Vercel AI SDK stream adapter for thread_id={captured_thread_id}")

        # Enable debug logging temporarily
        import logging
        logger.setLevel(logging.DEBUG)

        # Create an async generator that produces SSE events
        # We'll use an internal HTTP client to call /runs/stream
        import httpx

        async with httpx.AsyncClient() as client:
            try:
                # Prepare request - use FormData if we have files, JSON otherwise
                if files_to_forward:
                    logger.info(f"📎 Forwarding {len(files_to_forward)} files to /runs/stream")
                    # Build FormData
                    files_param = []
                    for upload_file in files_to_forward:
                        # Read file content
                        content = await upload_file.read()
                        # Reset file position for potential re-reading
                        await upload_file.seek(0)
                        files_param.append(
                            ("files", (upload_file.filename, content, upload_file.content_type))
                        )

                    request_kwargs = {
                        "data": stream_request_data,
                        "files": files_param,
                    }
                else:
                    request_kwargs = {
                        "json": stream_request_data,
                    }

                async with client.stream(
                    "POST",
                    "http://localhost:8000/runs/stream",
                    timeout=300.0,
                    **request_kwargs
                ) as response:
                    # Track tool calls for state management
                    tool_states = {}  # {tool_call_id: {name, state}}

                    # Parse SSE stream: accumulate lines into events
                    current_event = None
                    current_data = None
                    text_block_started = False
                    text_block_id = "text-1"

                    async for line in response.aiter_lines():
                        text = line.strip()

                        # Log every line we receive
                        if text:
                            logger.debug(f"📥 SSE line: {text[:200]}")

                        if not text:
                            # Empty line marks end of SSE event
                            if current_event and current_data:
                                logger.debug(f"🔍 Processing event: {current_event}, data: {current_data[:200] if len(current_data) > 200 else current_data}")
                                # Process complete event
                                try:
                                    data = json.loads(current_data)
                                except json.JSONDecodeError:
                                    logger.warning(f"⚠️ Failed to parse SSE data: {current_data}")
                                    current_event = None
                                    current_data = None
                                    continue

                                # Convert to Vercel AI SDK format
                                if current_event == "token":
                                    # Skip tokens from tools node (these are tool outputs streamed as text)
                                    # Tool outputs are sent separately via tool-output-available events
                                    node = data.get("node", "")
                                    if node == "tools":
                                        logger.debug(f"⏭️ Skipping tool output token: '{data.get('content', '')[:50]}'")
                                        current_event = None
                                        current_data = None
                                        continue

                                    # Start text block if not already started
                                    if not text_block_started:
                                        logger.info(f"📝 Starting text block: {text_block_id}")
                                        yield '0:"text-start"\n'
                                        yield f'data: {json.dumps({"type": "text-start", "id": text_block_id})}\n\n'
                                        text_block_started = True

                                    # Text content - use text-delta format with 'delta' field
                                    text_content = data.get("content", "")
                                    logger.info(f"📤 Sending token: '{text_content}'")
                                    yield '0:"text-delta"\n'
                                    yield f'data: {json.dumps({"type": "text-delta", "id": text_block_id, "delta": text_content})}\n\n'

                                elif current_event == "tool-call-start":
                                    # Tool invocation started - use SDK protocol
                                    tool_call_id = data.get("tool_call_id")
                                    tool_name = data.get("tool_name")
                                    logger.info(f"🔧 Tool started: {tool_name} (id={tool_call_id})")

                                    # Track state
                                    tool_states[tool_call_id] = {
                                        "name": tool_name,
                                        "state": "input-available",
                                        "args": data.get("args", {})
                                    }

                                    # Send start-step for multi-step tool calls
                                    yield '0:"start-step"\n'
                                    yield f'data: {json.dumps({"type": "start-step"})}\n\n'

                                    # Send tool-input-available
                                    yield '0:"tool-input-available"\n'
                                    yield f'data: {json.dumps({"type": "tool-input-available", "toolCallId": tool_call_id, "toolName": tool_name, "input": data.get("args", {})})}\n\n'

                                elif current_event == "tool-call-end":
                                    # Tool invocation completed
                                    tool_call_id = data.get("tool_call_id")
                                    tool_name = data.get("tool_name")
                                    tool_result = data.get("result")
                                    logger.info(f"✅ Tool completed: {tool_name} (id={tool_call_id})")

                                    # Parse result if it's a JSON string
                                    try:
                                        if isinstance(tool_result, str):
                                            parsed_result = json.loads(tool_result)
                                        else:
                                            parsed_result = tool_result
                                    except (json.JSONDecodeError, TypeError):
                                        # Not JSON, use as-is
                                        parsed_result = tool_result

                                    # Send tool-output-available
                                    yield '0:"tool-output-available"\n'
                                    yield f'data: {json.dumps({"type": "tool-output-available", "toolCallId": tool_call_id, "toolName": tool_name, "output": parsed_result})}\n\n'

                                    # Send finish-step
                                    yield '0:"finish-step"\n'
                                    yield f'data: {json.dumps({"type": "finish-step"})}\n\n'

                                elif current_event == "start":
                                    # Track thread_id from start event
                                    if "thread_id" in data:
                                        captured_thread_id = data["thread_id"]
                                        logger.info(f"🎬 Stream started: thread_id={captured_thread_id}")

                                    # Send start event with messageId
                                    import uuid
                                    message_id = f"msg-{uuid.uuid4().hex[:8]}"
                                    yield '0:"start"\n'
                                    yield f'data: {json.dumps({"type": "start", "messageId": message_id})}\n\n'

                                elif current_event == "interrupt":
                                    # Agent is asking user for input - send custom interrupt event
                                    logger.info(f"⏸️ Interrupt received: {data.get('question', '')[:100]}")

                                    # End any active text block before interrupt
                                    if text_block_started:
                                        yield '0:"text-end"\n'
                                        yield f'data: {json.dumps({"type": "text-end", "id": text_block_id})}\n\n'
                                        text_block_started = False

                                    # Send interrupt as custom event type
                                    yield '0:"interrupt"\n'
                                    yield f'data: {json.dumps({"type": "interrupt", "data": data})}\n\n'

                                    # Send finish to end stream (user needs to respond)
                                    yield '0:"finish"\n'
                                    yield f'data: {json.dumps({"type": "finish", "finishReason": "interrupt"})}\n\n'

                                    logger.info(f"⏸️ Stream finished due to interrupt")
                                    return  # Exit generator - stream is done

                                elif current_event == "done":
                                    # End text block if started (but don't finish stream - more content may come)
                                    if text_block_started:
                                        yield '0:"text-end"\n'
                                        yield f'data: {json.dumps({"type": "text-end", "id": text_block_id})}\n\n'
                                        text_block_started = False
                                        # Reset text block ID for next round
                                        text_block_id = f"text-{uuid.uuid4().hex[:8]}"

                                    # Don't send finish here - agent may continue after tools
                                    logger.debug(f"📝 Intermediate done event (not finishing stream)")

                                # Reset for next event
                                current_event = None
                                current_data = None
                            continue

                        # Parse SSE format: "event: {type}" or "data: {json}"
                        if text.startswith("event: "):
                            current_event = text[7:].strip()
                        elif text.startswith("data: "):
                            current_data = text[6:].strip()

                    # Stream completed - send final finish event
                    logger.info(f"🏁 Stream completed: thread_id={captured_thread_id}")

                    # End any active text block
                    if text_block_started:
                        yield '0:"text-end"\n'
                        yield f'data: {json.dumps({"type": "text-end", "id": text_block_id})}\n\n'

                    # Send final finish event
                    yield '0:"finish"\n'
                    yield f'data: {json.dumps({"type": "finish"})}\n\n'

            except Exception as e:
                logger.error(f"❌ Error in Vercel stream adapter: {e}")
                raise

    return StreamingResponse(
        vercel_stream_adapter(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
