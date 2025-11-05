#!/usr/bin/env python3
"""CLI client for expense agent"""
import httpx
import sys
import argparse
import time
import json
import re
import threading
from pathlib import Path
import questionary
from questionary import Choice

API_BASE = "http://localhost:8000"


class Spinner:
    """Simple spinner for showing progress"""
    def __init__(self, message="Processing"):
        self.message = message
        self.running = False
        self.thread = None
        self.frames = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']
        self.frame_index = 0

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._spin)
        self.thread.daemon = True
        self.thread.start()

    def _spin(self):
        while self.running:
            frame = self.frames[self.frame_index % len(self.frames)]
            sys.stdout.write(f'\r{frame} {self.message}...')
            sys.stdout.flush()
            self.frame_index += 1
            time.sleep(0.1)

    def stop(self, final_message=None):
        self.running = False
        if self.thread:
            self.thread.join()
        sys.stdout.write('\r' + ' ' * (len(self.message) + 10) + '\r')  # Clear line
        if final_message:
            print(final_message)
        sys.stdout.flush()


def parse_structured_answer(answer: str, clarifications: list) -> dict | str:
    """
    Parse structured answer format and convert to JSON.

    Supports formats:
    - "1: yes, 2: blue_bottle,hotel"
    - "1: yes  2: blue_bottle,hotel"
    - "payment_method: blue_bottle,hotel. diett: yes"

    Returns:
        dict with parsed answers if structured, else original string for freetext
    """
    # Try to parse numbered format (1: value, 2: value)
    # Match number, colon, then everything until next "number:" or end of string
    # Supports: "1: a,b,c, 2: yes" or "1: a,b,c 2: yes"
    numbered_pattern = r'(\d+)\s*:\s*(.+?)(?:(?:,\s*|\s+)(?=\d+\s*:)|$)'
    numbered_matches = re.findall(numbered_pattern, answer)

    if numbered_matches:
        result = {}
        for num_str, value in numbered_matches:
            num = int(num_str) - 1  # Convert to 0-indexed
            if 0 <= num < len(clarifications):
                clarif = clarifications[num]
                clarif_id = clarif['id']
                value = value.strip()

                # Parse based on kind
                if clarif['kind'] == 'multi_select':
                    # Split comma-separated values
                    result[clarif_id] = [v.strip() for v in value.split(',')]
                else:
                    result[clarif_id] = value

        return result if result else answer

    # Try to parse ID-based format (payment_method: value)
    id_pattern = r'(\w+)\s*:\s*([^.]+?)(?:\.\s*|$)'
    id_matches = re.findall(id_pattern, answer)

    if id_matches:
        result = {}
        clarif_ids = {c['id'] for c in clarifications}

        for key, value in id_matches:
            if key in clarif_ids:
                value = value.strip()
                # Find the clarification to check kind
                clarif = next((c for c in clarifications if c['id'] == key), None)
                if clarif and clarif['kind'] == 'multi_select':
                    result[key] = [v.strip() for v in value.split(',')]
                else:
                    result[key] = value

        return result if result else answer

    # Not structured - return as freetext
    return answer


def validate_structured_answer(parsed: dict, clarifications: list) -> tuple[bool, str]:
    """
    Validate parsed structured answer against clarifications.

    Returns:
        (is_valid, error_message)
    """
    for clarif in clarifications:
        clarif_id = clarif['id']
        value = parsed.get(clarif_id)

        # Check required
        if clarif.get('required', True) and value is None:
            return False, f"❌ Mangler svar på '{clarif['prompt']}'"

        if value is None:
            continue

        # Validate based on kind
        if clarif['kind'] in ['yes_no', 'single_select']:
            # Should be single value
            if isinstance(value, list):
                return False, f"❌ '{clarif['prompt']}' skal ha ett svar, ikke flere"

            # Check if value is valid option
            valid_ids = [opt['id'] for opt in clarif.get('options', [])]
            if valid_ids and value not in valid_ids:
                return False, f"❌ Ugyldig valg '{value}' for '{clarif['prompt']}'. Gyldige: {', '.join(valid_ids)}"

        elif clarif['kind'] == 'multi_select':
            # Should be list
            if not isinstance(value, list):
                value_list = [value]  # Auto-fix single value to list
                parsed[clarif_id] = value_list
            else:
                value_list = value

            # Check if all values are valid options
            valid_ids = [opt['id'] for opt in clarif.get('options', [])]
            if valid_ids:
                invalid = [v for v in value_list if v not in valid_ids]
                if invalid:
                    return False, f"❌ Ugyldige valg {invalid} for '{clarif['prompt']}'. Gyldige: {', '.join(valid_ids)}"

    return True, ""


