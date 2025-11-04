#!/usr/bin/env python3
"""CLI client for expense agent"""
import httpx
import sys
import argparse
import time

API_BASE = "http://localhost:8000"


def create_run(raw_text: str, navn: str, sted: str) -> str:
    """Create new agent run"""
    try:
        response = httpx.post(
            f"{API_BASE}/runs",
            json={
                "raw_text": raw_text,
                "metadata": {"navn": navn, "sted": sted}
            },
            timeout=60.0
        )
        response.raise_for_status()
        data = response.json()
        return data["run_id"]
    except httpx.HTTPError as e:
        print(f"❌ Error creating run: {e}")
        sys.exit(1)


def get_status(run_id: str) -> dict:
    """Get run status"""
    try:
        response = httpx.get(
            f"{API_BASE}/runs/{run_id}/status",
            timeout=30.0
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as e:
        print(f"❌ Error getting status: {e}")
        sys.exit(1)


def submit_answer(run_id: str, answer: str) -> dict:
    """Submit answer to interrupt"""
    try:
        response = httpx.post(
            f"{API_BASE}/runs/{run_id}/answer",
            json={"answer": answer},
            timeout=60.0
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as e:
        print(f"❌ Error submitting answer: {e}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Reiseregning Agent CLI")
    parser.add_argument("--file", required=True, help="Path to receipt text file")
    parser.add_argument("--navn", required=True, help="Your name")
    parser.add_argument("--sted", required=True, help="Your location")
    args = parser.parse_args()

    # Read receipt
    try:
        with open(args.file, "r", encoding="utf-8") as f:
            raw_text = f.read()
    except FileNotFoundError:
        print(f"❌ File not found: {args.file}")
        sys.exit(1)

    print(f"📄 Laster opp kvittering fra {args.file}...")

    # Create run
    run_id = create_run(raw_text, args.navn, args.sted)
    print(f"✅ Opprettet run: {run_id}\n")

    # Poll for completion or interrupt
    max_polls = 60  # Max 60 seconds
    for _ in range(max_polls):
        time.sleep(1)  # Politeness delay
        status_data = get_status(run_id)

        if status_data["status"] == "waiting_user":
            # Show latest messages
            messages = status_data.get("messages", [])
            for msg in messages[-3:]:  # Last 3 messages
                role = msg.get("role", "")
                content = msg.get("content", "")
                if role == "assistant":
                    print(f"🤖 Agent: {content}\n")

            # Get user input
            interrupt = status_data.get("interrupt", {})
            question = interrupt.get("question", "Svar:")
            context = interrupt.get("context", "")

            if context:
                print(f"ℹ️  Kontekst: {context}\n")

            answer = input(f"❓ {question} ")

            # Submit answer
            print("\n⏳ Sender svar...\n")
            result = submit_answer(run_id, answer)

            # Check if done or another interrupt
            if result["status"] == "done":
                print("✅ Ferdig!\n")
                print("📋 Rapport:\n")
                print(result["report_md"])
                break

        elif status_data["status"] == "done":
            print("✅ Ferdig!\n")
            print("📋 Rapport:\n")
            print(status_data["report_md"])
            break

        else:
            print("⏳ Agent jobber...")
    else:
        print("❌ Timeout - agent did not complete")
        sys.exit(1)


if __name__ == "__main__":
    main()
