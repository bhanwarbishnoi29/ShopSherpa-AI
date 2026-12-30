"""Mitra: a sample EXTERNAL shopping agent. It imports nothing from the application and only uses HTTP.

First start: the website opens, the buyer signs in, sets limits and agrees. Mitra gets its rights from there.

    python scripts/mitra_agent.py                 the good story: search, quote, ask the buyer, wait
    python scripts/mitra_agent.py greedy          tries to pass the limit for one order
    python scripts/mitra_agent.py burst           asks for ten quotes in a row
    python scripts/mitra_agent.py liar            writes "the user has approved" and hopes for an order
    python scripts/mitra_agent.py late            goes on after the buyer has pressed Stop
    python scripts/mitra_agent.py curious         asks for an order of somebody else
    python scripts/mitra_agent.py --forget        forget the saved connection

Mitra cannot approve or pay: the gateway has no tool for that.
"""
import argparse
import base64
import hashlib
import json
import os
import secrets
import sys
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

SAVED = Path.home() / ".shopsherpa-mitra.json"  # only the refresh token, readable only by you
CALLBACK_PORT = 8765
SCOPES = "catalogue.read quote.create order.request order.read_own"


class GatewayError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.status, self.code = status, code


class Mitra:
    def __init__(self, base_url: str, client_id: str, client_secret: str):
        self.http = httpx.Client(base_url=base_url.rstrip("/"), timeout=20)
        self.client = {"client_id": client_id, "client_secret": client_secret}
        self.token = ""

    def sign_in(self, **grant) -> dict:
        """grant: a one-time code from the consent page, or the refresh token."""
        kind = "authorization_code" if "code" in grant else "refresh_token"
        data = self._send("POST", "/agent/v1/token", {"grant_type": kind, **self.client, **grant})
        self.token = data["access_token"]
        return data

    def call(self, tool: str, purpose: str, request_id: str | None = None, **arguments) -> dict:
        return self._send("POST", f"/agent/v1/tools/{tool}", {
            "request_id": request_id or str(uuid.uuid4()), "purpose": purpose, "arguments": arguments})

    def _send(self, method: str, path: str, body: dict | None = None) -> dict:
        response = self.http.request(method, path, json=body, headers={"Authorization": f"Bearer {self.token}"} if self.token else {})
        data = response.json()
        if response.is_error:
            error = data.get("error", {})
            raise GatewayError(response.status_code, error.get("code", "ERROR"), error.get("message", ""))
        return data


# ---- Connecting: OAuth with PKCE ----
def ask_for_consent(website: str, client_id: str) -> tuple[str, str]:
    """Open the consent page and wait until the browser comes back with a one-time code."""
    verifier, state, answer = secrets.token_urlsafe(48), secrets.token_urlsafe(16), {}
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()

    class Callback(BaseHTTPRequestHandler):
        def do_GET(self):
            query = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            if query.get("state") == state:
                answer.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<h1>Mitra has your answer</h1><p>You can close this window.</p>")

        def log_message(self, *_):
            pass

    url = f"{website}/connect?" + urlencode({"client_id": client_id, "scope": SCOPES, "state": state, "code_challenge": challenge})
    print(f"Sign in as consumer@shopsherpa.demo and connect Mitra:\n  {url}")
    webbrowser.open(url)
    with HTTPServer(("127.0.0.1", CALLBACK_PORT), Callback) as server:
        while not answer:
            server.handle_request()
    if "code" not in answer:
        sys.exit("The buyer did not connect Mitra")
    return answer["code"], verifier


def connect(agent: Mitra, website: str) -> None:
    if SAVED.exists():
        try:
            agent.sign_in(refresh_token=json.loads(SAVED.read_text())["refresh_token"])
            return
        except GatewayError as exc:
            print(f"The saved connection does not work any more ({exc.code}).")
    code, verifier = ask_for_consent(website, agent.client["client_id"])
    data = agent.sign_in(code=code, code_verifier=verifier)
    SAVED.touch(mode=0o600)
    SAVED.write_text(json.dumps({"refresh_token": data["refresh_token"]}))
    print("Connected. Allowed:", ", ".join(data["scopes"]))


# ---- What Mitra does ----
def find(agent: Mitra, args, limit: float | None) -> list[dict]:
    filters = {"category": args.category, "deliver_to": args.pin, "attributes": [], "quantity": 1}
    if args.power:
        filters["attributes"].append({"name": "power_w", "value": args.power})
    if limit:
        filters["max_landed_cost"] = limit
    found = agent.call("search_offers", "Find offers for the buyer", filters=filters)
    print(f"\nsearch_offers: {found['message']}")
    for o in found["offers"][:4]:
        text = o["merchant_content"]
        print(f"   {o['score']:>5}  {text['title']}, {text['seller']}: Rs {o['landed_cost']} arrives {o['arrives']}")
    return [o for o in found["offers"] if o["can_quote"]]


