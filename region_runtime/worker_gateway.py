"""
Public Worker API gateway.

Only explicitly allowed Worker actions are forwarded to the
private Region Runtime. Internal control, consensus, queue
administration and inspection actions are never forwarded.
"""

import argparse
import json
import urllib.error
import urllib.request

from http.server import (
    BaseHTTPRequestHandler,
    ThreadingHTTPServer,
)


DEFAULT_HOST = "127.0.0.1"

DEFAULT_PORT = 9102

DEFAULT_RUNTIME_URL = (
    "http://127.0.0.1:9001"
)

MAX_BODY_BYTES = 64 * 1024

UPSTREAM_TIMEOUT_SECONDS = 35


ALLOWED_ACTIONS = frozenset(
    {
        "worker_attach",
        "heartbeat",
        "poll_work",
        "submit_work",
        "worker_reward",
        "worker_claim_prepare",
        "worker_claim_finalize",
        "worker_detach",
    }
)


PUBLIC_ACTION_NAMES = {
    "worker_attach":
        "worker_attach",
    "worker_heartbeat":
        "heartbeat",
    "worker_poll":
        "poll_work",
    "worker_submit":
        "submit_work",
    "worker_reward":
        "worker_reward",
    "worker_claim_prepare":
        "worker_claim_prepare",
    "worker_claim_finalize":
        "worker_claim_finalize",
    "worker_detach":
        "worker_detach",
}


def _json_bytes(
    value,
):
    return json.dumps(
        value,
        separators=(
            ",",
            ":",
        ),
        allow_nan=False,
    ).encode(
        "utf-8"
    )


