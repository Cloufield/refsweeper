#!/usr/bin/env python3
"""RefSweeper / 参考文献探查

Check references for retractions, corrections, integrity flags and public reports.
探查参考文献中的撤稿、更正、科研诚信标记和公开讨论记录。

  refsweeper.py --file -                  one reference per line on stdin / 从标准输入读取，每行一条
  refsweeper.py --file refs.bib           .bib .ris .nbib .json(CSL) .txt .docx .md .tex
  refsweeper.py --doi 10.1038/s41586-026-11418-2 --all --science-audit  # Nature bibliography / 探查 Nature 论文的引文列表

Markdown report by default. Use --format json for structured data. 默认生成 Markdown 探查报告，可用 --format json 导出结构化数据。
Lists are refreshed on every run. Use --use-cache for a quick recheck. 每次默认刷新名单，快速复查可加 --use-cache。
DOIs go to Crossref and, with --science-audit, scienceaudit.ai. --match-titles sends citation text to Crossref.
默认仅向 Crossref 发送 DOI。--science-audit 还向 scienceaudit.ai 发送 DOI。--match-titles 向 Crossref 发送题录。

exit codes: 0 done / 探查完成; 1 cannot run / 无法执行; 2 bad usage / 参数错误; 3 incomplete, a source failed / 部分数据源获取失败
"""
import argparse, csv, datetime, difflib, gzip, html, http.client, io, json, os, re, sys, tempfile, threading, time, zlib
import urllib.error, urllib.parse, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

VERSION = "1.0"
SCHEMA = 1              # 输出结构改了不兼容时加 1
UA = f"refsweeper/{VERSION}"
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "refsweeper")
CROSSREF = "https://api.crossref.org/works"
SCIENCE_AUDIT = "https://scienceaudit.ai/"
AI_LISTS = {"blacklight", "mso", "audit"}
LISTS = {
    "blacklight": ("Blacklight Science", "https://blacklight.science/posts/papers-report-rng-data/",
                   "https://blacklight.science/posts/papers-report-rng-data/data/seeded_in_paper.csv"),
    "mso": ("Metascience Observatory", "https://metascienceobservatory.org/scaling-forensic-metascience/findings",
            "https://metascienceobservatory.org/scaling-forensic-metascience/findings/projects/europepmc-rng"),
    "audit": ("Audit Science", "https://audit.science/", "https://audit.science/rpc/findings.list?page_size=100"),
    "paperflags": ("Paper Flags", "https://paperflags.vercel.app/", "https://paperflags.vercel.app/front.json"),
}
MIN_ROWS = 300          # 名单少于这个数，当作格式变了，不当作"没有命中"
MAX_AGE = 24 * 3600
RETRACT = {"retraction", "withdrawal", "removal", "partial_retraction"}
CONCERN = {"expression_of_concern", "correction", "corrigendum", "erratum", "addendum", "clarification"}
STATUSES = ["retracted", "notice", "flagged", "unchecked", "none"]
LANG = "en"
# 代码 -> (中文, 英文)。JSON 里只出现代码，md 报告按语言换成文字
WORDS = {
    "retracted": ("已撤稿", "Retracted"), "notice": ("有更正或关注声明", "Correction or expression of concern"),
    "flagged": ("有标记或公开讨论，待核实", "Flag or public report, needs review"), "unchecked": ("未能探查", "Could not be checked"),
    "none": ("未发现记录", "No record found"),
    "human": ("经人工复核", "reviewed by a human"), "ai": ("仅经 AI 复核，非人工认定", "reviewed by AI only, no human determination"),
    "unspecified": ("未说明是否经人工复核", "human review not stated"),
    "authors_responded": ("作者已回应", "authors responded"), "journal_responded": ("期刊已回应", "journal responded"),
    "retraction": ("名单记录为已撤稿", "listed as retracted"), "correction": ("名单记录为有更正", "listed as corrected"),
    "expression_of_concern": ("名单记录为有关注声明", "listed with an expression of concern"),
    "on_pubpeer": ("来源提及 PubPeer 讨论，未独立核实", "source reports PubPeer discussion, unverified"),
    "no_doi": ("无 DOI", "no DOI"), "not_in_crossref": ("Crossref 未收录该 DOI", "DOI not registered with Crossref"),
    "crossref_unavailable": ("Crossref 查询失败", "Crossref query failed"),
}
DOI = re.compile(r"10\.\d{4,9}/[^\s\"'<>\\{}|，；。、）】]+", re.I)
GAP = {"api.crossref.org": 1.1, "scienceaudit.ai": 1.0}
SLOTS = {"api.crossref.org": 1}     # 其他网站同时最多 3 个
_hosts, _guard = {}, threading.Lock()
NET_ERRORS = (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError, IndexError, EOFError, zlib.error)


class Fail(Exception):
    """做不了：code 给程序看，message 给人看。"""
    def __init__(self, code, zh, en):
        super().__init__(T(zh, en))
        self.code = code


def T(zh, en):
    return zh if LANG == "zh" else en


def word(code):
    return T(*WORDS[code]) if code in WORDS else code


def clean(d):
    d = html.unescape(urllib.parse.unquote(d)).strip().lower()
    while d:
        if d[-1] in ".,;:*_`" or (d[-1] == ")" and d.count(")") > d.count("(")) \
                or (d[-1] == "]" and d.count("]") > d.count("[")):
            d = d[:-1]
        else:
            break
    return d


def canon(d):
    """去掉从网页链接里带来的尾巴：?参数、/full、/pdf，bioRxiv 和 medRxiv 的版本号。"""
    if "<" in html.unescape(d):         # 老式 DOI（SICI），里面的 <>;# 都是 DOI 的一部分
        return html.unescape(urllib.parse.unquote(d)).strip().lower()
    d = clean(re.sub(r"[?#].*$", "", d))
    d = re.sub(r"/(full|abstract|e?pdf|html|meta)$", "", d)
    if re.match(r"10\.(1101|64898)/", d):
        d = re.sub(r"(v\d+)?(\.(full|abstract)([.-][a-z]+)*)?$", "", d)
    return d