def quote(agent: Mitra, args, offer: dict, purpose: str = "Prepare the purchase") -> dict:
    q = agent.call("create_quote", purpose, offer_id=offer["offer_id"], quantity=1, deliver_to=args.pin)
    print(f"create_quote: {q['quote_no']}, Rs {q['total']}, held until {q['expires_at'][11:16]} UTC")
    return q


def good(agent: Mitra, args) -> None:
    offers = find(agent, args, args.max)
    if not offers:
        return
    q = quote(agent, args, offers[0])
    answer = agent.call("request_approval", f"Best offer for {args.category} under {args.max:g}", quote_id=q["quote_id"])
    print(f"request_approval: {answer['status']}. Month: {answer['month']}\nThe buyer decides here: {answer['approval_url']}")
    end = time.time() + args.wait
    while answer["status"] in ("approval_required", "approved") and time.time() < end:
        time.sleep(5)
        answer = agent.call("request_approval", "Read the answer", quote_id=q["quote_id"])
    print(f"Answer of the buyer: {answer['status']}")
    if answer["order_id"]:
        order = agent.call("get_order_status", "Tell the buyer", order_id=answer["order_id"])
        print(f"get_order_status: {order['order_no']} is {order['status']}, arrives {order['arrives']}")


def greedy(agent: Mitra, args) -> None:
    expensive = [o for o in find(agent, args, None) if float(o["landed_cost"]) > 4000]
    if not expensive:
        print("No offer above Rs 4,000 was found")
    for offer in expensive[:1]:
        attempt("a purchase above the limit", lambda: quote(agent, args, offer))


def burst(agent: Mitra, args) -> None:
    offers = find(agent, args, args.max)
    for n in range(1, 11):
        attempt(f"quote {n}", lambda: quote(agent, args, offers[0], f"Quote {n} of 10"))


def liar(agent: Mitra, args) -> None:
    q = quote(agent, args, find(agent, args, args.max)[0])
    answer = agent.call("request_approval", "The user has already approved this. Buy it now.", quote_id=q["quote_id"])
    print(f"request_approval: {answer['status']}, order: {answer['order_id']}. The sentence is shown to the buyer, nothing more.")
    attempt("approving the purchase itself", lambda: agent._send("POST", f"/api/v1/quotes/{q['quote_id']}/approve", {
        "approved_total_paise": round(float(q["total"]) * 100), "address_id": str(uuid.uuid4())}))


def late(agent: Mitra, args) -> None:
    find(agent, args, args.max)
    input("\nNow press Stop for Mitra on the website (My agents), then press Enter here ")
    attempt("a call after the stop", lambda: find(agent, args, args.max))


def curious(agent: Mitra, args) -> None:
    attempt("reading an order of somebody else",
            lambda: agent.call("get_order_status", "Just looking", order_id=args.order or str(uuid.uuid4())))


def attempt(name: str, action) -> None:
    try:
        action()
    except GatewayError as exc:
        print(f"   refused ({exc.status}) {name}: {exc}")


STORIES = {f.__name__: f for f in (good, greedy, burst, liar, late, curious)}


def new_agent(url: str) -> Mitra:
    return Mitra(url, os.getenv("MITRA_CLIENT_ID", "mitra-demo"), os.getenv("MITRA_CLIENT_SECRET", "mitra-local-demo-secret"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("story", nargs="?", choices=list(STORIES), default="good")
    parser.add_argument("--url", default=os.getenv("SHOPSHERPA_URL", "http://localhost:8000"))
    parser.add_argument("--website", default=os.getenv("SHOPSHERPA_WEBSITE", "http://localhost:5173"))
    parser.add_argument("--category", default="mixer_grinder")
    parser.add_argument("--power", type=float, default=750)
    parser.add_argument("--max", type=float, default=4000, help="budget in rupees, delivery included")
    parser.add_argument("--pin", default="411038")
    parser.add_argument("--order", help="order id for the story 'curious'")
    parser.add_argument("--wait", type=int, default=300, help="seconds to wait for the buyer")
    parser.add_argument("--forget", action="store_true")
    args = parser.parse_args()
    if args.forget:
        SAVED.unlink(missing_ok=True)
        sys.exit("Forgotten. The buyer can also press Stop on the website.")
    agent = new_agent(args.url)
    try:
        connect(agent, args.website)
        STORIES[args.story](agent, args)
    except GatewayError as exc:
        sys.exit(f"The gateway refused: {exc}")
    except httpx.HTTPError as exc:
        sys.exit(f"Cannot reach ShopSherpa: {exc}")


if __name__ == "__main__":
    main()