def _read_json_body(
    handler,
):
    content_type = handler.headers.get(
        "Content-Type",
        "",
    )

    if (
        content_type.split(
            ";",
            1,
        )[0].strip().lower()
        != "application/json"
    ):
        raise ValueError(
            "Content-Type must be "
            "application/json"
        )

    length_text = handler.headers.get(
        "Content-Length"
    )

    if length_text is None:
        raise ValueError(
            "Content-Length is required"
        )

    try:
        length = int(
            length_text
        )
    except ValueError as exc:
        raise ValueError(
            "Invalid Content-Length"
        ) from exc

    if (
        length <= 0
        or length > MAX_BODY_BYTES
    ):
        raise ValueError(
            "Invalid request body size"
        )

    raw = handler.rfile.read(
        length
    )

    if len(raw) != length:
        raise ValueError(
            "Incomplete request body"
        )

    try:
        body = json.loads(
            raw.decode(
                "utf-8"
            )
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        raise ValueError(
            "Invalid JSON request"
        ) from exc

    if not isinstance(
        body,
        dict,
    ):
        raise ValueError(
            "JSON request must be an object"
        )

    return body


def _forward(
    runtime_url,
    body,
):
    action = body.get(
        "action"
    )

    mapped_action = (
        PUBLIC_ACTION_NAMES.get(
            action
        )
    )

    if mapped_action is None:
        raise PermissionError(
            "Worker action is not allowed"
        )

    if mapped_action not in ALLOWED_ACTIONS:
        raise PermissionError(
            "Worker action is not allowed"
        )

    forwarded = dict(
        body
    )

    forwarded["action"] = (
        mapped_action
    )

    request = urllib.request.Request(
        runtime_url,
        data=_json_bytes(
            forwarded
        ),
        headers={
            "Content-Type":
                "application/json",
            "Accept":
                "application/json",
            "User-Agent":
                "DigitWorldWorkerGateway/1",
        },
        method="POST",
    )

    try:
        response = urllib.request.urlopen(
            request,
            timeout=(
                UPSTREAM_TIMEOUT_SECONDS
            ),
        )

    except urllib.error.HTTPError as exc:
        response = exc

    with response:
        status = getattr(
            response,
            "status",
            response.getcode(),
        )

        content_type = (
            response.headers.get(
                "Content-Type",
                "",
            )
        )

        raw = response.read(
            MAX_BODY_BYTES + 1
        )

    if len(raw) > MAX_BODY_BYTES:
        raise ValueError(
            "Runtime response is too large"
        )

    try:
        data = json.loads(
            raw.decode(
                "utf-8"
            )
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        raise ValueError(
            "Runtime returned invalid JSON"
        ) from exc

    if not isinstance(
        data,
        dict,
    ):
        raise ValueError(
            "Runtime returned invalid JSON"
        )

    if (
        content_type
        and "application/json"
        not in content_type.lower()
    ):
        raise ValueError(
            "Runtime returned invalid "
            "Content-Type"
        )

    if not isinstance(
        status,
        int,
    ):
        status = 502

    return status, data


def make_handler(
    runtime_url,
):
    class Handler(
        BaseHTTPRequestHandler
    ):

        server_version = (
            "DigitWorldWorkerGateway/1"
        )

        sys_version = ""

        def log_message(
            self,
            format_string,
            *args,
        ):
            print(
                (
                    "WORKER_GATEWAY "
                    + (
                        format_string
                        % args
                    )
                ),
                flush=True,
            )

        def reply(
            self,
            status,
            payload,
        ):
            raw = _json_bytes(
                payload
            )

            self.send_response(
                status
            )

            self.send_header(
                "Content-Type",
                "application/json",
            )

            self.send_header(
                "Cache-Control",
                "no-store",
            )

            self.send_header(
                "X-Content-Type-Options",
                "nosniff",
            )

            self.send_header(
                "Content-Length",
                str(
                    len(raw)
                ),
            )

            self.end_headers()

            self.wfile.write(
                raw
            )

        def do_GET(
            self,
        ):
            if self.path.rstrip(
                "/"
            ) == "/health":
                return self.reply(
                    200,
                    {
                        "ok": True,
                        "service":
                            "worker-gateway",
                    },
                )

            return self.reply(
                404,
                {
                    "ok": False,
                    "error":
                        "Not found",
                },
            )

        def do_HEAD(
            self,
        ):
            if self.path.rstrip(
                "/"
            ) == "/health":
                self.send_response(
                    200
                )

                self.send_header(
                    "Content-Type",
                    "application/json",
                )

                self.send_header(
                    "Cache-Control",
                    "no-store",
                )

                self.send_header(
                    "Content-Length",
                    "0",
                )

                self.end_headers()

                return

            self.send_response(
                404
            )

            self.send_header(
                "Content-Type",
                "application/json",
            )

            self.send_header(
                "Content-Length",
                "0",
            )

            self.end_headers()

        def do_POST(
            self,
        ):
            if self.path.rstrip(
                "/"
            ) not in (
                "",
                "/",
            ):
                return self.reply(
                    404,
                    {
                        "ok": False,
                        "error":
                            "Not found",
                    },
                )

            try:
                body = _read_json_body(
                    self
                )

                status, result = (
                    _forward(
                        runtime_url,
                        body,
                    )
                )

                return self.reply(
                    status,
                    result,
                )

            except PermissionError:
                return self.reply(
                    403,
                    {
                        "ok": False,
                        "error":
                            "Worker action "
                            "is not allowed",
                    },
                )

            except ValueError as exc:
                return self.reply(
                    400,
                    {
                        "ok": False,
                        "error":
                            str(exc),
                    },
                )

            except Exception:
                return self.reply(
                    502,
                    {
                        "ok": False,
                        "error":
                            "Worker gateway "
                            "upstream failure",
                    },
                )

    return Handler


def serve(
    *,
    host=DEFAULT_HOST,
    port=DEFAULT_PORT,
    runtime_url=(
        DEFAULT_RUNTIME_URL
    ),
):
    if host not in (
        "127.0.0.1",
        "localhost",
        "::1",
    ):
        raise ValueError(
            "Worker Gateway must bind "
            "to loopback only"
        )

    if not isinstance(
        port,
        int,
    ):
        raise TypeError(
            "port must be an integer"
        )

    if (
        port <= 0
        or port > 65535
    ):
        raise ValueError(
            "Invalid port"
        )

    if not isinstance(
        runtime_url,
        str,
    ):
        raise TypeError(
            "runtime_url must be a string"
        )

    if not runtime_url.startswith(
        "http://127.0.0.1:"
    ):
        raise ValueError(
            "Runtime URL must use "
            "loopback HTTP"
        )

    server = ThreadingHTTPServer(
        (
            host,
            port,
        ),
        make_handler(
            runtime_url
        ),
    )

    print(
        (
            "Worker Gateway listening on "
            f"{host}:{port}"
        ),
        flush=True,
    )

    server.serve_forever()


def main(
):
    parser = argparse.ArgumentParser(
        description=(
            "Digit World HTTPS Worker "
            "Gateway upstream"
        )
    )

    parser.add_argument(
        "--host",
        choices=(
            "127.0.0.1",
            "localhost",
            "::1",
        ),
        default=DEFAULT_HOST,
    )

    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
    )

    parser.add_argument(
        "--runtime-url",
        default=(
            DEFAULT_RUNTIME_URL
        ),
    )

    args = parser.parse_args()

    serve(
        host=args.host,
        port=args.port,
        runtime_url=(
            args.runtime_url
        ),
    )


if __name__ == "__main__":
    main()
