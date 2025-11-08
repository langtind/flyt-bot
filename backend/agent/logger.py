"""Thread-based logging for debugging and audit trail

Each conversation thread gets its own log file in JSON Lines format:
files/{thread_id}/thread.jsonl

Each line is a JSON object with:
- timestamp: ISO 8601 timestamp
- event_type: Type of event (message_sent, tool_call, interrupt, etc.)
- data: Event-specific data

Example usage:
    ThreadLogger.log_message("abc123", "user", "Hello!")
    ThreadLogger.log_tool_call("abc123", "parse_receipt", {...}, {...})
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Any, Optional


class ThreadLogger:
    """Structured logging for conversation threads"""

    @staticmethod
    def _get_log_path(thread_id: str) -> Path:
        """Get path to thread log file"""
        log_dir = Path("../files") / thread_id
        log_dir.mkdir(parents=True, exist_ok=True)
        return log_dir / "thread.jsonl"

    @staticmethod
    def _write_event(thread_id: str, event_type: str, data: dict[str, Any]) -> None:
        """Write a single event to the log file"""
        log_path = ThreadLogger._get_log_path(thread_id)

        event = {
            "timestamp": datetime.now().isoformat(),
            "event_type": event_type,
            "data": data,
        }

        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    @staticmethod
    def log_message(
        thread_id: str,
        role: str,
        content: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Log a message (user or assistant)

        Args:
            thread_id: Thread ID
            role: Message role (user, assistant, system)
            content: Message content
            metadata: Optional metadata (tokens, model, etc.)
        """
        data = {
            "role": role,
            "content": content[:500] if len(content) > 500 else content,  # Truncate long messages
            "content_length": len(content),
        }
        if metadata:
            data["metadata"] = metadata

        ThreadLogger._write_event(thread_id, "message_sent", data)

    @staticmethod
    def log_tool_call(
        thread_id: str,
        tool_name: str,
        args: dict[str, Any],
        result: Any,
        duration_ms: Optional[float] = None,
    ) -> None:
        """Log a tool execution

        Args:
            thread_id: Thread ID
            tool_name: Name of tool called
            args: Tool arguments
            result: Tool result (will be truncated if large)
            duration_ms: Execution time in milliseconds
        """
        # Truncate large results
        result_str = str(result)
        if len(result_str) > 1000:
            result_str = result_str[:1000] + "... (truncated)"

        data = {
            "tool_name": tool_name,
            "args": args,
            "result": result_str,
        }
        if duration_ms:
            data["duration_ms"] = duration_ms

        ThreadLogger._write_event(thread_id, "tool_call", data)

    @staticmethod
    def log_interrupt(
        thread_id: str,
        question: str,
        clarifications: Optional[list[dict]] = None,
        context: Optional[str] = None,
    ) -> None:
        """Log an agent interrupt (asking user for input)

        Args:
            thread_id: Thread ID
            question: Question asked to user
            clarifications: Structured clarifications (if any)
            context: Additional context
        """
        data = {
            "question": question,
        }
        if clarifications:
            data["clarifications_count"] = len(clarifications)
            data["clarification_ids"] = [c.get("id") for c in clarifications]
        if context:
            data["context"] = context[:200]  # Truncate

        ThreadLogger._write_event(thread_id, "interrupt", data)

    @staticmethod
    def log_resume(thread_id: str, answer: str) -> None:
        """Log user answering an interrupt

        Args:
            thread_id: Thread ID
            answer: User's answer
        """
        # Truncate answer if it's JSON or very long
        answer_preview = answer[:200] if len(answer) > 200 else answer

        data = {
            "answer": answer_preview,
            "answer_length": len(answer),
        }

        ThreadLogger._write_event(thread_id, "resume", data)

    @staticmethod
    def log_file_upload(
        thread_id: str,
        filename: str,
        size: int,
        parse_result: Optional[dict[str, Any]] = None,
        saved_path: Optional[str] = None,
    ) -> None:
        """Log a file upload and parse result

        Args:
            thread_id: Thread ID
            filename: Original filename
            size: File size in bytes
            parse_result: Result from parse_receipt (if applicable)
            saved_path: Path where file was saved
        """
        data = {
            "filename": filename,
            "size_bytes": size,
            "size_kb": round(size / 1024, 2),
        }

        if parse_result:
            data["parse_result"] = {
                "merchant": parse_result.get("merchant"),
                "total": parse_result.get("total"),
                "currency": parse_result.get("currency"),
                "date": parse_result.get("date"),
            }

        if saved_path:
            data["saved_path"] = saved_path

        ThreadLogger._write_event(thread_id, "file_upload", data)

    @staticmethod
    def log_error(
        thread_id: str,
        error: str,
        context: Optional[dict[str, Any]] = None,
        stack_trace: Optional[str] = None,
    ) -> None:
        """Log an error

        Args:
            thread_id: Thread ID
            error: Error message
            context: Additional context
            stack_trace: Stack trace (if available)
        """
        data = {
            "error": error,
        }
        if context:
            data["context"] = context
        if stack_trace:
            data["stack_trace"] = stack_trace[:500]  # Truncate

        ThreadLogger._write_event(thread_id, "error", data)

    @staticmethod
    def log_state_change(
        thread_id: str, from_state: str, to_state: str, reason: Optional[str] = None
    ) -> None:
        """Log a thread state change

        Args:
            thread_id: Thread ID
            from_state: Previous state
            to_state: New state
            reason: Why state changed
        """
        data = {
            "from": from_state,
            "to": to_state,
        }
        if reason:
            data["reason"] = reason

        ThreadLogger._write_event(thread_id, "state_change", data)

    @staticmethod
    def log_auto_repair(thread_id: str, issue: str, action: str) -> None:
        """Log when backend auto-repair is triggered

        Args:
            thread_id: Thread ID
            issue: What problem was detected
            action: What action was taken to repair
        """
        data = {
            "issue": issue,
            "action": action,
        }

        ThreadLogger._write_event(thread_id, "auto_repair", data)

    @staticmethod
    def log_report_generated(
        thread_id: str, pdf_url: str, json_url: str, total_amount: Optional[float] = None
    ) -> None:
        """Log when expense report is generated

        Args:
            thread_id: Thread ID
            pdf_url: URL to PDF file
            json_url: URL to JSON file
            total_amount: Total expense amount
        """
        data = {
            "pdf_url": pdf_url,
            "json_url": json_url,
        }
        if total_amount:
            data["total_amount"] = total_amount

        ThreadLogger._write_event(thread_id, "report_generated", data)

    @staticmethod
    def log_frontend_event(
        thread_id: str,
        level: str,
        message: str,
        data: Optional[dict[str, Any]] = None,
        timestamp: Optional[str] = None,
    ) -> None:
        """Log an event from the frontend (browser console)

        Args:
            thread_id: Thread ID
            level: Log level (log, info, warn, error, debug)
            message: Log message
            data: Optional additional data
            timestamp: Optional frontend timestamp (ISO format)
        """
        event_data = {
            "level": level,
            "message": message,
            "source": "frontend",
        }
        if data:
            event_data["data"] = data
        if timestamp:
            event_data["frontend_timestamp"] = timestamp

        ThreadLogger._write_event(thread_id, "frontend_log", event_data)
