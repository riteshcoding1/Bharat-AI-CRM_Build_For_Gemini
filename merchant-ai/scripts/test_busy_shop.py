"""Exercise Gemini with a paused correction and chatter-only audio; never approve."""
from argparse import ArgumentParser
from array import array
import asyncio
import json
from pathlib import Path
import tempfile
import time

from demo_voice import CHUNK, RATE, add_chatter, json_message, synthesize, websockets


async def probe(port, samples):
    clip = samples.tobytes()
    origin = f"http://127.0.0.1:{port}"
    async with websockets.connect(f"ws://127.0.0.1:{port}/voice", origin=origin, open_timeout=10, proxy=None) as ws:
        if (await json_message(ws)).get("type") != "ready":
            raise RuntimeError("Live voice is not ready")
        await ws.send('{"type":"start"}')
        sent = time.perf_counter()
        for i in range(0, len(clip), CHUNK):
            b = clip[i:i+CHUNK]
            await ws.send(b)
            await asyncio.sleep(max(0, sent+(i+len(b))/(2*RATE)-time.perf_counter()))
        ended = time.perf_counter()
        await ws.send('{"type":"stop"}')
        evidence = {"drafts": [], "reply": "", "heard": "", "first_audio_ms": None}
        async with asyncio.timeout(27):
            while True:
                m = await ws.recv()
                if isinstance(m, bytes):
                    if evidence["first_audio_ms"] is None:
                        evidence["first_audio_ms"] = round((time.perf_counter()-ended)*1000)
                    continue
                d = json.loads(m)
                k = d["type"]
                if k == "input_transcription":
                    evidence["heard"] += d["text"]
                elif k == "output_transcription":
                    evidence["reply"] += d["text"]
                elif k == "draft":
                    evidence["drafts"].append((d["kind"],d["customer"],d["amount"]))
                elif k == "error":
                    raise RuntimeError(d.get("message","Live voice failed"))
                elif k == "done":
                    return evidence


async def main(port, tmp):
    first = synthesize("राहुल शर्मा के लिए",tmp,"first",154)
    corrected = synthesize("नहीं, राहुल वर्मा के लिए बकाया रकम का रिमाइंडर तैयार करो।",tmp,"corrected",154)
    chatter = synthesize("कल बारिश हो रही थी। थैला काउंटर के पास है। आज दुकान कितने बजे बंद होगी?",tmp,"chatter",196)
    paused = first + array("h",[0])*int(RATE*1.85) + corrected
    with_noise = await probe(port,add_chatter(paused,chatter,8))
    chatter_only = await probe(port,chatter)
    print(json.dumps({"paused_correction":with_noise,"chatter_only":chatter_only},ensure_ascii=False),flush=True)
    return (with_noise["drafts"]==[("reminder","Rahul Verma","₹850")]
            and with_noise["first_audio_ms"] is not None and not chatter_only["drafts"])


if __name__ == "__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8083)
    p.add_argument("--run-live",action="store_true",help="Required; sends two test turns to Gemini.")
    args=p.parse_args()
    if not args.run_live:
        p.error("Verify billing before making live test calls.")
    with tempfile.TemporaryDirectory(prefix="merchant-busy-") as d:
        raise SystemExit(0 if asyncio.run(main(args.port,Path(d))) else 1)
