import json
import urllib.error
import urllib.request


class HttpPeer:

    def __init__(
        self,
        endpoint,
        *,
        rpc_path="/rpc",
        user_agent="DigitWorldWorker/1",
    ):
        if not isinstance(
            endpoint,
            str,
        ):
            raise TypeError(
                "endpoint must be a string"
            )

        endpoint = endpoint.strip()

        if not endpoint:
            raise ValueError(
                "endpoint is required"
            )

        if not isinstance(
            rpc_path,
            str,
        ):
            raise TypeError(
                "rpc_path must be a string"
            )

        if not rpc_path.startswith(
            "/"
        ):
            raise ValueError(
                "rpc_path must start with /"
            )

        if not isinstance(
            user_agent,
            str,
        ):
            raise TypeError(
                "user_agent must be a string"
            )

        if not user_agent:
            raise ValueError(
                "user_agent is required"
            )

        self.endpoint = (
            endpoint.rstrip("/")
        )

        self.rpc_path = rpc_path

        self.user_agent = user_agent

    @property
    def request_url(
        self,
    ):
        if self.rpc_path == "/":
            return (
                self.endpoint
                + "/"
            )

        return (
            self.endpoint
            + self.rpc_path
        )

    def call(
        self,
        action,
        **payload,
    ):
        body = {
            "action": action,
        }

        body.update(
            payload
        )

        raw = json.dumps(
            body,
            separators=(
                ",",
                ":",
            ),
            allow_nan=False,
        ).encode(
            "utf-8"
        )

        req = urllib.request.Request(
            self.request_url,
            data=raw,
            headers={
                "Content-Type":
                    "application/json",
                "Accept":
                    "application/json",
                "User-Agent":
                    self.user_agent,
            },
            method="POST",
        )

        try:
            response = (
                urllib.request.urlopen(
                    req,
                    timeout=30,
                )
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

            response_raw = (
                response.read()
            )

        if not response_raw:
            raise ValueError(
                "Empty HTTP response; "
                f"status={status}"
            )

        try:
            response_text = (
                response_raw.decode(
                    "utf-8"
                )
            )
        except UnicodeDecodeError:
            response_text = (
                response_raw.decode(
                    "utf-8",
                    errors="replace",
                )
            )

        try:
            result = json.loads(
                response_text
            )
        except json.JSONDecodeError as exc:
            preview = " ".join(
                response_text[
                    :200
                ].split()
            )

            raise ValueError(
                "Non-JSON HTTP response; "
                f"status={status}; "
                f"content_type="
                f"{content_type or 'unknown'}; "
                f"body={preview!r}"
            ) from exc

        if not isinstance(
            result,
            dict,
        ):
            raise ValueError(
                "Invalid HTTP response"
            )

        if not result.get(
            "ok"
        ):
            raise ValueError(
                result.get(
                    "error",
                    (
                        "Request failed; "
                        f"status={status}"
                    ),
                )
            )

        return result["result"]
