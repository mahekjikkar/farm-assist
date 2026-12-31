"""End-to-end check of a running stack (docker compose up), standard library only.

    python scripts/smoke_test.py                 # everything running
    python scripts/smoke_test.py --ml-down       # after: docker compose stop ml
"""
import json
import random
import sys
import urllib.error
import urllib.request

BASE = "http://localhost:5000"


def call(method, path, body=None, token=None):
    headers = {"content-type": "application/json"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"null")


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name, "" if ok else detail)
    if not ok:
        sys.exit(1)


def full():
    status, body = call("GET", "/api/schemes")
    check("16 schemes were seeded into MongoDB", status == 200 and len(body["schemes"]) == 16, body)

    status, body = call("POST", "/api/ask", {"question": "ठिबक सिंचनासाठी अनुदान मिळेल का?",
                        "profile": {"landHa": 1, "category": "general", "hasWaterSource": True}})
    check("a drip question finds the drip scheme",
          status == 200 and body["schemes"][0]["scheme_id"] == "pdmc_micro_irrigation", body)

    status, body = call("POST", "/api/ask", {"question": "क्रिकेटचा सामना कधी आहे?"})
    check("an off-topic question is refused", status == 200 and body["outcome"] == "no_match", body)

    status, body = call("POST", "/api/schemes/check", {"profile": {"landHa": 1, "category": "general", "age": 30}})
    check("all schemes are checked without a login",
          status == 200 and sum(map(len, (body["eligible"], body["unknown"], body["not_eligible"]))) == 16, body)

    mobile = "9" + "".join(random.choices("0123456789", k=9))
    account = {"name": "Smoke Test", "mobile": mobile, "password": "smoke-test-only"}
    status, body = call("POST", "/api/auth/register", account)
    check("a farmer can register", status == 201, body)
    status, _ = call("POST", "/api/auth/register", account)
    check("the same mobile number cannot register twice", status == 409, status)
    status, body = call("POST", "/api/auth/login", {"mobile": mobile, "password": account["password"]})
    check("the farmer can log in", status == 200 and body.get("token"), body)
    token = body["token"]
    status, body = call("PUT", "/api/auth/me/profile", {"landHa": 1.2, "category": "sc"}, token)
    check("the profile is saved", status == 200, body)
    status, body = call("GET", "/api/schemes/eligible", token=token)
    check("saved profile drives eligibility", status == 200 and "eligible" in body, body)
    status, body = call("POST", "/api/ask", {"question": "नवीन विहिरीसाठी अनुदान"}, token)
    check("a logged-in question uses the saved profile", status == 200 and body["schemes"], body)
    status, _ = call("POST", "/api/feedback", {"queryLogId": body["query_log_id"], "helpful": True}, token)
    check("feedback is saved", status in (200, 201), status)
    status, _ = call("GET", "/api/schemes/eligible")
    check("private pages need a login", status == 401, status)


def ml_down():
    status, body = call("POST", "/api/ask", {"question": "सिंचन अनुदान"})
    check("with the ML service stopped, database search still answers",
          status == 200 and body["outcome"] == "fallback" and body["schemes"], body)


if __name__ == "__main__":
    ml_down() if "--ml-down" in sys.argv else full()
