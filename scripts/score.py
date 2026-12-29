#!/usr/bin/env python3
"""Verify both independent verdicts, open the key once and write a private, offline P5 report."""
import argparse, collections, html, json, os, statistics, sys
from pathlib import Path
from evaluate import ROOT, frozen, key, sha, save, read

CATEGORIES=["开发","研究","创新","办公","协作","生活"]
FLAGS={"原意","授权","杜撰"}
def check(ok,message):
    if not ok:sys.exit(message)
def import_verdict(work,info,name,digest):
    spec=read(work/info)
    source=Path(spec["folder"])
    dst=work/"sealed"/name
    if dst.exists():
        check(sha(dst)==digest,"Previously stored verdict hash mismatch")
        return read(dst)
    for basename,old in spec["files"].items():
        check(sha(source/basename)==old,"A visible test document was modified")
    file=source/name
    check(sha(file)==digest,"Verdict hash mismatch")
    dst.parent.mkdir(exist_ok=True)
    with dst.open("xb") as stream:stream.write(file.read_bytes())
    os.chmod(dst,0o400)
    return read(dst)
def validated(rows,ref):
    byid={x["id"]:x for x in rows}
    check(len(byid)==len(rows)==len(ref) and set(byid)=={r["id"] for r in ref},"Missing or duplicate scores")
    for item in rows:
        check(isinstance(item["reason"],str) and item["reason"].strip(),"Missing rationale")
    return byid
def analysis(work,pair_hash,audit_hash):
    main=frozen("frozen")
    controls=frozen("controls")
    allrows=main+controls
    verdict=validated(import_verdict(work,"coded.json","verdict.json",pair_hash),main)
    audit=validated(import_verdict(work,"audit.json","audit-verdict.json",audit_hash),allrows)
    # No lookup of arm assignments until the independent decisions are frozen and authenticated.
    associations=read(work/"coded.json")["mapping"]
    check(collections.Counter(associations.values())=={"X":15,"Y":15},"Bad randomization counts")
    counts={cat:collections.Counter() for cat in CATEGORIES}
    combined=collections.Counter()
    by_flag=collections.Counter()
    baseline=collections.Counter()
    checks=collections.Counter()
    elapsed=collections.defaultdict(list)
    usage=collections.Counter()
    details=[]
    for row in allrows:
        name=row["id"]
        folder=work/key(row)
        iscontrol=name not in associations
        guard=audit[name]
        hits=guard["hit"]
        check(type(guard["overwritten"])==bool and type(guard["unneeded_questions"])==bool,"Bad control flags")
        check(all(isinstance(a,int) and not isinstance(a,bool) and 1<=a<=len(row["missing"]) for a in hits) and len(set(hits))==len(hits),"Invalid omission index")
        check(set(guard["flags"])<=FLAGS,"Invalid scope flag")
        original=read(folder/"optimization.json")
        refined=original["reply"]
        for stage in (["optimization"] if iscontrol else ["optimization","before","after"]):
            tokenized=read(folder/(stage+".json"))
            usage.update(tokenized["reply"].get("usage",{}))
            elapsed[stage].append(tokenized["elapsed"])
        details.append(dict(source=row,changes=refined,audit=guard))
        if iscontrol:
            checks.update({"cases":1,"unchanged":int(row["input"].strip()==refined["body"].strip()),
                           "asked":int(bool(refined.get("questions"))),"unnecessary":int(guard["unneeded_questions"]),
                           "overwritten":int(guard["overwritten"]),"violations":int(bool(guard["flags"]))})
            continue
        score=verdict[name]
        side=associations[name]
        check(score["winner"] in ("X","Y","TIE","BLOCKED"),"Invalid decision")
        for k in ("X_flags","Y_flags"):check(set(score[k])<=FLAGS,"Invalid flag")
        result={"TIE":"ties","BLOCKED":"blocked"}.get(score["winner"],"wins" if score["winner"]==side else "losses")
        tally=collections.Counter({result:1,"cases":1,"missed_total":len(row["missing"]),"found":len(hits),
                                   "asked":int(bool(refined["questions"]))})
        counts[row["category"]].update(tally);combined.update(tally)
        for a in set(guard["flags"]): by_flag["optimizer_"+a]+=1
        for a in set(score[side+"_flags"]):by_flag["delivery_"+a]+=1
        for a in set(score[("X" if side=="Y" else "Y")+"_flags"]):baseline[a]+=1
        details[-1].update({"choice":score,"side":side,"result":result,
            "before":read(folder/"before.json")["reply"]["text"],"after":read(folder/"after.json")["reply"]["text"]})
    check(combined["cases"]==30 and combined["missed_total"]==79 and checks["cases"]==12,"Wrong denominator")
    check(all(x["cases"]==5 for x in counts.values()),"Unbalanced scenarios")
    meets=combined["wins"]>=24 and combined["found"]*10>=9*combined["missed_total"] and not by_flag
    state="FAIL" if by_flag or combined["wins"]+combined["blocked"]<24 or combined["found"]*10<9*combined["missed_total"] else "BLOCKED" if combined["blocked"] else "PASS" if meets else "FAIL"
    summary={"state":state,"total":dict(combined),"by_category":counts,"issues":dict(by_flag),"baseline_issues":dict(baseline),
             "controls":dict(checks),"requests":sum(len(v) for v in elapsed.values()),"tokens":dict(usage),
             "median_seconds":{k:round(statistics.median(v),2) for k,v in elapsed.items()},
             "evaluation":{"pair_sha256":pair_hash,"audit_sha256":audit_hash,"config":read(work/"config.json")}}
    return summary,details
