"""Find physical pages in a private local PDF text/OCR index. No network calls."""
import argparse
import hashlib
import json
import os
import sqlite3
import unicodedata
from pathlib import Path


VARIANTS = [
    ("双底", "双重底"), ("双顶", "双重顶"), ("杯柄", "带柄茶杯"),
    ("看涨期权", "认购期权", "买权"), ("看跌期权", "认沽期权", "卖权"),
    ("领口", "双限"), ("成交量", "交易量"), ("信用利差", "信用价差", "credit spread"),
    ("降息", "降低政策利率", "下调政策利率"),
]


def forms(term, b, literal):
    if not literal:
        if b==1 and term=="安全边际":
            return (term,"安全性")
        for group in VARIANTS:
            if term in group:
                return group
    return (term,)


def run(args):
    if not args.db.is_file():
        raise ValueError("本地索引不可用；可传 --db 新路径或改用 references/books.md。")
    db = sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    files = {}
    for b, filename, digest, n in db.execute("SELECT * FROM books ORDER BY id"):
        if args.book is not None and b != args.book:
            continue
        if Path(filename).name != filename:
            raise ValueError("Invalid filename in index.")
        src = args.root/filename
        files[b] = {"book": b, "file": str(src), "pages": n, "present": src.is_file()}
        if args.verify:
            if hashlib.sha256(src.read_bytes()).hexdigest()!=digest:
                raise ValueError(f"原书已更改，页码可能失效：{src}")
            files[b]["sha256"] = digest
    if not files:
        raise ValueError("书号不存在。")
    if not args.words and args.page is None:
        return list(files.values())
    if args.page is not None and (args.book is None or not 1<=args.page<=files[args.book]['pages'] or args.words):
        raise ValueError("查页须传 --book 和有效的物理页码，不同时传关键词。")
    terms=[unicodedata.normalize('NFKC',s).lower() for s in args.words if s.strip()]
    if args.page is None and not terms:
        raise ValueError("关键词不能为空。")
    matches=[]
    counts=dict.fromkeys(terms,0)
    for b in files:
        groups={w: forms(w,b,args.literal) for w in terms}
        pages=list(db.execute("SELECT p,m,flag,text FROM pages WHERE b=? ORDER BY p",(b,)))
        for pos,(i,mode,flag,body) in enumerate(pages):
            if args.page is not None and i!=args.page:
                continue
            data=body.lower()
            found={w:[form for form in group if form in data] for w,group in groups.items()}
            for w,variants in found.items():
                counts[w]+=bool(variants)
            if not all(found.values()):
                continue
            keys={x for vals in found.values() for x in vals}
            result=dict(book=b,file=files[b]["file"],original_present=files[b]["present"],
                        physical_page=i,mode=mode,review=flag or "未逐字校对")
            if b==5 and pos>0 and body.lstrip().startswith("图"):
                result["check_figure_on_previous_page"]=i-1
            if b==5 and not body and pos+1<len(pages):
                result["next_page_context"]=pages[pos+1][3][:100]
            if args.page:
                result["untrusted_text"]=body
            else:
                result["matched_forms"]=sorted(keys)
                first=min(data.index(word) for word in keys)
                result["untrusted_excerpt"]=body[max(0,first-40):first+105]
            hits=sum(data.count(word) for word in keys)
            matches.append((hits,result))
    matches.sort(key=lambda x:-x[0])
    if not matches:
        return dict(matches=0,items=[],pages_per_term=counts,
                    hint="未找到同页匹配；分开搜、换异译/英文或查章节。零匹配不证明原书没有论述。")
    return {"matches":len(matches),"items":[v for _,v in matches[:args.limit]]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("words",nargs="*",help="All terms or their variants must occur on the same page.")
    p.add_argument("--literal",action="store_true",help="Disable translation variants.")
    p.add_argument("--book",type=int)
    p.add_argument("--page",type=int)
    p.add_argument("--verify",action="store_true")
    p.add_argument("--limit",type=int,default=5)
    p.add_argument("--db", type=Path, default=Path(os.environ.get("MARKET_LIBRARY_DB", "pages.sqlite")))
    p.add_argument("--root", type=Path, default=Path(os.environ.get("MARKET_LIBRARY_ROOT", ".")))
    args=p.parse_args()
    if not 1<=args.limit<=100:
        p.error("limit must be 1..100")
    try:
        print(json.dumps(run(args),ensure_ascii=False,indent=2))
    except (ValueError,OSError,sqlite3.Error) as exc:
        p.error(str(exc))
