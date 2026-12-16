#!/usr/bin/env python3
"""Credential-isolating loopback proxy for an AIHub-backed Codex trial.

The AIHub key is read once from stdin and is never written to disk or exposed
to the unprivileged optimization agent.  The proxy is intended to run as root
while Codex and its shell tools run as the task user.
"""

from __future__ import annotations

import argparse
import http.server
import itertools
import json
import os
import sys
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import requests


HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}

UPSTREAM_QUOTA_BACKOFF_SECONDS = (0, 5, 15, 30, 60, 120)


def relay_gemini_nonstream_path(path: str) -> str:
    """Map a Gemini SSE request to the relay's supported JSON endpoint."""
    parts = urlsplit(path)
    if not (parts.path.startswith("/v1beta/models/")
            and parts.path.endswith(":streamGenerateContent")):
        raise ValueError("not a Gemini model stream path")
    query = urlencode([(name, value) for name, value in parse_qsl(parts.query)
                       if name.lower() not in {"alt", "key"}])
    return urlunsplit(("", "", parts.path[:-len(":streamGenerateContent")]
                       + ":generateContent", query, ""))


def gemini_json_as_sse(payload: bytes) -> bytes:
    """A single complete GenerateContentResponse is a valid Gemini SSE event."""
    parsed = json.loads(payload)
    if not isinstance(parsed, dict) or "candidates" not in parsed:
        raise ValueError("Gemini response lacks candidates")
    return b"data: " + json.dumps(parsed, separators=(",", ":")).encode() + b"\n\n"


