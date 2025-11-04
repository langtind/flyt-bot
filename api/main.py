"""FastAPI application with agent endpoints"""
import uuid
from fastapi import FastAPI, HTTPException
from langgraph.types import Command

from .models import (
    CreateRunRequest,
    CreateRunResponse,
    GetStatusResponse,
    SubmitAnswerRequest,
    SubmitAnswerResponse
)
from agent.graph import get_agent

app = FastAPI(title="Reiseregning Agent API", version="0.1.0")


@app.get("/")
def root():
    """Health check endpoint"""
    return {"status": "ok", "version": "0.1.0"}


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
    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    try:
        # Get state from checkpointer
        state = agent.get_state(config)

        if state is None or not state.values:
            raise HTTPException(status_code=404, detail="Run not found")

        # Extract status info
        # Convert LangChain messages to dicts
        raw_messages = state.values.get("messages", [])
        messages = [
            {"role": getattr(msg, "type", "unknown"), "content": str(msg.content)}
            for msg in raw_messages
        ]

        # Check if interrupted
        interrupt_data = None
        status = "running"

        if "__interrupt__" in state.values:
            interrupts = state.values["__interrupt__"]
            if interrupts:
                interrupt_data = interrupts[0].get("value", {})
                status = "waiting_user"

        # Check if done (has report)
        report_md = state.values.get("report_md")
        if report_md:
            status = "done"

        return GetStatusResponse(
            run_id=run_id,
            status=status,
            messages=messages,
            interrupt=interrupt_data,
            report_md=report_md
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/runs/{run_id}/answer", response_model=SubmitAnswerResponse)
def submit_answer(run_id: str, body: SubmitAnswerRequest):
    """
    Submit answer to interrupted agent run.

    Resumes agent execution with the user's answer.
    """
    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    try:
        # Resume agent with user's answer
        result = agent.invoke(
            Command(resume=body.answer),
            config
        )

        # Determine new status
        status = "waiting_user" if "__interrupt__" in result else "done"

        # Extract interrupt data if present
        interrupt_data = None
        if "__interrupt__" in result:
            interrupts = result["__interrupt__"]
            if interrupts:
                interrupt_data = interrupts[0].get("value", {})

        # Convert messages to dicts
        raw_messages = result.get("messages", [])
        messages = [
            {"role": getattr(msg, "type", "unknown"), "content": str(msg.content)}
            for msg in raw_messages
        ]

        return SubmitAnswerResponse(
            status=status,
            messages=messages,
            interrupt=interrupt_data,
            report_md=result.get("report_md")
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
