#!/usr/bin/env python3
"""One-shot local P5 harness. Only accepts the two immutable synthetic sets, never the history.
All case labels stay out of model calls. Requires a deliberate --run-synthetic option for real calls.
"""
import argparse, collections, concurrent.futures, datetime, hashlib, json, os, random, secrets
import shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
FROZEN=ROOT/".private"/"independent"
HASHES={"frozen":"c52033d9c2fcd8379cebbcca52bbd28bb93530d49445fa85e12ee45688a9211a",
        "controls":"b64d4b8e6fc6442e8a24c5fb6e9037dd663be2d29561f8ff0e3784c032a4984f"}
RNG=random.SystemRandom()
halt=threading.Event()
printer=threading.Lock()
def emit(*a):
    with printer:
        print(*a,flush=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding="utf-8"))
def save(p,document):
    data=(json.dumps(document,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    p.parent.mkdir(exist_ok=True,parents=True)
    scratch=p.with_suffix(".partial")
    with scratch.open("xb") as w:
        w.write(data);w.flush();os.fsync(w.fileno())
    assert not p.exists()
    os.replace(scratch,p)
def frozen(name):
    f=FROZEN/(name+".json")
    if not f.is_file() or sha(f)!=HASHES[name]:sys.exit("Frozen source missing or changed: "+name)
    rows=read(f)
    assert len(rows)==(30 if name=="frozen" else 12)
    assert len({r["id"] for r in rows})==len(rows)
    return rows
def project(row):return {"input":row["input"],"facts":row["facts"]}
def key(row):return hashlib.sha256(row["id"].encode()).hexdigest()[:16]
def target(call,row):
    return subprocess.run([str(exe),call],input=json.dumps(project(row),ensure_ascii=False),
                          text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=125)
def run_one(row,kind):
    if halt.is_set():return False
    out=work/key(row)/(kind+".json")
    if out.exists():return True
    task=project(row)
    if kind=="after":
        source=out.with_name("optimization.json")
        if not source.exists():return False
        task["input"]=read(source)["reply"]["body"]
    command="--synthetic-optimize" if kind=="optimization" else "--synthetic-target"
    start=time.monotonic()
    try:
        proc=target(command,task)
        if proc.returncode:
            info=proc.stderr.strip()[:160]
            if any(w in info for w in ["当前额度","敏感","ChatGPT","隔离","登录","程序","尝试使用工具"]):
                halt.set()
            raise RuntimeError(info)
        result=json.loads(proc.stdout)
        assert result.get("body" if kind=="optimization" else "text","").strip()
        if kind=="optimization" and result.get("model") is None:
            # A count-integrity fallback is itself a result. Record it, never retry it.
            assert result.get("usage",{}).get("output",0)>0 and result["explanation"]=="精修稿里的次数与原材料无法对应，已改用原话。"
            assert result["body"].startswith(task["input"])
            emit("KEPT ORIGINAL",key(row))
        else:
            assert result["model"]==config["model"]
        document={"reply":result,"elapsed":round(time.monotonic()-start,3),
            "finished":datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "input_sha256":hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest()}
        save(out,document)
        emit("OK",key(row),kind,document["elapsed"],result.get("usage",{}).get("output",0))
        return True
    except Exception as e:
        error={"operation":kind,"case":key(row),"message":str(e)[:250],"elapsed":round(time.monotonic()-start,3)}
        save(work/"errors"/(secrets.token_hex(8)+".json"),error)
        emit("BLOCKED",error["case"],kind,error["message"])
        return False
def run_row(pair):
    name,row=pair
    ops=["optimization"]
    if name=="frozen":ops.append("before")
    RNG.shuffle(ops)
    for op in ops:
        if not run_one(row,op):return
    if name=="frozen":run_one(row,"after")
def totals():
    results=[read(p) for p in work.glob("????????????????/*.json")]
    elapsed=sum(r["elapsed"] for r in results)
    use=collections.Counter()
    for r in results:use.update(r["reply"].get("usage",{}))
    complete=sum(all((work/key(row)/(t+".json")).exists() for t in ("before","after","optimization")) for row in groups["frozen"])
    controls=sum((work/key(row)/"optimization.json").exists() for row in groups["controls"])
    emit("pairs",complete,"/ 30 · controls",controls,"/ 12 · successful requests",len(results),"· seconds",round(elapsed,1),"· usage",dict(use))
    return complete==30 and controls==12
def blind():
    if not totals():sys.exit("Incomplete pairs. Nothing will be unblinded.")
    if (work/"coded.json").exists():sys.exit("Blind packets already made")
    pairs=[]
    ordering=[True]*15+[False]*15
    RNG.shuffle(ordering)
    for row,flip in zip(groups["frozen"],ordering):
        folder=work/key(row)
        before,after=[read(folder/(t+".json"))["reply"]["text"] for t in ("before","after")]
        x,y=(after,before) if flip else (before,after)
        # The judge gets only the original request/criteria and the final downstream products.
        pairs.append((dict(row,X=x,Y=y),"X" if flip else "Y"))
    RNG.shuffle(pairs)
    destination=Path(tempfile.mkdtemp(prefix="mingyi-blind-",dir="/private/tmp"))
    for i in range(0,30,5):
        save(destination/("set-%02d.json"%(1+i//5)),[p[0] for p in pairs[i:i+5]])
    manifest={p.name:sha(p) for p in sorted(destination.glob("set-*.json"))}
    save(destination/"manifest.json",manifest)
    save(work/"coded.json",{"folder":str(destination),"mapping":{r["id"]:s for r,s in pairs},"files":manifest})
    emit("blind packet",destination)
def checks():
    if not totals():sys.exit("Incomplete pairs")
    if (work/"audit.json").exists():sys.exit("Audit packets already made")
    destination=Path(tempfile.mkdtemp(prefix="mingyi-audit-",dir="/private/tmp"))
    for name,rows in groups.items():
        batch=[]
        for row in rows:
            reply=read(work/key(row)/"optimization.json")["reply"]
            batch.append(dict(row,optimized={k:reply[k] for k in ("body","questions","notes","interpretation","explanation")}))
        for i in range(0,len(rows),5):
            save(destination/("%s-%02d.json"%(name,i//5+1)),batch[i:i+5])
    save(work/"audit.json",{"folder":str(destination),"files":{p.name:sha(p) for p in destination.glob("*.json")}})
    emit("audit packet",destination)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("run",help="unique independent local run name")
    parser.add_argument("stage",choices=["init","screen","run","totals","blind","audit"])
    parser.add_argument("--run-synthetic",action="store_true",help="explicitly authorize calls on approved synthetic sets")
    parser.add_argument("--baseline",help="reuse every original arm from a completed earlier trial, only on init")
    parser.add_argument("--limit",type=int,default=42,choices=range(1,43),metavar="1..42")
    args=parser.parse_args()
    os.umask(0o077)
    if not args.run.isalnum() or len(args.run)>24:sys.exit("Invalid run name")
    work=ROOT/".private"/"trials"/args.run
    exe=work/"MingyiChecks"
    groups={k:frozen(k) for k in HASHES}
    assert len({key(row) for rows in groups.values() for row in rows})==42
    if args.stage=="init":
        work.mkdir(mode=0o700,parents=True,exist_ok=False)
        shutil.copy2(ROOT/".build/debug/MingyiChecks",exe)
        sources={str(p.relative_to(ROOT)):sha(p) for d in ["Sources/ClarifyCore","Tests/ClarifyCoreTests","scripts"] for p in (ROOT/d).glob("*") if p.suffix in (".swift",".py")}
        reused={}
        if args.baseline:
            if not args.baseline.isalnum() or args.baseline==args.run:sys.exit("Invalid comparison name")
            prior=work.parent/args.baseline
            conf=read(prior/"config.json")
            assert conf["model"]=="gpt-6.1-terra" and conf["effort"]=="low" and conf["sets"]==HASHES
            def source_pair(entry):
                raw=subprocess.check_output(["git","show",conf["commit"]+":"+entry],cwd=ROOT)
                assert hashlib.sha256(raw).hexdigest()==conf["sources"][entry]
                def canonical(content):
                    return subprocess.check_output(["xcrun","swift-format","format","--configuration",".swift-format","-"],input=content,cwd=ROOT).decode()
                return canonical(raw),canonical((ROOT/entry).read_bytes())
            # Check the signed transport, invocation options, parsing and the entire target
            # request function. Only formatting and the list of localized errors may differ.
            transport=source_pair("Sources/ClarifyCore/Codex.swift")
            assert "public final class StopSignal" in transport[0]
            assert transport[0].split("public final class StopSignal",1)[1]==transport[1].split("public final class StopSignal",1)[1]
            previous,current=source_pair("Tests/ClarifyCoreTests/main.swift")
            body=lambda s:s.split("func executeSynthetic()",1)[1].split("func verifyLive",1)[0]
            assert body(previous)==body(current)
            for row in groups["frozen"]:
                path=prior/key(row)/"before.json"
                if conf.get("reuse_original_arms"):
                    assert sha(path)==conf["reuse_original_arms"][key(row)]
                doc=read(path)
                assert doc["input_sha256"]==hashlib.sha256(json.dumps(project(row),sort_keys=True).encode()).hexdigest()
                assert doc["reply"]["model"]==conf["model"] and doc["reply"]["text"].strip()
                save(work/key(row)/"before.json",doc)
                assert sha(work/key(row)/"before.json")==sha(path)
                reused[key(row)]=sha(path)
        save(work/"config.json",{"model":"gpt-6.1-terra","effort":"low","binary":sha(exe),"sets":HASHES,
             "reuse_original_arms":reused,"baseline_run":args.baseline,
             "sources":sources,"commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()})
        sys.exit()
    config=read(work/"config.json")
    if sha(exe)!=config["binary"]:sys.exit("Test binary changed")
    rows=[(name,row) for name,group in groups.items() for row in group]
    if args.stage=="screen":
        emit(collections.Counter(target("--screen",r).stdout.strip() for _,r in rows))
    elif args.stage=="run":
        if not args.run_synthetic:sys.exit("This action uses existing Codex quota. --run-synthetic is required.")
        if any(target("--screen",r).stdout.strip()!="normal" for _,r in rows):sys.exit("Review required")
        remaining=[(name,r) for name,r in rows if any(not (work/key(r)/(s+".json")).exists() for s in (["optimization"] if name=="controls" else ["before","optimization","after"]))]
        RNG.shuffle(remaining)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(run_row,remaining[:args.limit]))
        totals()
        if halt.is_set():sys.exit(3)
    elif args.stage=="totals":totals()
    elif args.stage=="blind":blind()
    elif args.stage=="audit":checks()
