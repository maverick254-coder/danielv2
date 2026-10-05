import json
import time
import urllib.request

BASE = "http://localhost:5000"


def pct(values, p):
    if not values:
        return None
    s = sorted(values)
    idx = max(0, min(len(s) - 1, int((p / 100.0) * len(s) + 0.999999) - 1))
    return float(s[idx])


def post_chat(message):
    payload = json.dumps({"message": message}).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=600) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    elapsed = round((time.perf_counter() - t0) * 1000, 0)
    return elapsed, body


def get_json(path):
    with urllib.request.urlopen(f"{BASE}{path}", timeout=600) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run():
    smoke_cases = [
        ("tier0", "hi"),
        ("tier1", "what is 2+2"),
        ("tier2", "can you summarize what we just discussed in short?"),
        (
            "tier3",
            "analyze this system architecture and provide step-by-step migration strategy with risks and mitigations",
        ),
    ]

    smoke = []
    for name, msg in smoke_cases:
        elapsed, body = post_chat(msg)
        row = {
            "case": name,
            "request_ms": elapsed,
            "status": body.get("status"),
            "mode": body.get("mode"),
            "tier": body.get("tier"),
            "tier_label": body.get("tier_label"),
            "latency_ms_field": body.get("latency_ms"),
            "task_id": body.get("task_id"),
        }
        if body.get("status") == "accepted" and body.get("task_id"):
            t0 = time.perf_counter()
            final = None
            for _ in range(180):
                time.sleep(1)
                poll = get_json(f"/api/chat/task/{body['task_id']}")
                if poll.get("status") in ("completed", "failed"):
                    final = poll
                    break
            row["stage_status"] = (final or {}).get("status")
            row["stage_elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 0)
            row["stage_message_len"] = len((final or {}).get("message", ""))
        smoke.append(row)

    bench_cfg = [
        ("tier0", "hello", 8),
        ("tier1", "give me one-line answer: capital of france?", 6),
        ("tier2", "based on previous context, summarize in short", 6),
    ]

    latency = []
    for tier, msg, n in bench_cfg:
        samples = []
        for _ in range(n):
            elapsed, _ = post_chat(msg)
            samples.append(float(elapsed))
        cold = samples[:1]
        warm = samples[1:]
        latency.append(
            {
                "tier": tier,
                "samples_ms": samples,
                "cold_p50_ms": pct(cold, 50),
                "cold_p95_ms": pct(cold, 95),
                "warm_p50_ms": pct(warm, 50),
                "warm_p95_ms": pct(warm, 95),
                "warm_avg_ms": round(sum(warm) / len(warm), 0) if warm else None,
            }
        )

    ack_samples = []
    done_samples = []
    for _ in range(2):
        elapsed, body = post_chat(
            "analyze and compare two approaches for hardening this API with risks and mitigations"
        )
        ack_samples.append(float(elapsed))
        task_id = body.get("task_id")
        if task_id:
            t0 = time.perf_counter()
            for _ in range(240):
                time.sleep(1)
                poll = get_json(f"/api/chat/status/{task_id}")
                if poll.get("status") in ("completed", "failed"):
                    break
            done_samples.append(round((time.perf_counter() - t0) * 1000, 0))

    tier3 = {
        "ack_samples_ms": ack_samples,
        "completion_samples_ms": done_samples,
        "ack_p50_ms": pct(ack_samples, 50),
        "ack_p95_ms": pct(ack_samples, 95),
        "completion_p50_ms": pct(done_samples, 50),
        "completion_p95_ms": pct(done_samples, 95),
    }

    print(json.dumps({"smoke": smoke, "latency": latency, "tier3_staged": tier3}, indent=2))


if __name__ == "__main__":
    run()
