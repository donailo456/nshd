import threading
import time
import random
import requests
from fastapi import FastAPI
from pydantic import BaseModel
import sys
import json
import os
from typing import Optional

app = FastAPI()

node_id = sys.argv[1]
port = int(sys.argv[2])
peers = sys.argv[3:]

state = "follower"
current_term = 0
voted_for = None
leader = None

log = []
commit_index = -1
kv = {}
last_applied = -1

# Leader state for tracking followers
next_index = {}  # For each follower: next log entry to send
match_index = {}  # For each follower: highest log entry known to be replicated

election_timeout = random.uniform(3, 5)
last_heartbeat = time.time()

# Persistence
PERSIST_FILE = f"/data/{node_id}_state.json"
lock = threading.Lock()

def persist_state():
    """Persist state to disk"""
    state_data = {
        "current_term": current_term,
        "voted_for": voted_for,
        "log": log,
        "commit_index": commit_index,
        "kv": kv,
        "last_applied": last_applied,
        "next_index": next_index,
        "match_index": match_index
    }
    with open(PERSIST_FILE, 'w') as f:
        json.dump(state_data, f)

def load_state():
    """Load state from disk"""
    global current_term, voted_for, log, commit_index, kv, last_applied, next_index, match_index
    if os.path.exists(PERSIST_FILE):
        with open(PERSIST_FILE, 'r') as f:
            state_data = json.load(f)
            current_term = state_data.get("current_term", 0)
            voted_for = state_data.get("voted_for", None)
            log = state_data.get("log", [])
            commit_index = state_data.get("commit_index", -1)
            kv = state_data.get("kv", {})
            last_applied = state_data.get("last_applied", -1)
            next_index = state_data.get("next_index", {})
            match_index = state_data.get("match_index", {})
            print(f"{node_id} loaded state from disk: term={current_term}, log_entries={len(log)}")
            return True
    return False

class VoteRequest(BaseModel):
    term: int
    candidate_id: str

class VoteResponse(BaseModel):
    term: int
    vote_granted: bool

class AppendEntries(BaseModel):
    term: int
    leader_id: str
    prev_log_index: int
    prev_log_term: int
    entries: list
    leader_commit: int

class Command(BaseModel):
    key: str
    value: str

@app.post("/request_vote")
def request_vote(req: VoteRequest):
    global current_term, voted_for, state

    with lock:
        if req.term > current_term:
            current_term = req.term
            voted_for = None
            state = "follower"
            persist_state()

        if (voted_for is None or voted_for == req.candidate_id) and req.term == current_term:
            voted_for = req.candidate_id
            persist_state()
            return {"term": current_term, "vote_granted": True}

        return {"term": current_term, "vote_granted": False}

@app.post("/append_entries")
def append_entries(req: AppendEntries):
    global last_heartbeat, leader, state, current_term, log, commit_index, kv, last_applied

    with lock:
        if req.term < current_term:
            return {"term": current_term, "success": False}

        current_term = req.term
        leader = req.leader_id
        state = "follower"
        last_heartbeat = time.time()

        # Check if log has an entry at prev_log_index with prev_log_term
        if req.prev_log_index >= 0:
            if req.prev_log_index >= len(log):
                # Log is too short, doesn't have prev_log_index
                persist_state()
                return {"term": current_term, "success": False}

            if req.prev_log_index >= 0 and log[req.prev_log_index].get("term") != req.prev_log_term:
                # Term mismatch, need to delete conflicting entries
                log = log[:req.prev_log_index]
                persist_state()
                return {"term": current_term, "success": False}

        # Append new entries (if any)
        if req.entries:
            # Remove any conflicting entries after prev_log_index
            if len(log) > req.prev_log_index + 1:
                log = log[:req.prev_log_index + 1]

            log.extend(req.entries)

            # Update commit index and apply to state machine
            if req.leader_commit > commit_index:
                commit_index = min(req.leader_commit, len(log) - 1)

                # Apply committed entries to state machine
                while last_applied < commit_index:
                    last_applied += 1
                    if last_applied < len(log):
                        entry = log[last_applied]
                        if "key" in entry and "value" in entry:
                            kv[entry["key"]] = entry["value"]

            persist_state()

        return {"term": current_term, "success": True}