def base(d):
    """去掉预印本的版本号，只用来比对名单。"""
    return re.sub(r"(?:\.v|(?<=\d)v)\d+$", "", d)


def get(url, tries=3):
    host = urllib.parse.urlsplit(url).netloc
    with _guard:
        st = _hosts.setdefault(host, {"slot": threading.Semaphore(SLOTS.get(host, 3)), "lock": threading.Lock(), "next": 0.0})
    for i in range(tries):
        pause = 3 * (i + 1)
        with st["slot"]:
            with st["lock"]:
                wait = st["next"] - time.time()
                if wait > 0:
                    time.sleep(wait)
                st["next"] = time.time() + GAP.get(host, 0.3)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = r.read()
                    if data.startswith(b"\x1f\x8b"):
                        data = gzip.decompress(data)
                    return data.decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or i == tries - 1:
                    raise
                after = e.headers.get("Retry-After", "")
                pause = min(int(after), 30) if after.isdigit() else 8 if e.code == 429 else pause
            except (OSError, http.client.HTTPException):      # 断网、超时、连接中断、只收到一半
                if i == tries - 1:
                    raise
            if host in SLOTS:
                time.sleep(pause)       # 被限流时别让排队的请求接着发
                pause = 0
        time.sleep(pause)


# ---------- 科研诚信标记来源 ----------
def entry(title, claim, review, status=(), url=""):
    return {"title": " ".join(html.unescape(title or "").split()), "claim": " ".join(html.unescape(claim).split()), "review": review, "list_status": list(status), "url": url}


def fetch_blacklight(url):
    out = {}
    for r in csv.DictReader(io.StringIO(get(url))):
        m = DOI.search(r["paper_link"])
        if m:
            out[base(clean(m[0]))] = entry(r["title"], r["summary"], "unspecified")
    return out