def pair_response_tool_outputs(items: object) -> object:
    """Put each completed function call next to its own result for AIHub.

    Codex can emit several calls and an assistant message before supplying
    their outputs. AIHub's standard Responses route requires an output to
    immediately follow its matching call. Preserve item contents and the
    original order of calls and non-tool messages.
    """
    if not isinstance(items, list):
        return items
    outputs: dict[str, list[int]] = {}
    for index, item in enumerate(items):
        if isinstance(item, dict) and item.get("type") == "function_call_output":
            call_id = item.get("call_id")
            if isinstance(call_id, str):
                outputs.setdefault(call_id, []).append(index)
    used: set[int] = set()
    paired = []
    for index, item in enumerate(items):
        if index in used:
            continue
        paired.append(item)
        if not isinstance(item, dict) or item.get("type") != "function_call":
            continue
        call_id = item.get("call_id")
        if not isinstance(call_id, str):
            continue
        matches = outputs.get(call_id)
        if matches:
            output_index = matches.pop(0)
            if output_index > index:
                paired.append(items[output_index])
                used.add(output_index)
    return paired


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--upstream", default="http://api.aihub.woa.com")
    parser.add_argument("--relay", action="store_true",
                        help="forward an exact bearer token to a non-AIHub relay")
    parser.add_argument("--provider")
    parser.add_argument("--gemini-vertex", action="store_true",
                        help="map Gemini API v1beta model paths to AIHub Vertex passthrough")
    parser.add_argument("--cache-task-id", required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    key = sys.stdin.readline().strip()
    if not key:
        raise SystemExit("AIHub key was not supplied on stdin")

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, _format: str, *_args: object) -> None:
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            upstream_path = self.path
            gemini_stream_shim = (
                args.relay and upstream_path.startswith("/v1beta/models/")
                and urlsplit(upstream_path).path.endswith(":streamGenerateContent")
            )
            if args.relay and upstream_path.startswith("/v1beta/"):
                print(
                    json.dumps({"gemini_relay_request_path": upstream_path.split("?", 1)[0]}),
                    file=sys.stderr,
                    flush=True,
                )
            if gemini_stream_shim:
                upstream_path = relay_gemini_nonstream_path(upstream_path)
            if args.gemini_vertex and upstream_path.startswith("/v1beta/models/"):
                upstream_path = upstream_path.replace(
                    "/v1beta/models/", "/v1beta1/publishers/google/models/", 1
                )
            # Codex emits OpenAI's nested Responses reasoning object.  AIHub's
            # standard Responses route exposes the cross-provider spelling as
            # a scalar `reasoning_effort`, which is also what the corresponding
            # model Quick Start panels document.
            if self.path.startswith("/standard/v1/responses"):
                try:
                    payload = json.loads(body)
                    payload["input"] = pair_response_tool_outputs(payload.get("input"))
                    reasoning = payload.pop("reasoning", None)
                    if isinstance(reasoning, dict) and reasoning.get("effort"):
                        payload["reasoning_effort"] = reasoning["effort"]
                    tools = payload.get("tools")
                    if isinstance(tools, list):
                        # Cross-provider Responses currently accepts function
                        # tools but not OpenAI namespace/web-search tool kinds.
                        # The science tasks need only the local shell/file
                        # function tools; dropping the unsupported declarations
                        # lets Codex retain its native execution loop.
                        dropped = [
                            tool.get("type")
                            for tool in tools
                            if isinstance(tool, dict) and tool.get("type") != "function"
                        ]
                        payload["tools"] = [
                            tool
                            for tool in tools
                            if isinstance(tool, dict) and tool.get("type") == "function"
                        ]
                    else:
                        dropped = []
                    if dropped:
                        print(
                            json.dumps({"dropped_standard_response_tool_types": dropped}),
                            file=sys.stderr,
                            flush=True,
                        )
                    body = json.dumps(payload, separators=(",", ":")).encode()
                except (TypeError, ValueError):
                    pass
            headers = {
                name: value
                for name, value in self.headers.items()
                if name.lower() not in HOP_BY_HOP | {
                    "authorization", "x-api-key", "x-goog-api-key",
                    "host", "content-length"
                }
            }
            parameters = []
            if args.provider:
                parameters.append(f"provider={args.provider}")
            parameters.append(f"cache_task_id={args.cache_task_id}")
            headers["Authorization"] = (
                f"Bearer {key}" if args.relay
                else f"Bearer {key}?{'&'.join(parameters)}"
            )
            headers["Content-Length"] = str(len(body))
            session = requests.Session()
            session.trust_env = False
            buffered_response = None
            for attempt, delay in enumerate(UPSTREAM_QUOTA_BACKOFF_SECONDS):
                if delay:
                    time.sleep(delay)
                buffered_response = None
                prefix_chunks = ()
                response = session.post(
                    args.upstream.rstrip("/") + upstream_path,
                    data=body,
                    headers=headers,
                    timeout=900,
                    stream=True,
                )
                if response.status_code in (400, 429):
                    buffered_response = response.content
                    lowered = buffered_response.lower()
                    if response.status_code == 400 and b'"3002"' in lowered and b'tool call result does not follow tool call' in lowered:
                        try:
                            request_payload = json.loads(body)
                            input_items = request_payload.get("input", [])
                            print(json.dumps({
                                "event": "responses_tool_order_error",
                                "previous_response_id_present": bool(request_payload.get("previous_response_id")),
                                "input_item_shapes": [
                                    {
                                        "type": item.get("type"),
                                        "call_id": item.get("call_id"),
                                        "id": item.get("id"),
                                    }
                                    for item in input_items if isinstance(item, dict)
                                ][:80],
                            }), file=sys.stderr, flush=True)
                        except (TypeError, ValueError):
                            pass
                    quota_exhausted = (
                        b"upstreamquotaexhausted" in lowered
                        or b"credit balance is too low" in lowered
                    )
                    deployment_cooldown = b"no deployments available for selected model" in lowered
                    token_rate_limited = (
                        response.status_code == 429
                        or b"token rate limit" in lowered
                        or b"rate limit exceeded" in lowered
                    )
                    if (quota_exhausted or deployment_cooldown or token_rate_limited) and attempt + 1 < len(UPSTREAM_QUOTA_BACKOFF_SECONDS):
                        print(
                            json.dumps({
                                "event": (
                                    "retry_token_rate_limit" if token_rate_limited else
                                    "retry_upstream_quota_exhausted" if quota_exhausted else
                                    "retry_deployment_cooldown"
                                ),
                                "attempt": attempt + 1,
                                "next_delay_seconds": UPSTREAM_QUOTA_BACKOFF_SECONDS[attempt + 1],
                            }),
                            file=sys.stderr,
                            flush=True,
                        )
                        response.close()
                        continue
                if (
                    response.status_code == 200
                    and response.headers.get("content-type", "").lower().startswith("text/event-stream")
                ):
                    # Some relays return HTTP 200 and then an SSE error before
                    # any model output. Inspect only the first upstream chunk
                    # before sending headers to the agent. A normal stream is
                    # forwarded byte-for-byte, including this chunk.
                    stream_chunks = response.iter_content(64 * 1024)
                    first_chunk = next(stream_chunks, b"")
                    lowered = first_chunk.lower()
                    first_error = lowered.find(b"event: error")
                    before_error = lowered[:first_error] if first_error >= 0 else lowered
                    no_output_before_error = not any(
                        marker in before_error
                        for marker in (
                            b"event: response.output",
                            b"event: response.content_part",
                        )
                    )
                    sse_rate_limited = (
                        first_error >= 0
                        and no_output_before_error
                        and (
                            b"rate limit" in lowered
                            or b"rate_limit" in lowered
                            or b"quota" in lowered
                        )
                    )
                    if sse_rate_limited and attempt + 1 < len(UPSTREAM_QUOTA_BACKOFF_SECONDS):
                        print(
                            json.dumps({
                                "event": "retry_sse_token_rate_limit",
                                "attempt": attempt + 1,
                                "next_delay_seconds": UPSTREAM_QUOTA_BACKOFF_SECONDS[attempt + 1],
                            }),
                            file=sys.stderr,
                            flush=True,
                        )
                        response.close()
                        continue
                    prefix_chunks = (first_chunk,)
                else:
                    stream_chunks = response.iter_content(64 * 1024)
                break
            if gemini_stream_shim and response.status_code == 200:
                try:
                    event = gemini_json_as_sse(response.content)
                except (ValueError, TypeError) as error:
                    print(json.dumps({"event": "gemini_stream_shim_bad_json",
                                      "error": type(error).__name__}),
                          file=sys.stderr, flush=True)
                    self.send_error(502, "Gemini relay returned invalid JSON")
                    self.close_connection = True
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(event)
                self.wfile.flush()
                self.close_connection = True
                return
            self.send_response(response.status_code)
            for name, value in response.headers.items():
                if name.lower() not in HOP_BY_HOP | {"content-length", "connection"}:
                    self.send_header(name, value)
            self.send_header("Connection", "close")
            self.end_headers()
            chunks = (
                (buffered_response,)
                if buffered_response is not None
                else itertools.chain(prefix_chunks, stream_chunks)
            )
            for chunk in chunks:
                self.wfile.write(chunk)
                self.wfile.flush()
            self.close_connection = True

    server = http.server.ThreadingHTTPServer((args.listen, args.port), Handler)
    os.environ.clear()
    server.serve_forever()


if __name__ == "__main__":
    main()
