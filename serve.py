#!/usr/bin/env python3
"""WebSocket server entrypoint for AgentHPhysical (PLE Serve Protocol v1).

Sprint 0 scaffold — will be replaced/expanded in Sprint 1 with our chosen
official starter (`custom-openai` / `plan-verify` / `hermes-opus`) + modular
`harness/` engineering layers (Recon, Requirements Ledger, Calc-First, EOR Verifier).
"""

from __future__ import annotations

import asyncio
import json
import os

import websockets


async def handle_session(ws: websockets.ServerConnection) -> None:
    task = json.loads(await ws.recv())
    summary = (
        f"Scaffold server received task session={task.get('session')}. "
        "Replace serve.py in Sprint 1 before running dev evaluations."
    )
    await ws.send(json.dumps({"type": "done", "final_message": summary}))


async def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    async with websockets.serve(
        handle_session,
        "0.0.0.0",
        port,
        max_size=16 * 2**20,
        ping_interval=None,
    ):
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
