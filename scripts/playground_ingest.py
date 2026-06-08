import argparse
import asyncio
import json
from typing import Any

import httpx


DEFAULT_TRANSCRIPT = "User: I tried apple latest mobile and i just loved it.\nAssistant: Got it."


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Post a sample transcript to the local ingestion API.",
    )
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="Base API URL. Defaults to http://127.0.0.1:8000.",
    )
    parser.add_argument(
        "--transcript",
        default=DEFAULT_TRANSCRIPT,
        help="Transcript text to submit.",
    )
    parser.add_argument(
        "--metadata",
        default='{"source": "playground"}',
        help="JSON metadata object.",
    )
    parser.add_argument(
        "--idempotency-key",
        default=None,
        help="Optional idempotency key.",
    )
    return parser.parse_args()


def parse_metadata(raw_metadata: str) -> dict[str, Any]:
    metadata = json.loads(raw_metadata)
    if not isinstance(metadata, dict):
        raise ValueError("--metadata must be a JSON object")
    return metadata


async def main() -> None:
    args = parse_args()
    payload: dict[str, Any] = {
        "transcript": args.transcript,
        "metadata": parse_metadata(args.metadata),
    }
    if args.idempotency_key is not None:
        payload["idempotency_key"] = args.idempotency_key

    async with httpx.AsyncClient(base_url=args.api_url, timeout=30) as client:
        response = await client.post("/transcripts", json=payload)

    print(f"POST {args.api_url.rstrip('/')}/transcripts")
    print(f"Status: {response.status_code}")
    try:
        print(json.dumps(response.json(), indent=2))
    except json.JSONDecodeError:
        print(response.text)
    response.raise_for_status()


if __name__ == "__main__":
    asyncio.run(main())