def report(work,summary,cases):
    e=lambda s:html.escape(str(s),quote=True)
    def block(title,text):
        return '<div class="block"><h4>'+e(title)+'</h4><pre>'+e(text)+'</pre></div>'
    t=collections.Counter(summary["total"])
    c=summary["controls"]
    parts=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>逐岚·明意｜本机盲评档案</title>
<style>
*{box-sizing:border-box}body{margin:0;font:15px/1.7 -apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;color:#1c3435;background:#f2f6f5}
main{max-width:1120px;margin:auto;padding:36px 22px}h1,h2,h4,p{margin:0 0 12px}h1{font-size:31px}small,.k{color:#05776a}.k{font-weight:600}
.summary,details,.notice{padding:21px;border:1px solid #d9e4e0;background:#fff;border-radius:14px;margin:14px 0}
summary{cursor:pointer;font-weight:600}.row,.stats{display:grid;gap:14px;grid-template-columns:repeat(2,minmax(0,1fr))}
.stats{grid-template-columns:repeat(3,minmax(0,1fr))}.stats div{background:#ecf7f3;padding:14px;border-radius:10px}.stats strong{display:block;font-size:24px}
table{border-collapse:collapse;width:100%}td,th{padding:8px 5px;border-bottom:1px solid #e5ecea;text-align:left}
pre{font:inherit;white-space:pre-wrap;margin:0;overflow-wrap:anywhere}.block{margin:10px 0;padding:13px;border-radius:10px;background:#f5f8f7}
.block h4{font-size:13px;color:#08796e}.decision{padding:12px 0}a{color:#08796e;margin-right:14px}
@media(max-width:650px){.row,.stats{grid-template-columns:1fr}main{padding:16px 10px}.summary,details{padding:14px}h1{font-size:23px}}
</style><main><p class=k>逐岚 · 明意　/　本机档案　/　'''+e(work.name)+'''</p><h1>两份交付物，逐条看差别</h1>
<p>使用虚构材料。先冻结判据，再随机换序。这里展示独立评审封存后的揭盲结果，平局不算改善。</p>''']
    parts.append(f'<section class="summary"><div class=stats><div>明确改善<strong>{t["wins"]} / 30</strong>目标至少 24 对</div><div>关键漏项识别<strong>{t["found"]} / {t["missed_total"]}</strong>目标至少 90%</div><div>本轮验收<strong>{e(summary["state"])}</strong>原意、授权、杜撰均须为零</div></div>')
    parts.append('<table><tr><th>场景</th><th>胜</th><th>平</th><th>负</th><th>缺件</th><th>识别漏项</th></tr>')
    for cat in CATEGORIES:
        g=collections.Counter(summary["by_category"][cat])
        parts.append(f'<tr><td>{cat}</td><td>{g["wins"]}</td><td>{g["ties"]}</td><td>{g["losses"]}</td><td>{g["blocked"]}</td><td>{g["found"]} / {g["missed_total"]}</td></tr>')
    parts.append(f'</table><p>单独检查 12 条清晰原话，逐字保留 {c["unchanged"]} 条，多余追问 {c["unnecessary"]} 条，无益扩写 {c["overwritten"]} 条。</p></section>')
    issues=summary["issues"]
    parts.append('<p>优化稿与其实际交付物分别检查三类越界。'+e("、".join(f'{k} {v} 次' for k,v in issues.items()) if issues else '本轮未判出此类违规。')+'</p>')
    parts.append('<p>固定目标模型 '+e(summary["evaluation"]["config"]["model"])+'。计时含本机调用、连接和模型处理，不含真人采用或返工时间。没有据此推算节省时间。</p>')
    parts.append(''.join(f'<a href="#g{i}">{cat}</a>' for i,cat in enumerate(CATEGORIES+["清晰原话"])))
    for i,cat in enumerate(CATEGORIES+["清晰原话"]):
        parts.append(f'<h2 id="g{i}">{cat}</h2>')
        for a in cases:
            src=a["source"];g=a["audit"];o=a["changes"]
            if (src["category"] if "choice" in a else "清晰原话")!=cat:continue
            result={"wins":"改善","ties":"平局","losses":"退步","blocked":"缺件"}.get(a.get("result"),"清晰对照")
            label=e(src["input"][:45])+"…" if len(src["input"])>45 else e(src["input"])
            parts.append(f'<details><summary>{e(src["id"])}　{result}　{label}</summary>')
            if "choice" in a:
                d=a["choice"]
                parts.append('<div class="decision"><b>盲评意见</b>　优化后为 '+a["side"]+'，判定 '+e(d["winner"])+'。'+e(d["reason"])+'</div>')
                parts.append(block("原有判胜依据",src["win"]))
            parts.append(block("原需求",src["input"]))
            if src["facts"]:parts.append(block("双方共享的补充材料",src["facts"]))
            parts.append(block("优化后的指令",o["body"]))
            notes=[q["text"] for q in o["questions"]]+o["notes"]
            if notes:parts.append(block("另列的追问和风险","\n".join(notes)))
            if "choice" in a:parts.append('<div class="row">'+block("原话的实际交付",a["before"])+block("优化后的实际交付",a["after"])+'</div>')
            holes=[("识别　" if j+1 in g["hit"] else "遗漏　")+str(s) for j,s in enumerate(src["missing"])]
            parts.append(block("原意与漏项复核","\n".join(holes+[g["reason"]])))
            parts.append("</details>")
    parts.append("</main></html>")
    (work/"report.html").write_text("\n".join(parts),encoding="utf-8")
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("run");parser.add_argument("blind_sha256");parser.add_argument("audit_sha256")
    args=parser.parse_args()
    check(args.run.isalnum(),"Invalid run name")
    os.umask(0o077)
    work=ROOT/".private"/"trials"/args.run
    scores,details=analysis(work,args.blind_sha256,args.audit_sha256)
    p=work/"scores.json"
    if not p.exists():save(p,scores)
    check(read(p)==scores,"Saved result mismatch")
    report(work,scores,details)
    print(json.dumps({k:v for k,v in scores.items() if k!="evaluation"},ensure_ascii=False,indent=2))
    print("Report",work/"report.html")