def ask_interactive_questions(clarifications: list) -> dict:
    """
    Ask interactive questions using questionary.

    Returns:
        dict with answers keyed by clarification id
    """
    answers = {}

    print("\n📋 Strukturerte spørsmål (bruk piltaster og space/enter):\n")

    for clarif in clarifications:
        clarif_id = clarif['id']
        prompt = clarif.get('prompt', '')
        kind = clarif.get('kind', 'freetext')
        options = clarif.get('options', [])
        help_text = clarif.get('help_text', '')

        # Show help text
        if help_text:
            print(f"💡 {help_text}")

        # Ask based on kind
        if kind == 'yes_no':
            # Use confirm for yes/no
            answer = questionary.confirm(
                prompt,
                default=False
            ).ask()

            if answer is None:  # User cancelled (Ctrl+C)
                return None

            # Convert bool to yes/no id
            answers[clarif_id] = "yes" if answer else "no"

        elif kind == 'single_select':
            # Use select for single choice
            choices = [Choice(title=opt.get('label', opt['id']), value=opt['id']) for opt in options]

            answer = questionary.select(
                prompt,
                choices=choices
            ).ask()

            if answer is None:
                return None

            answers[clarif_id] = answer

        elif kind == 'multi_select':
            # Use checkbox for multiple choices
            choices = [Choice(title=opt.get('label', opt['id']), value=opt['id']) for opt in options]

            answer = questionary.checkbox(
                prompt,
                choices=choices
            ).ask()

            if answer is None:
                return None

            answers[clarif_id] = answer

        else:  # freetext
            answer = questionary.text(prompt).ask()

            if answer is None:
                return None

            answers[clarif_id] = answer

        print()  # Empty line between questions

    return answers