@app.post("/set")
def set_value(cmd: Command):
    global state, leader, log, commit_index, kv, last_applied, next_index, match_index

    if state != "leader":
        return {"error": "not leader", "leader": leader}

    # Initialize follower state if needed
    for peer in peers:
        if peer not in next_index:
            next_index[peer] = len(log)
        if peer not in match_index:
            match_index[peer] = -1

    # Create entry
    with lock:
        entry = {"term": current_term, "key": cmd.key, "value": cmd.value}
        log.append(entry)
        current_commit_index = commit_index

    # Replicate to followers (outside lock to avoid deadlock)
    success_count = 1  # Count leader's vote

    for p in peers:
        try:
            # Determine what to send to this follower
            prev_index = next_index[p] - 1
            prev_term = log[prev_index]["term"] if prev_index >= 0 else -1
            entries_to_send = log[next_index[p]:]

            r = requests.post(f"http://{p}/append_entries", json={
                "term": current_term,
                "leader_id": node_id,
                "prev_log_index": prev_index,
                "prev_log_term": prev_term,
                "entries": entries_to_send,
                "leader_commit": current_commit_index
            }, timeout=1)

            response = r.json()
            if response.get("success"):
                success_count += 1
                # Update next_index and match_index for this follower
                if entries_to_send:
                    match_index[p] = next_index[p] + len(entries_to_send) - 1
                    next_index[p] = match_index[p] + 1
                else:
                    match_index[p] = prev_index
            else:
                # Follower rejected, decrement next_index to retry
                if next_index[p] > 0:
                    next_index[p] -= 1
                    print(f"{node_id} decrementing next_index for {p} to {next_index[p]}")

        except Exception as e:
            print(f"Failed to replicate to {p}: {e}")

    # Check if we have majority (quorum)
    quorum = (len(peers) + 1) // 2 + 1
    if success_count >= quorum:
        with lock:
            commit_index = len(log) - 1

            # Apply to state machine
            while last_applied < commit_index:
                last_applied += 1
                if last_applied < len(log):
                    e = log[last_applied]
                    if "key" in e and "value" in e:
                        kv[e["key"]] = e["value"]

            persist_state()
            return {"result": "ok", "commit_index": commit_index}

    return {"result": "failed", "success_count": success_count, "required": quorum}

@app.get("/get/{key}")
def get_value(key: str):
    return {"value": kv.get(key), "node_id": node_id, "state": state, "leader": leader}

@app.get("/status")
def get_status():
    return {
        "node_id": node_id,
        "state": state,
        "current_term": current_term,
        "leader": leader,
        "commit_index": commit_index,
        "last_applied": last_applied,
        "log_length": len(log),
        "peers": peers,
        "kv": kv
    }

def election_loop():
    global state, current_term, voted_for, leader, next_index, match_index
    while True:
        time.sleep(0.5)
        with lock:
            if state != "leader" and time.time() - last_heartbeat > election_timeout:
                print(f"{node_id} election timeout reached, starting election")
                state = "candidate"
                current_term += 1
                voted_for = node_id
                leader = None
                votes = 1
                persist_state()

                print(f"{node_id} requesting votes for term {current_term}")
                for p in peers:
                    try:
                        r = requests.post(f"http://{p}/request_vote", json={
                            "term": current_term,
                            "candidate_id": node_id
                        }, timeout=1)
                        if r.json().get("vote_granted"):
                            votes += 1
                            print(f"{node_id} received vote from {p}")
                    except Exception as e:
                        print(f"Failed to request vote from {p}: {e}")

                quorum = (len(peers) + 1) // 2 + 1
                if votes >= quorum:
                    print(f"{node_id} becomes LEADER for term {current_term} with {votes} votes")
                    leader = node_id
                    state = "leader"

                    # Initialize leader state for all followers
                    global next_index, match_index
                    for peer in peers:
                        next_index[peer] = len(log)
                        match_index[peer] = -1

                    persist_state()
                else:
                    print(f"{node_id} failed to become leader, got {votes}/{quorum} votes")
                    state = "follower"

def heartbeat_loop():
    global state, current_term, node_id, commit_index, next_index, match_index, log
    while True:
        time.sleep(1)
        if state == "leader":
            # Initialize follower state if needed
            for peer in peers:
                if peer not in next_index:
                    next_index[peer] = len(log)
                if peer not in match_index:
                    match_index[peer] = -1

            for p in peers:
                try:
                    # Determine what to send to this follower
                    prev_index = next_index[p] - 1
                    prev_term = log[prev_index]["term"] if prev_index >= 0 else -1
                    entries_to_send = log[next_index[p]:]

                    response = requests.post(f"http://{p}/append_entries", json={
                        "term": current_term,
                        "leader_id": node_id,
                        "prev_log_index": prev_index,
                        "prev_log_term": prev_term,
                        "entries": entries_to_send,
                        "leader_commit": commit_index
                    }, timeout=1)

                    resp_data = response.json()
                    if resp_data.get("success"):
                        # Update next_index and match_index for this follower
                        if entries_to_send:
                            match_index[p] = next_index[p] + len(entries_to_send) - 1
                            next_index[p] = match_index[p] + 1
                        else:
                            match_index[p] = prev_index
                    else:
                        # Follower rejected, decrement next_index to retry with earlier entries
                        if next_index[p] > 0:
                            next_index[p] -= 1
                            print(f"{node_id} heartbeat: decrementing next_index for {p} to {next_index[p]}")

                except Exception as e:
                    pass  # Silently fail for heartbeat errors

# Load state from disk on startup
load_state()

# Start background threads
threading.Thread(target=election_loop, daemon=True).start()
threading.Thread(target=heartbeat_loop, daemon=True).start()

if __name__ == "__main__":
    import uvicorn
    print(f"Starting {node_id} on port {port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
