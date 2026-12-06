from __future__ import annotations

import argparse
import asyncio
from array import array
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import platform
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import wave

import websockets

ROOT = Path(__file__).resolve().parents[1]
RATE = 16000
CHUNK = 640
PROMPT = "राहुल शर्मा के लिए, नहीं, राहुल वर्मा के लिए बकाया रकम का रिमाइंडर तैयार करो।"
CHATTER = "दो पैकेट इधर रखना। पैसे काउंटर पर दे देना। आज चावल कितने का है? एक थैला भी देना।"


def save_wav(path, audio, rate):
    with wave.open(str(path), "wb") as target:
        target.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        target.writeframes(audio)


def synthesize(text, tmp, name, speed):
    source, path = tmp / (name + ".aiff"), tmp / (name + ".wav")
    subprocess.run(["say", "-v", "Lekha", "-r", str(speed), "-o", source, text], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", source, path], check=True)
    with wave.open(str(path), "rb") as clip:
        if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (1, 2, RATE):
            raise RuntimeError("Expected 16 kHz, mono, 16-bit PCM")
        samples = array("h", clip.readframes(clip.getnframes()))
    # Keep the words intact; remove the synth's trailing dead space so that
    # the network timing starts close to the last audible phoneme.
    end = next((idx for idx in range(len(samples)-1, -1, -1) if abs(samples[idx]) > 80), None)
    if end is None:
        raise RuntimeError("macOS voice produced no sound. Check the Lekha voice installation.")
    return samples[:end + 1]


def add_chatter(speech, chatter, db=8):
    rng = random.Random(402)
    noise = [chatter[(i + 1600) % len(chatter)] * .8
             + chatter[(i + 7400) % len(chatter)] * .45 + rng.uniform(-180, 180)
             for i in range(len(speech))]
    scale = math.sqrt(sum(v*v for v in speech)/sum(v*v for v in noise))*10**(-db/20)
    return array("h", (max(-32768,min(32767,round(s+n*scale))) for s,n in zip(speech,noise)))


def upsample(samples):
    out = array("h")
    for i in range((len(samples)*3+1)//2):
        j, k = divmod(i*2, 3)
        s = samples[min(j, len(samples)-1)]
        t = samples[min(j+1, len(samples)-1)]
        out.append(round((s*(3-k)+t*k)/3))
    return out.tobytes()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]


@contextmanager
def test_server(args, tmp, logdir):
    arch = {"arm64":"arm64", "x86_64":"x64"}.get(platform.machine())
    pg = ROOT / f"frontend/node_modules/@embedded-postgres/darwin-{arch}/native/bin"
    initdb = pg / "initdb"
    if not initdb.exists():
        raise RuntimeError("Install frontend dependencies to get the bundled PostgreSQL for this Mac.")
    db, port = tmp/"db", free_port()
    # No network DB socket and no persistent data: only a UNIX socket inside
    # this 0700 TemporaryDirectory, unique to each run.
    subprocess.run([initdb,"-D",db,"-U","merchant_test","-A","trust","--no-locale","--encoding=UTF8"],
                   check=True,stdout=subprocess.DEVNULL)
    with (logdir/"server.log").open("wb") as logs:
        postgres = subprocess.Popen([pg/"postgres","-D",db,"-h","","-k",tmp,"-p",str(port)],
                                    stdout=logs,stderr=subprocess.STDOUT)
        server = None
        try:
            for _ in range(100):
                if (tmp/f".s.PGSQL.{port}").exists():
                    break
                if postgres.poll() is not None:
                    raise RuntimeError("Temporary PostgreSQL failed; see server.log")
                time.sleep(.1)
            else:
                raise RuntimeError("Temporary PostgreSQL did not start.")
            app_port = free_port()
            env = {**os.environ,"GOOGLE_CLOUD_PROJECT":args.project,
                   "MERCHANT_DEMO_STOCK":"1","MERCHANT_DATABASE_URL":f"dbname=postgres user=merchant_test host={tmp} port={port}"}
            server = subprocess.Popen([sys.executable,"-m","uvicorn","app:app","--host","127.0.0.1",
                                       "--port",str(app_port),"--ws-max-size","65536"],
                                      cwd=ROOT,env=env,stdout=logs,stderr=subprocess.STDOUT)
            for _ in range(100):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{app_port}/health",timeout=.4) as res:
                        health = json.load(res)
                    if health.get("cloud_configured") and health.get("database_configured"):
                        break
                except OSError:
                    pass
                if server.poll() is not None:
                    raise RuntimeError("Temporary app failed; see server.log")
                time.sleep(.15)
            else:
                raise RuntimeError("Could not verify isolated app health.")
            yield app_port
        finally:
            for process in (server, postgres):
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


async def json_message(ws, timeout=25):
    msg = await asyncio.wait_for(ws.recv(),timeout)
    if isinstance(msg,bytes):
        raise RuntimeError("Received audio before ready.")
    d=json.loads(msg)
    if d.get("type")=="error":
        raise RuntimeError(d.get("message","Live session failed."))
    return d


async def trial(label, samples, port, outdir):
    clip = samples.tobytes()
    save_wav(outdir/(label+"-input.wav"),clip,RATE)
    origin=f"http://127.0.0.1:{port}"
    async with websockets.connect(f"ws://127.0.0.1:{port}/voice",origin=origin,
                                  open_timeout=10,max_size=65536,proxy=None) as ws:
        ready=await json_message(ws)
        if ready.get("type")!="ready":
            raise RuntimeError("Expected Vertex AI Live connection.")
        await ws.send('{"type":"start"}')
        start=time.perf_counter()
        for i in range(0,len(clip),CHUNK):
            chunk=clip[i:i+CHUNK]
            await ws.send(chunk)
            await asyncio.sleep(max(0,start+(i+len(chunk))/(2*RATE)-time.perf_counter()))
        ended=time.perf_counter()
        await ws.send('{"type":"stop"}')
        first_audio=None
        audio=bytearray()
        draft, receipt, usage, usage_events, server_ms = None,None,None,[],None
        draft_count=0
        input_text, output_text = [],[]
        async with asyncio.timeout(30):
            while True:
                m=await ws.recv()
                if isinstance(m,bytes):
                    if first_audio is None:
                        first_audio=time.perf_counter()
                    audio.extend(m)
                    continue
                d=json.loads(m)
                kind=d.get("type")
                if kind=="done":
                    break
                if kind=="error":
                    raise RuntimeError(d.get("message","Live session failed."))
                if kind=="draft":
                    draft_count+=1
                    draft=d
                if kind=="input_transcription":
                    input_text.append(d.get("text",""))
                if kind=="output_transcription":
                    output_text.append(d.get("text",""))
                if kind=="latency":
                    server_ms=d.get("ms")
                if kind=="usage":
                    usage=d.get("data")
                    if usage is not None:
                        usage_events.append(usage)
        correct=(draft_count==1 and bool(draft) and draft.get("kind")=="reminder"
                 and draft.get("customer")=="Rahul Verma" and "850" in str(draft.get("amount","")))
        if correct and audio:
            await ws.send(json.dumps({"type":"approve","draft_id":draft["draft_id"]}))
            receipt=await json_message(ws)
        dt=first_audio-ended if first_audio is not None else None
        if audio and dt is not None:
            save_wav(outdir/(label+"-reply.wav"),audio,24000)
            save_wav(outdir/(label+"-conversation.wav"),
                     upsample(samples)+bytes(round(dt*24000)*2)+audio,24000)
        return {"scenario":label,"model":ready.get("model"),"prompt":PROMPT,"speech_ms":round(len(samples)*1000/RATE),
                "silence_to_first_audio_bytes_ms":round(dt*1000) if dt is not None else None,
                "backend_activity_end_to_first_audio_ms":server_ms,"input_transcript":"".join(input_text),
                "output_transcript":"".join(output_text),"draft":{k:v for k,v in (draft or {}).items() if k!="draft_id"},
                "draft_count":draft_count,
                "approval_status":(receipt or {}).get("status"),"audio_bytes":len(audio),"last_usage":usage,
                "usage_events":usage_events,
                "passed":correct and bool(audio) and (receipt or {}).get("status")=="simulated"}


def main():
    p=argparse.ArgumentParser(description=__doc__ or "Isolated local Gemini Live Hindi demo")
    p.add_argument("--project",required=True)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--run-live",action="store_true",help="Required; makes up to two billable Vertex AI test turns.")
    args=p.parse_args()
    if not args.run_live:
        p.error("Verify the Google Cloud project and billing before using --run-live.")
    if sys.byteorder!="little" or not all(shutil.which(tool) for tool in ("say","afconvert")):
        p.error("This harness needs macOS say (Lekha voice) and afconvert.")
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    reports=[]
    try:
        with tempfile.TemporaryDirectory(prefix="mai-demo-",dir="/tmp") as scratch:
            tmp=Path(scratch)
            speech=synthesize(PROMPT,tmp,"speech",154)
            chatter=synthesize(CHATTER,tmp,"chatter",195)
            noisy=add_chatter(speech,chatter)
            with test_server(args,tmp,out) as port:
                for name,pcm in (("quiet",speech),("synthetic-chatter-8db",noisy)):
                    report=asyncio.run(trial(name,pcm,port,out))
                    reports.append(report)
                    print(json.dumps({k:v for k,v in report.items() if k not in ("last_usage","usage_events")},
                                     ensure_ascii=False),flush=True)
    finally:
        (out/"results.json").write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding="utf-8")
    return 0 if len(reports)==2 and all(row["passed"] for row in reports) else 1


if __name__=="__main__":
    raise SystemExit(main())