def create_run(raw_text: str, navn: str, sted: str | None) -> str:
    """Create new agent run"""
    try:
        metadata = {"navn": navn}
        if sted:
            metadata["sted"] = sted

        response = httpx.post(
            f"{API_BASE}/runs",
            json={
                "raw_text": raw_text,
                "metadata": metadata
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
    """Submit answer to interrupt

    Raises:
        httpx.HTTPError: If API request fails
    """
    response = httpx.post(
        f"{API_BASE}/runs/{run_id}/answer",
        json={"answer": answer},
        timeout=120.0  # Longer timeout for agent processing
    )
    response.raise_for_status()
    return response.json()


def upload_files(file_paths: list[str], navn: str) -> str:
    """Upload multiple files and create run"""
    try:
        import mimetypes

        # Prepare files list for multipart upload
        files_to_upload = []

        for file_path in file_paths:
            # Determine file type
            mime_type, _ = mimetypes.guess_type(file_path)

            if not mime_type:
                # Try to detect from extension
                if file_path.endswith('.txt'):
                    mime_type = 'text/plain'
                elif file_path.endswith('.pdf'):
                    mime_type = 'application/pdf'
                elif file_path.endswith(('.jpg', '.jpeg')):
                    mime_type = 'image/jpeg'
                elif file_path.endswith('.png'):
                    mime_type = 'image/png'

            # Open file and add to list
            # Note: We need to keep file handles open until after the request
            file_handle = open(file_path, 'rb')
            files_to_upload.append(('receipts', (file_path, file_handle, mime_type)))

        try:
            data = {'navn': navn}

            # Start spinner while waiting for upload + parsing
            num_files = len(file_paths)
            spinner = Spinner(f"Laster opp og parser {num_files} kvitteringer (tar ~{num_files * 5}-{num_files * 10}s)")
            spinner.start()

            try:
                response = httpx.post(
                    f"{API_BASE}/upload",
                    files=files_to_upload,
                    data=data,
                    timeout=180.0  # 3 minutes for parsing multiple receipts + reflection + agent
                )
                response.raise_for_status()
                run_id = response.json()["run_id"]

                spinner.stop(f"✅ Opprettet run: {run_id}")
                return run_id
            except Exception as e:
                spinner.stop()
                raise
        finally:
            # Close all file handles
            for _, (_, file_handle, _) in files_to_upload:
                file_handle.close()

    except httpx.HTTPError as e:
        print(f"❌ Error uploading files: {e}")
        sys.exit(1)
    except FileNotFoundError as e:
        print(f"❌ File not found: {e}")
        sys.exit(1)


def upload_file(file_path: str, navn: str) -> str:
    """Upload single file and create run"""
    return upload_files([file_path], navn)


def main():
    parser = argparse.ArgumentParser(description="Reiseregning Agent CLI")
    parser.add_argument("--file", help="Path to receipt file (TXT, PDF, JPG, PNG)")
    parser.add_argument("--navn", required=True, help="Your name")
    parser.add_argument("--test-fixtures", action="store_true",
                       help="Upload all test receipts from fixtures/receipts/")
    args = parser.parse_args()

    # Handle test fixtures mode
    if args.test_fixtures:
        import os
        from pathlib import Path

        fixtures_dir = Path(__file__).parent.parent / "fixtures" / "receipts"
        if not fixtures_dir.exists():
            print(f"❌ Fixtures directory not found: {fixtures_dir}")
            sys.exit(1)

        # Get all receipt files
        receipt_files = []
        for ext in ['*.txt', '*.pdf', '*.jpg', '*.jpeg', '*.png']:
            receipt_files.extend(fixtures_dir.glob(ext))

        if not receipt_files:
            print(f"❌ No receipt files found in {fixtures_dir}")
            sys.exit(1)

        receipt_paths = [str(f) for f in sorted(receipt_files)]

        print(f"📄 Laster opp {len(receipt_paths)} test-kvitteringer...")
        for path in receipt_paths:
            print(f"   - {Path(path).name}")
        print()

        # Upload all files
        run_id = upload_files(receipt_paths, args.navn)
        print()  # Newline after upload

    elif args.file:
        print(f"📄 Laster opp kvittering fra {args.file}...")

        # Upload file and create run
        run_id = upload_file(args.file, args.navn)
        print(f"✅ Opprettet run: {run_id}\n")

    else:
        print("❌ Either --file or --test-fixtures is required")
        parser.print_help()
        sys.exit(1)

    # Poll for completion or interrupt
    max_polls = 120  # Max 120 seconds
    spinner = Spinner("Venter på agent")
    spinner.start()

    for poll_count in range(max_polls):
        time.sleep(1)  # Politeness delay
        status_data = get_status(run_id)

        if status_data["status"] == "waiting_user":
            spinner.stop()  # Stop spinner before showing question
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
            clarifications = interrupt.get("clarifications", [])

            if context:
                print(f"ℹ️  Kontekst: {context}\n")

            # Input loop with validation
            while True:
                if clarifications:
                    # Use interactive questionary interface
                    parsed = ask_interactive_questions(clarifications)

                    if parsed is None:
                        # User cancelled (Ctrl+C)
                        print("\n❌ Avbrutt")
                        sys.exit(0)

                    # Convert to JSON string for realistic frontend simulation
                    print(f"\n✅ Strukturert svar: {json.dumps(parsed, ensure_ascii=False, indent=2)}")
                    final_answer = json.dumps(parsed, ensure_ascii=False)

                else:
                    # No clarifications, use simple text input
                    answer = input(f"❓ {question} ")
                    final_answer = answer

                # Submit answer with error handling
                answer_spinner = Spinner("Sender svar og venter på agent")
                answer_spinner.start()

                try:
                    result = submit_answer(run_id, final_answer)
                    answer_spinner.stop()
                    break  # Success, exit input loop
                except Exception as e:
                    answer_spinner.stop()
                    print(f"❌ Feil ved sending av svar: {e}")
                    retry = input("Prøv igjen? (ja/nei): ")
                    if retry.lower() != "ja":
                        print("❌ Avbryter...")
                        sys.exit(1)

            # Check if done or another interrupt
            if result["status"] == "done":
                print("✅ Ferdig!\n")
                print("📋 Rapport:\n")
                print(result["report_md"])
                break
            else:
                # Restart spinner for next poll
                spinner = Spinner("Venter på agent")
                spinner.start()

        elif status_data["status"] == "done":
            spinner.stop()
            print("✅ Ferdig!\n")
            print("📋 Rapport:\n")
            print(status_data["report_md"])
            break

        # Status is "running" - spinner continues
    else:
        spinner.stop()
        print("❌ Timeout - agent did not complete")
        sys.exit(1)


if __name__ == "__main__":
    main()
