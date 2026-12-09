# -*- coding: utf-8 -*-
"""
업종코드 ↔ 산업분류코드 변환기 (CLI)

  python convert.py "컴퓨터프로그래밍"          # 업종명 → 코드
  python convert.py --code 621000               # 국세청 업종코드 → KSIC
  python convert.py --ksic 62010                # KSIC → 국세청 업종코드
  python convert.py --csv 업체목록.csv --col 업종 --out 변환결과.csv
"""
import argparse
import csv
import json
import pathlib
import sys

DATA = pathlib.Path(__file__).resolve().parent / "data" / "nts_ksic.json"
ROWS = json.loads(DATA.read_text(encoding="utf-8"))


def norm(s):
    """공백·대소문자 무시 비교용 (사업자등록증 업종명은 띄어쓰기가 제각각)"""
    return "".join((s or "").lower().split())


def hay(r):
    return norm(" ".join(
        [r["item"], r["k_item"], r["jung"], r["k_jung"], r["so"], r["k_so"],
         r["se"], r["k_se"], r["dae"], r["k_dae"], r.get("desc", "")]
    ))


def fmt(r):
    mark = " (부분 대응)" if r.get("partial") else ""
    nts = r["nts"] or "(대응 코드 없음)"
    item = r["item"] or "(해당 국세청 업종명 없음)"
    ksic = r["ksic"] or "(대응 코드 없음)"
    k_item = r["k_item"] or "(해당 표준산업분류명 없음)"
    cat = f'  [{r["k_dae"]} > {r["k_jung"]}]' if r["k_dae"] else ""
    desc = f'\n      비고: {r["desc"]}' if r.get("desc") else ""
    return (f'{nts}  {item}\n'
            f'      → KSIC {ksic}{mark}  {k_item}{cat}{desc}')


def by_code(code):
    code = code.strip()
    return [r for r in ROWS if r["nts"] and r["nts"].startswith(code)]


def by_ksic(code):
    code = code.strip()
    return [r for r in ROWS if r["ksic"] and r["ksic"].startswith(code)]


