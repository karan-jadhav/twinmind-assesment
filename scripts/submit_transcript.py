import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import httpx


DEFAULT_TRANSCRIPT = """\
User: I am planning a small trip to Seattle next month for a backend systems meetup.
Assistant: Sounds good. Do you want me to remember anything for planning?
User: Yes, I prefer morning flights and I usually stay near public transit.
User: Also remember that I do not like seafood, but I am always happy with Thai food.
Assistant: Noted. I will keep those travel and food preferences in mind.
"""

TERMINAL_JOB_STATUSES = {"completed", "failed"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Submit a transcript to the local ingestion API and poll job status.",
    )
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="Base API URL. Defaults to http://127.0.0.1:8000.",
    )
    parser.add_argument(
        "--transcript",
        default=DEFAULT_TRANSCRIPT,
        help="Transcript text to submit. Use '-' to read from stdin.",
    )
    parser.add_argument(
        "--transcript-file",
        type=Path,
        default=None,
        help="Read transcript text from a file instead of --transcript.",
    )
    parser.add_argument(
        "--metadata",
        default='{"source": "manual-script"}',
        help="JSON metadata object.",
    )
    parser.add_argument(
        "--idempotency-key",
        default=None,
        help="Optional idempotency key.",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Submit the transcript but do not poll job status.",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=2.0,
        help="Seconds between job status checks. Defaults to 2.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Maximum seconds to poll job status. Defaults to 120.",
    )
    return parser.parse_args()


def load_transcript(args: argparse.Namespace) -> str:
    if args.transcript_file is not None:
        return args.transcript_file.read_text(encoding="utf-8").strip()
    if args.transcript == "-":
        return input_stdin().strip()
    return args.transcript.strip()


def input_stdin() -> str:
    import sys

    return sys.stdin.read()


def parse_metadata(raw_metadata: str) -> dict[str, Any]:
    metadata = json.loads(raw_metadata)
    if not isinstance(metadata, dict):
        raise ValueError("--metadata must be a JSON object")
    return metadata


def print_json(label: str, payload: Any) -> None:
    print(label)
    print(json.dumps(payload, indent=2))


async def submit_transcript(
    client: httpx.AsyncClient,
    *,
    transcript: str,
    metadata: dict[str, Any],
    idempotency_key: str | None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "transcript": transcript,
        "metadata": metadata,
    }
    if idempotency_key is not None:
        payload["idempotency_key"] = idempotency_key

    response = await client.post("/transcripts", json=payload)
    print(f"POST {client.base_url}transcripts")
    print(f"Status: {response.status_code}")
    try:
        response_payload = response.json()
        print_json("Response:", response_payload)
    except json.JSONDecodeError:
        print(response.text)
        response.raise_for_status()
        raise

    response.raise_for_status()
    return response_payload


async def poll_job_status(
    client: httpx.AsyncClient,
    *,
    job_id: str,
    poll_interval: float,
    timeout: float,
) -> dict[str, Any]:
    deadline = asyncio.get_running_loop().time() + timeout
    latest_payload: dict[str, Any] = {}

    while True:
        response = await client.get(f"/transcripts/jobs/{job_id}")
        response.raise_for_status()
        latest_payload = response.json()
        status = latest_payload["status"]
        print(f"Job {job_id}: {status}")

        if status in TERMINAL_JOB_STATUSES:
            print_json("Final job status:", latest_payload)
            return latest_payload

        if asyncio.get_running_loop().time() >= deadline:
            print_json("Latest job status before timeout:", latest_payload)
            raise TimeoutError(f"Timed out waiting for job {job_id}")

        await asyncio.sleep(poll_interval)


async def main() -> None:
    args = parse_args()
    transcript = load_transcript(args)
    metadata = parse_metadata(args.metadata)

    async with httpx.AsyncClient(base_url=args.api_url, timeout=30) as client:
        response_payload = await submit_transcript(
            client,
            transcript=transcript,
            metadata=metadata,
            idempotency_key=args.idempotency_key,
        )
        if args.no_wait:
            return

        await poll_job_status(
            client,
            job_id=response_payload["job_id"],
            poll_interval=args.poll_interval,
            timeout=args.timeout,
        )


if __name__ == "__main__":
    asyncio.run(main())