def fetch_mso(url):
    s = "".join(json.loads('"' + x + '"')
                for x in re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', get(url)))
    out, dec = {}, json.JSONDecoder()
    for m in re.finditer(r'\{"added":', s):
        r, _ = dec.raw_decode(s, m.start())
        out[base(clean(r["doi"]))] = entry(r["title"], r["one_line"], "human" if r["review"] == "human" else "ai", [
            k for k in ("authors_responded", "journal_responded", "retraction", "correction", "expression_of_concern")
            if k in r["status"]])
    return out


def fetch_audit(url):
    """分页取整份名单，在本地比对。每篇论文只列排在最前的一条。"""
    def page(n):
        return json.loads(get(f"{url}&page={n}"))
    first = page(1)
    with ThreadPoolExecutor(3) as ex:
        pages = [first, *ex.map(page, range(2, first["total_pages"] + 1))]
    out, seen = {}, set()
    for r in (r for p in pages for r in p["items"]):
        seen.add(r["paper_id"])
        if r.get("paper_doi"):
            out.setdefault(base(clean(r["paper_doi"])), entry(r["paper_title"], r["title"], "ai", [
                c for k, c in (("is_retracted", "retraction"), ("has_expression_of_concern", "expression_of_concern"),
                               ("has_correction", "correction"), ("is_on_pubpeer", "on_pubpeer")) if r.get(k)],
                f"https://audit.science/finding/{r['id']}"))
    if len(seen) < first["total"] * 0.95:
        raise ValueError(f"expected {first['total']} papers, got {len(seen)}")
    return out


def fetch_paperflags(url):
    """网站目录把精选条目和压缩的历史记录分开发布，两部分必须属于同一份快照。"""
    data = json.loads(get(url))
    archive = json.loads(get(urllib.parse.urljoin(url, "archive.gz")))
    if len(archive) != data["info"]["archive"] or len(data["front"]) + len(archive) != data["info"]["total"]:
        raise ValueError("Paper Flags snapshot mismatch")
    out = {}
    for row in data["front"] + archive:
        if isinstance(row, list):
            pid, doi, title, _, _, claim = row[:6]
            status = "Retracted"
        else:
            pid, doi, title, claim, status = row["id"], row["d"], row["t"], row["h"], row["s"]
        if not doi or not title or not pid:
            raise ValueError("incomplete Paper Flags record")
        notes = {"Retracted": ["retraction"], "Corrected": ["correction"]}.get(status, [])
        link = urllib.parse.urljoin(url, "paper/" + urllib.parse.quote(pid, safe=""))
        out.setdefault(clean(doi), entry(title, claim, "unspecified", notes, link))
    return out


FETCH = {"blacklight": fetch_blacklight, "mso": fetch_mso, "audit": fetch_audit, "paperflags": fetch_paperflags}


def science_audit_record(doi):
    """Science Audit 搜索近 30 天，搜索结果还须在详情页核对 DOI，避免前缀误匹配。"""
    page = get(SCIENCE_AUDIT + "?" + urllib.parse.urlencode({"q": doi}), tries=2)
    counts = re.search(r'<p class="results">“(.*?)” · ([\d,]+) papers? of [\d,]+ questioned in the last 30 days', page)
    if not counts or html.unescape(counts[1]).lower() != doi:
        raise ValueError("unexpected Science Audit search page")
    found = int(counts[2].replace(",", ""))
    cards = {}
    for card in re.findall(r'<li class="paper\b[^"]*">(.*?)</li>', page, re.S):
        link = re.search(r'<a href="(/paper/[\w-]+)">(.*?)</a>', card, re.S)
        hook = re.search(r'<p class="hook">(.*?)</p>', card, re.S)
        if link and hook:
            cards[link[1]] = (link[2], hook[1])
    if len(cards) != found:
        raise ValueError(f"Science Audit returned {len(cards)} of {found} results")
    for path, (title, claim) in cards.items():
        url = urllib.parse.urljoin(SCIENCE_AUDIT, path)
        detail = get(url, tries=2)
        primary = re.search(r'<p class="meta">\s*<a href="https://doi\.org/([^"]+)"', detail)
        if not primary:
            raise ValueError("missing Science Audit paper DOI")
        if clean(primary[1]) == doi:
            return entry(title, claim, "unspecified", url=url)
    return None


def search_science_audit(dois):
    records, failures = {}, []
    error = None
    for i, doi in enumerate(dois):
        try:
            hit = science_audit_record(doi)
            if hit:
                records[doi] = hit
        except NET_ERRORS as e:
            error = f"{type(e).__name__}: {e}"
            failures.append(doi)
            if i and dois[i - 1] in failures:
                failures.extend(dois[i + 1:])
                break
    return records, source("science_audit", "Science Audit", SCIENCE_AUDIT, ok=not failures,
                           retrieved_at=iso(time.time()) if len(failures) < len(dois) else None, error=error, failed_dois=failures,
                           queried=len(dois) - len(failures), window_days=30)


def iso(t):
    return datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def source(sid, name, url, **kw):
    mode = "live" if kw.get("ok", True) else "partial" if kw.get("queried") else "failed"
    return {"id": sid, "name": name, "url": url, "ok": True, "stale": False, "retrieved_at": None, "papers": None,
            "error": None, "retrieval": mode, **kw}


def record_list_retrieval(st, data, downloaded):
    """记录实际使用的数据来源。刷新失败时保留原缓存的时间。"""
    if not st["ok"]:
        st.update(retrieval="fallback" if data else "failed", stale=bool(data))
    else:
        st["retrieval"] = "downloaded" if downloaded else "cached"
    if data:
        st["retrieved_at"] = iso(data["time"])


def read_cache(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        ok = len(d["records"]) >= MIN_ROWS and all({"title", "claim", "review", "list_status", "url"} <= set(v)
                                                   for v in d["records"].values())
        return d if ok and d["time"] <= time.time() + 60 else None
    except NET_ERRORS:
        return None


def write_cache(path, data):
    """先写临时文件再换名，免得留下半个文件。写不了也不影响这次查询。"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError as e:
        print(f"refsweeper: cache not written: {e}", file=sys.stderr)


def load_list(key, refresh):
    """返回 (记录, 状态)。取不到时记录为 None，不能当成没有命中。"""
    name, page, url = LISTS[key]
    path = os.path.join(CACHE, f"{key}.v3.json")
    st, data = source(key, name, page), read_cache(path)
    download = refresh or not data or time.time() - data["time"] >= MAX_AGE
    if download:
        try:
            print(f"refsweeper: downloading {name}", file=sys.stderr)
            rec = FETCH[key](url)
            if len(rec) < MIN_ROWS:
                raise ValueError(f"only {len(rec)} records, the page format may have changed")
            data = {"time": time.time(), "records": rec}
            write_cache(path, data)
        except NET_ERRORS as e:
            st.update(ok=False, error=f"{type(e).__name__}: {e}")
    record_list_retrieval(st, data, download)
    if not data:
        return None, st
    st["papers"] = len(data["records"])
    return data["records"], st


# ---------- 读参考文献 ----------
def ref(title="", doi="", raw=""):
    return {"title": " ".join(title.split()), "doi": canon(doi) if doi else "", "raw": " ".join(raw.split())[:400],
            "matched": False}


def doi_field(s):
    """从专门放 DOI 或网址的字段里取 DOI；整个字段就是 DOI 时原样收下，不怕里面有 <>。"""
    s = html.unescape(str(s or "")).strip()
    m = re.fullmatch(r"(?:(?:https?://)?(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/\S+<\S+>\S+)", s, re.I) or DOI.search(s)
    return (m[1] if m and m.re is not DOI else m[0]) if m else ""


def citation_doi(raw):
    """部分题录把链接和裸 DOI 连写两遍。只折叠完全相同的两段。"""
    m = DOI.search(raw)
    if not m:
        return ""
    doi = clean(m[0])
    half = len(doi) // 2
    if doi[half:half+1] == "." and doi[:half] == doi[half+1:]:
        return doi[:half]
    return doi


def from_crossref(doi):
    try:
        m = json.loads(get(f"{CROSSREF}/{urllib.parse.quote(doi, safe='')}"))["message"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise Fail("doi_not_found", f"Crossref 未收录该 DOI：{doi}", f"DOI not registered with Crossref: {doi}")
        raise Fail("crossref_unavailable", f"Crossref 暂时无法访问（{e}），请稍后重试", f"Crossref is unavailable ({e}); please retry later")
    except NET_ERRORS as e:
        raise Fail("crossref_unavailable", f"Crossref 暂时无法访问（{e}），请稍后重试", f"Crossref is unavailable ({e}); please retry later")
    if not m.get("reference"):
        raise Fail("no_deposited_references", "出版社未向 Crossref 提交该论文的参考文献，请改用 --file 提供参考文献列表",
                   "The publisher did not deposit this reference list with Crossref; use --file instead")
    out = []
    previous_split = None
    for r in m["reference"]:
        raw = r.get("unstructured") or ", ".join(str(r[k]) for k in ("author", "article-title", "volume-title",
                                                 "journal-title", "year", "volume", "first-page") if r.get(k))
        embedded = citation_doi(raw)
        split = re.fullmatch(r"#cr-split#-(.+)\.(\d+)", r.get("key") or "")
        # 仅合并同一拆分键下、紧跟主条目的 DOI 尾行。不同原编号的重复引用仍保留。
        if (split and split[2] == "2" and previous_split == split[1] and embedded
                and embedded == out[-1]["doi"]
                and re.fullmatch(r"\s*(?:https?://(?:dx\.)?doi\.org/)?10\.\d{4,9}/\S+(?:\s+[\d.]+)?\s*", raw, re.I)):
            previous_split = None
            continue
        previous_split = split[1] if split and split[2] == "1" else None
        d = r.get("DOI") or embedded
        out.append(ref(r.get("article-title") or r.get("volume-title") or "", d, raw))
    return (m.get("title") or [doi])[0], out


def bib_field(e, name):
    m = re.search(r"(?<![\w-])" + name + r"\s*=\s*", e, re.I)
    if not m or m.end() >= len(e):
        return ""
    i = m.end()
    if e[i] == "{":
        depth = 0
        for j in range(i, len(e)):
            depth += {"{": 1, "}": -1}.get(e[j], 0)
            if depth == 0:
                return re.sub(r"[{}]", "", e[i + 1:j])
        return ""
    if e[i] == '"':
        return re.sub(r"[{}]", "", e[i + 1:].split('"')[0])
    return re.split(r"[,\n}]", e[i:])[0].strip()


def parse_bib(text):
    out = []
    for e in re.split(r"(?m)^\s*(?=@)", text):
        if not re.match(r"@\w+\s*[{(]", e) or re.match(r"@(comment|string|preamble)", e, re.I):
            continue
        t = bib_field(e, "title")
        d = next(filter(None, (doi_field(bib_field(e, k).replace("\\", "")) for k in ("doi", "url", "note", "eprint"))), "")
        raw = ". ".join(x for x in (bib_field(e, "author"), t, bib_field(e, "journal"), bib_field(e, "year")) if x)
        out.append(ref(t, d, raw or e))
    return out


def parse_tagged(text):
    """RIS（EndNote、Zotero 等导出）和 PubMed 的 .nbib。"""
    recs, last = [], None
    for line in text.splitlines():
        m = re.match(r"([A-Z][A-Z0-9]{1,3}) *- ?(.*)", line)
        if m:
            tag, val = m[1], m[2].strip()
            if tag in ("TY", "PMID") or not recs:
                recs.append({})
            recs[-1].setdefault(tag, []).append(val)
            last = recs[-1][tag]
        elif line.strip() and last:
            last[-1] += " " + line.strip()
    out = []
    for r in recs:
        def one(*tags):
            return next((r[t][0] for t in tags if r.get(t) and r[t][0]), "")
        t = one("TI", "T1", "CT")
        ids = r.get("DO", []) + [x for k in ("LID", "AID") for x in r.get(k, []) if "[doi]" in x] + r.get("UR", []) + r.get("L3", [])
        d = next(filter(None, map(doi_field, ids)), "")
        raw = ". ".join(x for x in (", ".join((r.get("AU") or r.get("A1") or [])[:3]), t, one("JO", "JF", "T2", "TA", "JT"),
                                    one("PY", "Y1", "DP")) if x)
        out.append(ref(t, d, raw or next((r[k][0] for k in ("UR", "ID", "PMID") if r.get(k)), "(empty entry)")))
    return out


def parse_csl(text):
    try:
        d = json.loads(text)
    except ValueError as e:
        raise Fail("bad_file", f"JSON 格式无效：{e}", f"Not valid JSON: {e}")
    if isinstance(d, dict):
        d = next((d[k] for k in ("items", "references") if isinstance(d.get(k), list)), [d])
    out = []
    for r in d:
        if isinstance(r, str):
            m = DOI.search(r)
            out.append(ref("", m[0] if m else "", r))
        elif isinstance(r, dict):
            t = r.get("title") or ""
            t = t[0] if isinstance(t, list) and t else t if isinstance(t, str) else ""
            d = doi_field(r.get("DOI") or r.get("doi") or r.get("URL"))
            au = r.get("author") if isinstance(r.get("author"), list) else []
            names = ", ".join(a.get("family") or a.get("last") or a.get("literal") or a.get("formatted") or "" for a in au[:3] if isinstance(a, dict))
            raw = ". ".join(x for x in (names, t, str(r.get("container-title") or r.get("journal") or "")) if x)
            out.append(ref(t, d, raw or str(r.get("URL") or r.get("url") or r.get("id") or "(empty entry)")))
    return out


HEADING = re.compile(r"\W*(\d+\.?\s*)?(references?( list| cited)?|bibliography|works cited|literature cited|参考文献|引用文献)\W*", re.I)
NATURE = re.compile(r"nature\.com/articles/((?:s\d{5}-|nature|ng\.|nm\.|nbt\.|nmeth\.|ncomms|srep)[\w.-]*\w)", re.I)


def parse_lines(text):
    out = []
    for line in filter(str.strip, text.splitlines()):
        if HEADING.fullmatch(line.strip()):
            continue
        # nature.com 的文章网址里就是 DOI 的后半段
        ds = list(dict.fromkeys(canon(m[0]) for m in DOI.finditer(line))) \
            or [canon("10.1038/" + m[1]) for m in [NATURE.search(line)] if m] or [""]
        out += [ref("", d, line) for d in ds]
    return out


def parse_dois(text):
    ds = dict.fromkeys(canon(m[0]) for m in DOI.finditer(html.unescape(text)))
    return [ref("", d) for d in ds if d]


def decode(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    if b"\0" in b[:4096]:
        raise Fail("unsupported_format", "不支持该文件格式，请将参考文献整理为 .txt 文件，每行一条",
                   "This file type cannot be read; put the references in a .txt file, one per line")
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("latin-1")


def read_input(path):
    ext = ".txt" if path == "-" else os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        raise Fail("unsupported_format", "不支持 PDF，请先将参考文献提取为 .txt 文件，每行一条",
                   "PDF is not supported; extract the references to a .txt file, one per line")
    try:
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                parts = []
                for n in z.namelist():
                    if re.match(r"word/(document|footnotes|endnotes)\.xml$", n) or n.startswith("word/_rels/"):
                        x = z.read(n).decode("utf-8", "replace")
                        parts.append(re.sub(r"<[^>]+>", "", re.sub(r"</w:p>|</w:tr>", "\n", x)))
                        parts.extend(re.findall(r'Target="([^"]+)"', x))
                text = "\n".join(parts)
        elif path == "-":
            text = decode(sys.stdin.buffer.read())
        else:
            with open(path, "rb") as f:
                text = decode(f.read())
    except (OSError, zipfile.BadZipFile) as e:
        raise Fail("cannot_read_file", f"无法读取文件：{e}", f"Cannot read: {e}")
    return ext, text


def from_file(path):
    """返回 (条目, 提醒)。"""
    ext, text = read_input(path)
    if ext == ".bib":
        return parse_bib(text), []
    if ext in (".ris", ".nbib"):
        return parse_tagged(text), []
    if ext == ".json":
        return parse_csl(text), []
    if ext == ".txt":
        return parse_lines(text), []
    return parse_dois(text), [{"code": "only_dois_read", "message": T(
        f"{ext or '该类'} 文件仅识别标注了 DOI 的文献，未标注的条目未计入。如需完整探查，请将参考文献整理为 .txt 文件，每行一条",
        f"In {ext or 'this kind of'} files only references with a DOI are recognised, the rest are not counted. "
        "To cover them all, put the references in a .txt file, one per line")}]


# ---------- 查 Crossref ----------
def norm(s):
    s = re.sub(r"\W+", " ", re.sub(r"<[^>]+>", "", s).lower()).strip()
    # 撤稿后出版社会在题目前面加字，不去掉就会漏掉已撤稿的
    return re.sub(r"^(retracted|withdrawn|removed)( (article|paper|chapter))? ", "", s)


def title_key(s):
    """只留字母和数字的题目，用来在本机比对名单。去掉"更正："这类前缀。"""
    s = re.sub(r"^((author|publisher) )?(correction|erratum|corrigendum|addendum)( to)? ", "", norm(html.unescape(s)))
    return s.replace(" ", "")


def title_index(records):
    out = {}
    for d, x in records.items():
        k = title_key(x["title"])
        if len(k) >= 30:                # 太短的题目容易撞
            out[k] = d
    return out


def by_title(r, title, index):
    """返回名单里题目相同的 DOI。有题目就要求整个相同；只有题录文字时，要求名单里的题目整个出现在里面。"""
    if title:
        return index.get(title_key(title))
    raw = title_key(r["raw"])
    return next((d for k, d in index.items() if k in raw), None) if raw else None


def match_title(r):
    """没有 DOI 的，按题录找；题目对不上就不认。"""
    q = r["title"] or r["raw"]
    if len(norm(q)) < 20:
        return
    url = f"{CROSSREF}?" + urllib.parse.urlencode({"query.bibliographic": r["raw"] or q, "rows": 3,
                                                   "select": "DOI,title"})
    for it in json.loads(get(url))["message"]["items"]:
        t = norm((it.get("title") or [""])[0])
        if len(t) < 20:
            continue
        ok = difflib.SequenceMatcher(None, t, norm(r["title"])).ratio() > 0.93 if r["title"] else t in norm(r["raw"])
        if ok:
            r.update(doi=clean(it["DOI"]), matched=True)
            return


def crossref_status(dois):
    """返回 ({doi: {title, updates, related}}, 没取到的 DOI, 错误)。Crossref 里没有的两边都不在。"""
    got, failed, err, bad = {}, set(), None, 0
    safe = [d for d in dois if "," not in d]
    for i in range(0, len(safe), 100):
        part = safe[i:i + 100]
        if bad >= 2:                    # 连着两批都不行，就不再等了
            failed.update(part)
            continue
        url = f"{CROSSREF}?" + urllib.parse.urlencode({"filter": ",".join("doi:" + d for d in part), "rows": len(part),
                                                       "select": "DOI,title,updated-by,relation"})
        try:
            for m in json.loads(get(url))["message"]["items"]:
                got[m["DOI"].lower()] = m
            bad = 0
        except NET_ERRORS as e:
            failed.update(part)
            err, bad = f"{type(e).__name__}: {e}", bad + 1
    for d in [d for d in dois if d not in got and d not in failed]:     # 批量没返回的，单独再查一次
        if bad >= 2:
            failed.add(d)
            continue
        try:
            got[d] = json.loads(get(f"{CROSSREF}/{urllib.parse.quote(d, safe='')}"))["message"]
            bad = 0
        except NET_ERRORS as e:
            if getattr(e, "code", None) != 404:
                failed.add(d)
                err, bad = f"{type(e).__name__}: {e}", bad + 1
    res = {}
    for d, m in got.items():
        ups = {}
        for u in m.get("updated-by") or []:
            kind = (u.get("type") or "").lower().replace("-", "_").replace(" ", "_")
            p = ((u.get("updated") or {}).get("date-parts") or [[None]])[0]
            date = "-".join(f"{x:02d}" if n else str(x) for n, x in enumerate(p) if x)
            ups[(kind, (u.get("DOI") or "").lower())] = {"type": kind, "doi": u.get("DOI") or None, "date": date or None}
        rel = [x["id"] for k in ("is-preprint-of", "has-preprint") for x in (m.get("relation") or {}).get(k) or []
               if x.get("id-type") == "doi" and x.get("id")]
        res[d] = {"title": (m.get("title") or [""])[0], "updates": list(ups.values()), "related": [clean(x) for x in rel],
                  "published": [clean(x["id"]) for x in (m.get("relation") or {}).get("is-preprint-of") or []
                                if x.get("id-type") == "doi" and x.get("id")]}
    return res, failed, err


# ---------- 汇总 ----------
def check(refs, match, refresh, science_audit=False):
    """返回 (results, sources, warnings)。"""
    warns, bad = [], 0
    todo = [r for r in refs if not r["doi"]] if match else []
    for i, r in enumerate(todo):
        if bad >= 2:
            break
        if i % 10 == 0:
            print(f"refsweeper: matching titles {i}/{len(todo)}", file=sys.stderr, flush=True)
        try:
            match_title(r)
            bad = 0
        except NET_ERRORS as e:
            bad += 1
            warns.append({"code": "title_match_failed", "message": f"{type(e).__name__}: {e}"})
    dois = list(dict.fromkeys(r["doi"] for r in refs if r["doi"]))
    with ThreadPoolExecutor(len(LISTS) + 2) as ex:
        job = ex.submit(crossref_status, dois) if dois else None
        search = ex.submit(search_science_audit, dois) if science_audit and dois else None
        loaded = dict(zip(LISTS, ex.map(lambda k: load_list(k, refresh), LISTS)))
        cr, failed, err = job.result() if job else ({}, set(), None)
        if search:
            loaded["science_audit"] = search.result()
    # 引的是预印本时，正式版的撤稿和更正也要看
    pub = list(dict.fromkeys(x for v in cr.values() for x in v["published"] if x not in cr))
    more, lost, err2 = crossref_status(pub) if pub else ({}, set(), None)
    every, failed, err = {**more, **cr}, failed | lost, err or err2
    dois = list(dict.fromkeys(dois + pub))
    sources = []
    if dois:
        sources.append(source("crossref", "Crossref + Retraction Watch", "https://www.crossref.org/", ok=not failed,
                              queried=len(dois) - len(failed), matched_dois=len(every),
                              retrieved_at=iso(time.time()) if len(failed) < len(dois) else None,
                              error=f"{len(failed)}/{len(dois)} DOIs not retrieved: {err}" if failed else None))
    sources += [st for _, st in loaded.values()]
    index = {k: title_index(rec) for k, (rec, _) in loaded.items() if rec and k in LISTS}
    results = []
    for i, r in enumerate(refs, 1):
        d, info = r["doi"], cr.get(r["doi"])
        title = " ".join(html.unescape(info["title"]).split()) if info and info["title"] else r["title"]
        ups = [{**u, "applies_to": x} for x in ([d, *info["published"]] if info else []) if x in every
               for u in every[x]["updates"] if u["type"] in RETRACT | CONCERN]
        flags = []
        for k, (rec, st) in loaded.items():
            if not rec:
                continue
            key = base if k in AI_LISTS else clean
            hits = {key(d): "doi"} if d else {}
            for x in info["related"] if info and k != "science_audit" else []:
                hits.setdefault(key(x), "related_doi")
            hits = {x: how for x, how in hits.items() if x in rec}
            same = by_title(r, title, index[k]) if not hits and k in index else None
            for x, how in {**hits, **({same: "title"} if same else {})}.items():
                f = rec[x]
                flags.append({"source": k, "claim": f["claim"], "review": f["review"], "list_status": f["list_status"],
                              "url": f["url"] or st["url"], "flagged_doi": x, "flagged_title": f["title"], "matched_by": how})
        kinds, reason = {u["type"] for u in ups}, None
        if kinds & RETRACT or (info and re.match(r"\W*(retracted|withdrawn|removed)\b", title, re.I)):
            status = "retracted"
        elif kinds:
            status = "notice"
        elif flags:
            status = "flagged"
        elif info:
            status = "none"
        else:
            status = "unchecked"
        if not info:                    # 即使已被标记，也说明撤稿状态没查到
            reason = "no_doi" if not d else "crossref_unavailable" if d in failed else "not_in_crossref"
        query = f'site:pubpeer.com "{d}"' if d else None
        results.append({"index": i, "status": status, "doi": d or None, "title": title or None, "citation": r["raw"] or None,
                        "doi_matched_by_title": r["matched"], "updates": ups, "flags": flags, "reason": reason,
                        "pubpeer_search_url": "https://www.google.com/search?" + urllib.parse.urlencode({"q": query}) if query else None,
                        "pubpeer_url": f"https://pubpeer.com/search?q={urllib.parse.quote(d)}" if d else None})
    for sid, (_, st) in loaded.items():
        st["hits"] = sum(any(f["source"] == sid for f in r["flags"]) for r in results)
    return results, sources, warns


def payload(kind, value, title, results, sources, warns, everything):
    n = {k: sum(r["status"] == k for r in results) for k in STATUSES}
    ai = sum(any(f["source"] in AI_LISTS for f in r["flags"]) for r in results)
    queried = {s["id"] for s in sources}
    missing = [name for key, name in (("crossref", "Crossref + Retraction Watch"), ("science_audit", "Science Audit"))
               if key not in queried]
    return {"schema_version": SCHEMA, "tool": "refsweeper", "version": VERSION, "ok": True,
            "complete": all(s["ok"] for s in sources) and not any(w["code"] == "title_match_failed" for w in warns),
            "checked_at": iso(time.time()), "input": {"type": kind, "value": value, "title": title},
            "summary": {"total": len(results), **n, "with_flag": sum(bool(r["flags"]) for r in results), "with_ai_flag": ai},
            "results": [r for r in results if everything or r["status"] != "none" or r["doi_matched_by_title"]],
            "sources": sources, "not_queried": missing + ["PubPeer"], "warnings": warns}


def cell(s):
    return " ".join((s or "").replace("•", " ").split())


def source_table(sources):
    labels = {"downloaded": T("本次下载", "Downloaded"), "cached": T("复用缓存", "Cached"),
              "fallback": T("刷新失败，使用旧缓存", "Refresh failed, using earlier cache"),
              "failed": T("获取失败", "Unavailable"), "partial": T("部分查询失败", "Partial lookup"),
              "live": T("在线查询", "Live lookup")}
    lines = [T("| 来源 | 获取状态 | 名单规模或查询量 | 数据获取时间 |",
               "| Source | Retrieval | List size or lookup volume | Retrieved at |"), "|---|---|---|---|"]
    details = []
    for x in sources:
        size = "—"
        if x["papers"] is not None:
            size = T(f"{x['papers']:,} 篇", f"{x['papers']:,} papers")
        elif "queried" in x:
            size = T(f"已查 {x['queried']} 个 DOI", f"{x['queried']} DOIs checked")
            if "window_days" in x:
                size += T(f"（近 {x['window_days']} 天）", f" (last {x['window_days']} days)")
        if "hits" in x and x["ok"]:
            size += T(f"，命中 {x['hits']} 条", f", {x['hits']} matches")
        if "matched_dois" in x:
            size += T(f"，收录 {x['matched_dois']} 个", f", {x['matched_dois']} indexed")
        lines.append(f"| [{x['name']}]({x['url']}) | {labels[x['retrieval']]} | {size} | {x['retrieved_at'] or '—'} |")
        if x["error"]:
            details.append(f"- {x['name']} · {cell(x['error'])}")
        if x.get("failed_dois"):
            details.append(T("- 查询失败或跳过的 DOI ", "- Failed or skipped DOIs ") + ", ".join(x["failed_dois"]))
    return lines + [""] + details + ([""] if details else [])


def doi_link(doi, label=None):
    url = "https://doi.org/" + urllib.parse.quote(doi, safe="/:;.-_")
    return f"[{label or doi}]({url})"


def reference_detail(r, names):
    title = cell(r["title"] or r["citation"] or r["doi"]) or T("题录缺失", "Missing citation")
    lines = [f"### [{r['index']}] {title}", ""]
    if r["doi"]:
        lines += [doi_link(r["doi"]), ""]
    if r["reason"]:
        lines += [T("**撤稿状态未核实**", "**Retraction status unverified**") + " · " + word(r["reason"]), ""]
    if r["updates"]:
        lines += [T("**正式通知**", "**Formal notices**"), ""]
        for u in r["updates"]:
            kind = u["type"]
            label = T({"correction": "更正", "retraction": "撤稿", "expression_of_concern": "关注声明",
                       "withdrawal": "撤回", "erratum": "勘误", "corrigendum": "勘误"}.get(kind, kind),
                      kind.replace("_", " ").capitalize())
            link = doi_link(u["doi"], label) if u["doi"] else label
            version = T("针对正式发表版本", "published version") if u["applies_to"] != r["doi"] else ""
            lines.append("- " + " · ".join(filter(None, (u["date"], link, version))))
        lines.append("")
    elif r["status"] == "retracted":
        lines += [T("Crossref 题名含撤稿或撤回标记，尚需核对正式通知。",
                    "The Crossref title indicates retraction or withdrawal. Verify the formal notice."), ""]
    if r["flags"]:
        lines += [T("**第三方线索**", "**Third-party reports**"), ""]
        for f in r["flags"]:
            notes = [word(f["review"]), *map(word, f["list_status"])]
            claim = cell(f["claim"])
            if len(claim) > 240 or len(claim.split()) > 25:
                claim = " ".join(claim.split()[:24])[:240].rstrip() + "…"
            lines += [f"- [{names[f['source']]}]({f['url']}) · " + " · ".join(notes),
                      "  - " + claim]
            if f["matched_by"] != "doi":
                how = (T("另一版本", "Related version") if f["matched_by"] == "related_doi"
                       else T("按题目匹配，须确认", "Title match, verify identity"))
                lines.append(f"  - {how} · {cell(f['flagged_title'])} " + doi_link(f["flagged_doi"]))
        lines.append("")
    if r["updates"] and r["flags"]:
        lines += [T("请核对通知正文和标记涉及的图表，二者可能无关。",
                    "Compare the notice with the flagged material. They may concern different issues."), ""]
    return lines


def report(p):
    s = p["summary"]
    names = {x["id"]: x["name"] for x in p["sources"]}
    inp = p["input"]
    title = T("标准输入", "Standard input") if inp["value"] == "-" else cell(inp["title"])
    if inp["type"] == "doi":
        title += " · " + doi_link(inp["value"])
    L = [T("# 参考文献探查报告", "# Reference screening report"), "",
         f"RefSweeper {p['version']} · {p['checked_at']} · {title}", "", T("## 探查结果", "## Findings"), ""]
    if not p["complete"]:
        L += [T("**探查不完整。部分数据获取失败，不能据此排除其他记录。**",
                "**Incomplete check. Unavailable data may conceal additional records.**"), ""]
    L += [w["message"] + "\n" for w in p["warnings"]]
    L += [T(f"共读取 **{s['total']}** 条文献。", f"**{s['total']}** references read."), "",
          T("| 结果 | 条数 | 原编号 |", "| Result | Count | Reference numbers |"), "|---|---:|---|"]
    for k in STATUSES:
        if not s[k]:
            continue
        nums = [str(r["index"]) for r in p["results"] if r["status"] == k]
        label = word(k)
        if k == "none" and not p["complete"]:
            label = T("已查范围内无记录，探查不完整", "No match in available sources, incomplete check")
        L.append(f"| {label} | {s[k]} | {', '.join(nums) or '—'} |")
    L.append("")
    if s["with_flag"]:
        L += [T(f"其中 **{s['with_flag']}** 条有第三方标记或公开讨论。多来源命中同一条文献只计一次。",
                f"**{s['with_flag']}** references have third-party reports. Each reference is counted once across sources."), ""]
    findings = [r for k in STATUSES[:3] for r in p["results"] if r["status"] == k]
    if findings:
        L += [T("## 逐条证据", "## Evidence by reference"), ""]
        for r in findings:
            L.extend(reference_detail(r, names))
    if s["with_flag"]:
        L += [T("**复核建议**", "**Follow-up**"), "",
              T("自动探查未独立复算数据或比对原图。请核对证据、作者回应和所引结论的关系。有具体疑点时，可参考 [NoFake](https://github.com/LagouSage/NoFake) 复核单篇论文。",
                "Screening does not independently reproduce calculations or compare images. Check the evidence, author responses and relevance to the cited claim. For a specific concern, consider the [NoFake](https://github.com/LagouSage/NoFake) single-paper workflow."), ""]
    L += [T("## 探查范围与缺口", "## Coverage and gaps"), ""]
    for r in p["results"]:
        if r["status"] == "unchecked":
            name = cell(r["title"] or r["citation"] or r["doi"]) or T("题录缺失", "Missing citation")
            L.append(f"- [{r['index']}] {name} · {word(r['reason'])}" + (" · " + doi_link(r["doi"]) if r["doi"] else ""))
    if s["unchecked"]:
        L.append("")
    others = [r for r in p["results"] if r["status"] == "none"]
    if others:
        L += [T("### 已查来源中未发现记录", "### No matches in sources checked"), ""]
        for r in others:
            title = cell(r["title"] or r["citation"])
            L.append(f"- [{r['index']}] {title} " + doi_link(r["doi"]))
        L.append("")
    auto = [r for r in p["results"] if r["doi_matched_by_title"]]
    if auto:
        L += [T(f"### 按题录匹配的 DOI，请人工确认（{len(auto)}）", f"### DOIs matched from citation text, please verify ({len(auto)})"), ""]
        L += [f"- [{r['index']}] {cell(r['citation'])[:120]} → {cell(r['title'])[:120]} https://doi.org/{r['doi']}" for r in auto] + [""]
    links = [f"[{r['index']}]({r['pubpeer_search_url']})" for r in p["results"] if r["pubpeer_search_url"]]
    if links:
        L += [T("### PubPeer 网页搜索（按条目编号，链接未自动查询）", "### PubPeer web searches by reference number (links only)"),
              "", " · ".join(links), ""]
    L += [T("### 数据来源", "### Sources"), ""]
    L.extend(source_table(p["sources"]))
    L += ["", T("**注意事项**", "**Important notes**"), "",
          T("- **标记不等于造假，但需要重视**。标记仅表示存在需要核实的异常，是否存在错误或学术不端，应由作者、期刊和所在机构认定。引用前应查阅标记内容和作者回应，并判断所引用的结论是否依赖相关图表或数据。",
            "- **A flag is not a finding of fraud, but it warrants attention.** It indicates only an anomaly requiring verification; whether an error or misconduct has occurred is for the authors, the journal and the institution concerned to determine. Before citing, review the flag and any response from the authors, and consider whether the conclusion being cited depends on the figure or data in question."),
          T("- 「未发现记录」仅限本次探查范围。脚本未查询以下来源：", "- Coverage is limited. Sources the script did not query: ") + T("，", ", ").join(p["not_queried"]),
          T("- 「未能探查」表示信息不足，须人工确认。",
            "- \"Could not be checked\" is not equivalent to passing the check; manual confirmation is required.")]
    return "\n".join(L)


def print_error(code, message, as_json):
    if as_json:
        print(json.dumps({"schema_version": SCHEMA, "tool": "refsweeper", "version": VERSION, "ok": False,
                          "error": {"code": code, "message": message}}, ensure_ascii=False, indent=1))
    else:
        print(f"RefSweeper · {message}", file=sys.stderr)


def save_report(text):
    """自动命名的报告不覆盖已有的探查结果。"""
    stem = T("探查报告", "report")
    number = 1
    while True:
        path = stem + (f"-{number}" if number > 1 else "") + ".md"
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(text + "\n")
            return path
        except FileExistsError:
            number += 1


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print_error("bad_usage", message, self.json_errors)
        sys.exit(2)


def main(argv=None):
    global LANG
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    ap.json_errors = "--format=json" in argv or any(argv[i:i+2] == ["--format", "json"] for i in range(len(argv)))
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--doi", help="retrieve the bibliography of a published paper by DOI or doi.org link / 按论文 DOI 或链接提取该文的参考文献")
    g.add_argument("--file", help="reference file, - for stdin / 参考文献文件，- 表示标准输入")
    ap.add_argument("--match-titles", action="store_true", help="look up references without a DOI in Crossref / 无 DOI 的条目按题录检索")
    ap.add_argument("--science-audit", action="store_true", help="send DOIs to scienceaudit.ai to search the last 30 days / 将 DOI 发送至 Science Audit 查询近 30 天的记录")
    ap.add_argument("--all", action="store_true", help="include all JSON entries and Markdown search links / 列出全部 JSON 条目和 Markdown 搜索链接")
    ap.add_argument("--format", choices=["json", "md"], default="md", help="Markdown by default / 默认 Markdown")
    ap.add_argument("--lang", choices=["en", "zh"], default="en", help="language of md reports and messages / 报告和提示信息的语言")
    policy = ap.add_mutually_exclusive_group()
    policy.add_argument("--refresh", action="store_true", default=True, help="refresh enabled lists (default) / 刷新已启用的名单（默认）")
    policy.add_argument("--use-cache", action="store_false", dest="refresh",
                        help="reuse lists less than 24 hours old, still query DOI services / 复用 24 小时内的名单，DOI 仍在线查询")
    ap.add_argument("-o", "--output", help="output path, - for stdout only / 指定文件，- 表示只打印")
    ap.add_argument("--version", action="version", version=VERSION)
    a = ap.parse_args(argv)
    LANG = a.lang
    try:
        if a.doi:
            m = DOI.search(urllib.parse.unquote(a.doi))
            if not m:
                raise Fail("invalid_doi", f"DOI 格式无效：{a.doi}", f"Not a DOI: {a.doi}")
            value = canon(m[0])
            (title, refs), warns, kind = from_crossref(value), [], "doi"
        else:
            kind, value, title = "file", a.file, os.path.basename(a.file) if a.file != "-" else "stdin"
            refs, warns = from_file(a.file)
        if not refs:
            raise Fail("no_references", "未读取到参考文献。Word、Markdown 和 LaTeX 文件仅识别标注了 DOI 的文献；请将参考文献整理为每行一条，通过 --file - 传入",
                       "No references found. In Word, Markdown and LaTeX files only references with a DOI are recognised; "
                       "put the references one per line and pass them with --file -")
        results, sources, w = check(refs, a.match_titles, a.refresh, a.science_audit)
        p = payload(kind, value, title, results, sources, warns + w, a.all)
        text = report(p) if a.format == "md" else json.dumps(p, ensure_ascii=False, indent=1)
        if a.output and a.output != "-":
            try:
                with open(a.output, "w", encoding="utf-8") as f:
                    f.write(text + "\n")
            except OSError as e:
                raise Fail("cannot_write_output", f"无法写入文件：{e}", f"Cannot write: {e}")
            brief = {k: p[k] for k in ("schema_version", "tool", "version", "ok", "complete", "summary")}
            text = a.output if a.format == "md" else json.dumps({**brief, "output": a.output}, ensure_ascii=False, indent=1)
        elif not a.output and a.format == "md":
            try:
                path = save_report(text)
                print(T("报告已保存至 ", "Report saved to ") + path, file=sys.stderr)
            except OSError as e:
                print(text)
                raise Fail("cannot_write_output", f"无法保存报告：{e}", f"Cannot save report: {e}")
        print(text)
        return 0 if p["complete"] else 3
    except Fail as e:
        print_error(e.code, str(e), a.format == "json")
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