def by_name(name):
    tks = [norm(x) for x in (name or "").strip().split() if norm(x)]
    if not tks:
        return []
    exact = [
        r for r in ROWS
        if all(norm(r["item"]) == t or norm(r["k_item"]) == t or r["nts"] == t or r["ksic"] == t for t in tks)
    ]
    part = [r for r in ROWS if all(t in hay(r) for t in tks)]
    out, seen = [], set()
    for r in exact + part:
        k = (r["nts"], r["ksic"])
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def lcs_ratio(t, b):
    """최장 공통 부분문자열 길이 / 검색어 길이 (앞이 비슷해도 뒤가 다르면 낮게)"""
    if not t:
        return 0.0
    best = 0
    prev = [0] * (len(b) + 1)
    for i in range(1, len(t) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if t[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best / len(t)


def dice(a, b):
    if a == b:
        return 1.0
    if len(a) < 2 or len(b) < 2:
        return 0.0
    A = {a[i:i + 2] for i in range(len(a) - 1)}
    B = {b[i:i + 2] for i in range(len(b) - 1)}
    hit = len(A & B)
    return 2 * hit / (len(A) + len(B))


def coverage(t, b):
    """검색어의 두 글자 조합이 업종명에 얼마나 들어 있는지"""
    if len(t) < 2:
        return 1.0 if t in b else 0.0
    T = {t[i:i + 2] for i in range(len(t) - 1)}
    B = {b[i:i + 2] for i in range(len(b) - 1)}
    return len(T & B) / len(T)


def score(r, t):
    it, kit = norm(r["item"]), norm(r["k_item"])
    if it == t or kit == t:
        return 1.2
    s = (max(coverage(t, it), coverage(t, kit)) * 0.55 +
         max(dice(t, it), dice(t, kit)) * 0.25 +
         max(lcs_ratio(t, it), lcs_ratio(t, kit)) * 0.2)
    if t in it or t in kit:
        s += 0.25
    if len(t) >= 2 and (it.startswith(t[:2]) or kit.startswith(t[:2])):
        s += 0.1
    return s


def is_sure(r, t):
    if not t:
        return False
    it, kit = norm(r["item"]), norm(r["k_item"])
    if it == t or kit == t:
        return True
    if len(t) >= 3 and ((it and t in it) or (kit and t in kit)):
        return True
    if (it and len(it) >= 3 and it in t) or (kit and len(kit) >= 3 and kit in t):
        return True
    return False


def batch_match(raw):
    s = (raw or "").strip()
    if not s:
        return None, "X", 0
    if s.isdigit():
        exact = [r for r in ROWS if r["nts"] == s or r["ksic"] == s]
        hits = exact or [r for r in ROWS if (r["nts"] and r["nts"].startswith(s)) or (r["ksic"] and r["ksic"].startswith(s))]
        if not hits:
            return None, "X", 0
        return hits[0], ("O" if exact else "후보"), len(hits)
    t = norm(s)
    scored = [(score(r, t), abs(len(norm(r["item"])) - len(t)), r) for r in ROWS]
    scored = [x for x in scored if x[0] >= 0.25]
    scored.sort(key=lambda x: (-x[0], x[1]))
    if not scored:
        return None, "X", 0
    top_s, _, top_r = scored[0]
    multi = sum(1 for sc, _, rr in scored if abs(sc - top_s) < 1e-6 or is_sure(rr, t))
    return top_r, ("O" if is_sure(top_r, t) else "후보"), multi


def candidates(name, limit=5):
    t = norm(name)
    if not t:
        return []
    scored = [(score(r, t), abs(len(norm(r["item"])) - len(t)), r) for r in ROWS]
    scored = [x for x in scored if x[0] >= 0.25]
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [x[2] for x in scored[:limit]]


def main():
    ap = argparse.ArgumentParser(description="국세청 업종코드 ↔ KSIC(11차) 변환")
    ap.add_argument("name", nargs="?", help="업종명 키워드")
    ap.add_argument("--code", help="국세청 업종코드 6자리(접두어 허용)")
    ap.add_argument("--ksic", help="KSIC 5자리(접두어 허용)")
    ap.add_argument("--csv", help="입력 CSV 경로")
    ap.add_argument("--col", help="CSV에서 업종명이 있는 열 이름 또는 0부터 시작하는 인덱스")
    ap.add_argument("--out", default="변환결과.csv", help="출력 CSV 경로")
    ap.add_argument("--limit", type=int, default=30, help="화면 출력 최대 건수")
    a = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if a.csv:
        if a.col is None:
            ap.error("--csv 사용 시 --col 로 업종명 열을 지정하세요")
        with open(a.csv, encoding="utf-8-sig") as src_f:
            rows = list(csv.DictReader(src_f))
        idx = None if not a.col.isdigit() else int(a.col)
        key = a.col if idx is None else None
        with open(a.out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["입력", "업종코드", "업종명", "KSIC", "표준산업분류명", "부분대응", "비고", "매칭", "동일·유사건수"])
            for row in rows:
                raw = row[key] if key is not None else list(row.values())[idx]
                m, conf, multi = batch_match(raw or "")
                if not m:
                    w.writerow([raw, "", "(미매칭)", "", "", "", "", "X", "0"])
                    continue
                part_label = "부분(+)" if m.get("partial") else ""
                multi_label = f"{multi}건" if multi > 1 else "1건"
                w.writerow([raw, m["nts"], m["item"], m["ksic"], m["k_item"], part_label, m.get("desc", ""), conf, multi_label])
        print(f"{len(rows)}행 처리 → {a.out}")
        return

    if a.code:
        hits = by_code(a.code)
    elif a.ksic:
        hits = by_ksic(a.ksic)
    elif a.name:
        hits = by_name(a.name)
    else:
        ap.print_help()
        return

    if not hits:
        print("정확히 일치하는 항목이 없습니다.")
        if a.name:
            cands = candidates(a.name)
            if cands:
                print("\n혹시 이 업종인가요? (원문 확인 후 사용하세요)\n")
                for r in cands:
                    print(fmt(r))
                    print()
        sys.exit(1)

    print(f"{len(hits)}건\n")
    for r in hits[:a.limit]:
        print(fmt(r))
        print()
    if len(hits) > a.limit:
        print(f"... 외 {len(hits) - a.limit}건 (--limit 로 조정)")


if __name__ == "__main__":
    main()
