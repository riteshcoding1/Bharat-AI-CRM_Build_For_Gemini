"""Live smoke test on disposable stock. Does not reuse the open user demo."""
from argparse import ArgumentParser
from pathlib import Path
import asyncio
import json
import tempfile
import time

from demo_voice import CHUNK, RATE, json_message, synthesize, test_server, websockets


async def stream(ws, clip):
    start = time.perf_counter()
    for i in range(0,len(clip),CHUNK):
        block = clip[i:i+CHUNK]
        await ws.send(block)
        await asyncio.sleep(max(0,start+(i+len(block))/(2*RATE)-time.perf_counter()))


async def verify(port, request, approval, cash=False):
    async with websockets.connect(f"ws://127.0.0.1:{port}/voice", origin=f"http://127.0.0.1:{port}", proxy=None) as ws:
        assert (await json_message(ws))["type"] == "ready"
        await ws.send(json.dumps({"type":"start","voice_approval":True}))
        await stream(ws,request)
        await ws.send('{"type":"stop"}')
        draft=None
        audio=0
        async with asyncio.timeout(25):
            while True:
                m=await ws.recv()
                if isinstance(m,bytes):
                    audio+=len(m)
                    continue
                d=json.loads(m)
                if d["type"]=="error":raise RuntimeError(d["message"])
                if d["type"]=="draft":draft=d
                if d["type"]=="done":break
        assert draft and draft["voice_approval_offered"] and audio, draft
        if cash:
            assert (draft["kind"],draft["amount"],draft["cash_received"])==("cash","₹120",False),draft
            assert "कैश मिल गया" in draft["readback_hi"],draft
        else:
            assert draft["amount"]=="₹180",draft
        await ws.send(json.dumps({"type":"confirm_voice_start","draft_id":draft["draft_id"]}))
        await stream(ws,approval)
        await ws.send('{"type":"confirm_voice_stop","cancel":false}')
        async with asyncio.timeout(22):
            while True:
                d=await json_message(ws)
                if d["type"] in ("receipt","voice_confirmation_done"):
                    print(json.dumps({k:v for k,v in d.items() if k!="draft_id"},ensure_ascii=False),flush=True)
                    if cash:
                        assert (d.get("status"),d.get("approval_source"),d.get("amount"))==("cash_posted","voice","₹120"),d
                    else:
                        assert (d.get("status"),d.get("approval_source"),d.get("balance"))==("posted","voice","₹1,430"),d
                    break
        await ws.send(json.dumps({"type":"approve","draft_id":draft["draft_id"]}))
        assert (await json_message(ws))["status"]=="stale"


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--project",required=True)
    p.add_argument("--run-live",action="store_true")
    p.add_argument("--cash",action="store_true")
    args=p.parse_args()
    if not args.run_live:p.error("Verify Vertex AI billing first; this makes two live requests.")
    with tempfile.TemporaryDirectory(prefix="merchant-approve-") as d:
        tmp=Path(d)
        request=synthesize("दो किलो चावल का नकद बिल बनाइए।" if args.cash else "राहुल शर्मा के नाम पर दो किलो आटा और दो किलो चीनी उधार लिखो।",tmp,"sale",154)
        approval=synthesize("कैश मिल गया।" if args.cash else "सही है।",tmp,"approve",145)
        with test_server(args,tmp,tmp) as port:
            asyncio.run(verify(port,request.tobytes(),approval.tobytes(),args.cash))
