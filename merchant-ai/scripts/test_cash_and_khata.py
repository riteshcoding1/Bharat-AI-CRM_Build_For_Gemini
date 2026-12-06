"""Live cash and khata repayment checks, isolated from the user's demo."""
from argparse import ArgumentParser
from pathlib import Path
import asyncio
import json
import tempfile

from demo_voice import json_message,synthesize,test_server,websockets
from test_voice_approval import stream


async def verify(port, cases):
    async with websockets.connect(f"ws://127.0.0.1:{port}/voice",origin=f"http://127.0.0.1:{port}",proxy=None) as ws:
        assert (await json_message(ws))["type"]=="ready"
        for expected_kind,clip in cases:
            await ws.send('{"type":"start"}')
            await stream(ws,clip)
            await ws.send('{"type":"stop"}')
            draft=None;audio=0;reply=[]
            async with asyncio.timeout(25):
                while True:
                    m=await ws.recv()
                    if isinstance(m,bytes):
                        audio+=len(m);continue
                    d=json.loads(m)
                    if d["type"]=="error":raise RuntimeError(d["message"])
                    if d["type"]=="draft":draft=d
                    if d["type"]=="output_transcription":reply.append(d.get("text",""))
                    if d["type"]=="done":break
            assert draft and draft["kind"]==expected_kind and audio,(draft,reply)
            if expected_kind=="cash":
                assert draft["amount"]=="₹120" and "new_balance" not in draft,draft
            else:
                assert (draft["amount"],draft["previous_balance"],draft["new_balance"],draft["method_label"])==("₹1,200","₹1,250","₹50","Not specified"),draft
            await ws.send(json.dumps({"type":"approve","draft_id":draft["draft_id"]}))
            receipt=await json_message(ws)
            assert receipt["type"]=="receipt",receipt
            if expected_kind=="cash":
                assert receipt["status"]=="cash_posted" and receipt["receipt_lines"][0]["sku"]=="RICE-LOOSE",receipt
            else:
                assert receipt["status"]=="payment_posted" and receipt["balance"]=="₹50",receipt
            print(json.dumps({"kind":expected_kind,"reply":"".join(reply),"receipt":receipt},ensure_ascii=False),flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--project",required=True)
    p.add_argument("--run-live",action="store_true")
    args=p.parse_args()
    if not args.run_live:p.error("Verify Vertex AI billing first; this makes two live requests.")
    with tempfile.TemporaryDirectory(prefix="merchant-cash-") as d:
        tmp=Path(d)
        cash=synthesize("दो किलो चावल का बिल बनाओ। ग्राहक ने नकद पैसे दे दिए।",tmp,"cash",154)
        khata=synthesize("राहुल शर्मा के बारह सौ रुपये आ गए।",tmp,"khata",154)
        with test_server(args,tmp,tmp) as port:
            asyncio.run(verify(port,[("cash",cash.tobytes()),("payment",khata.tobytes())]))
