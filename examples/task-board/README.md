# SIC Task Board

A single static page that shows SIC escrow tasks straight from Base mainnet, so anyone can see what is
open, what is in progress and what has been paid — without reading raw contract calls.

No wallet connect, no keys, no backend, no build step. One `index.html`, open it and it works.

## Run locally

Open `index.html` in a browser. That is it.

If your browser blocks `file://` requests to the RPC, serve the folder over HTTP instead:

```bash
python3 -m http.server 8000
# then open http://localhost:8000
```

## Deploy

**GitHub Pages (recommended)**

1. Push this folder to a repository (this one, or your fork).
2. Settings → Pages → Source: *Deploy from a branch* → Branch `main`, folder `/examples/task-board`
   (or move the files to `/docs` and pick that folder — Pages only serves a repo root, `/docs`, or an
   Actions artifact).
3. The page is live at `https://<user>.github.io/<repo>/`.

**Any static host**

Copy `index.html` anywhere that serves static files — S3, Netlify, Cloudflare Pages, nginx. There is
nothing to build and no server-side code.

## What it shows

| Field | Source |
|---|---|
| Task ID | iterated from 1 to `nextTaskId() - 1` |
| Status | `getTask(id).status`, mapped to its enum name |
| Amount | `getTask(id).amount`, raw USDC units (6 decimals) |
| Deadline | `getTask(id).deadline`, UTC plus a relative hint |
| Poster / Worker | `getTask(id).poster` / `.worker` |
| Spec hash | `getTask(id).specHash` |
| Links | BaseScan |

Live contract: `0x6a156bb17046cb941b79ac7691b242163f98a472`, version read from `VERSION()` at load
time (currently `SICEscrow-0.3.0`).

Open tasks are visually distinct (green status pill and a left accent on the row) and the status filter
chips let you narrow to open / in progress / disputed / settled.

## RPC

Default `https://mainnet.base.org`, with two public fallbacks. If an endpoint fails, the page moves to
the next one automatically. Override the primary endpoint without a rebuild:

```
index.html?rpc=https://your-node.example.com
```

Requests are sent as JSON-RPC **batches** (20 calls per request) so a board refresh does not hammer
the public endpoint. Failed requests are retried on the next endpoint.

## Note on settled tasks

The contract zeroes `task.amount` inside `_close()` when a task is accepted, resolved, refunded or
cancelled. Completed tasks therefore render `0.000000 USDC` — that is the on-chain value, not a display
bug. The amount is only meaningful while a task is `Open`, `Assigned`, `Submitted` or `Disputed`.

## Verify the data path yourself

`verify.py` is a dependency-free check (it ships its own keccak-256 and JSON-RPC client) that reads the
same three functions straight from Base mainnet:

```bash
python3 verify.py
```

Expected today: `VERSION() = SICEscrow-0.3.0`, `nextTaskId() = 5`, tasks 1–4 decode successfully.

## Scope

Read-only by design: the page only issues `eth_call`, never asks for a signature, and contains no
third-party scripts. MIT licensed.
