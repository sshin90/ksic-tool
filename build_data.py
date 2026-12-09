# -*- coding: utf-8 -*-
"""
국세청 업종코드(6자리) - 한국표준산업분류(KSIC 11차, 5자리) 연계표를
툴에서 쓰는 데이터(JSON / JS / CSV)로 변환한다.

원본: reference/국세청업종코드-표준산업분류-연계표(11차).xlsx
      (중소벤처24 공지 709 첨부, 홈택스 '업종조회' 배포본과 동일 계열)

사용: python build_data.py
"""
import csv
import json
import pathlib

import openpyxl

BASE = pathlib.Path(__file__).resolve().parent
SRC = BASE / "reference" / "국세청업종코드-표준산업분류-연계표(11차).xlsx"
OUT = BASE / "data"


def clean(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).replace("\n", " ").strip()


def load_rows():
    wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = []
    for row in ws.iter_rows(min_row=6, values_only=True):
        if not row or len(row) < 23:
            continue
        nts = clean(row[2])
        ksic = clean(row[13])
        if not nts and not ksic:
            continue
        # 원본 연계표는 부분 대응인 KSIC 코드 뒤에 '+'를 붙인다 (예: 73902+)
        partial = ksic.endswith("+")
        ksic = ksic.rstrip("+")
        rows.append(
            {
                "nts": nts,                     # 국세청 업종코드 6자리
                "item": clean(row[11]),         # 국세청 세세분류명 (= 사업자등록증 '업종')
                "dae": clean(row[4]),           # 국세청 대분류
                "jung": clean(row[6]),          # 국세청 중분류
                "so": clean(row[8]),            # 국세청 소분류
                "se": clean(row[10]),           # 국세청 세분류
                "ksic": ksic,                   # 표준산업분류 세세분류 5자리
                "partial": partial,             # KSIC와 부분 대응(원본 '+' 표기)
                "k_dae": clean(row[14]),
                "k_jung": clean(row[17]),
                "k_so": clean(row[19]),
                "k_se": clean(row[21]),
                "k_item": clean(row[22]),       # KSIC 세세분류명
                "desc": clean(row[25]) if len(row) > 25 else "",
            }
        )
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    rows = load_rows()
    rows.sort(key=lambda r: (r["nts"] or "999999", r["ksic"] or ""))

    (OUT / "nts_ksic.json").write_text(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    (OUT / "nts_ksic.js").write_text(
        "window.NTS_KSIC="
        + json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
        + ";",
        encoding="utf-8",
    )

    with (OUT / "nts_ksic.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["국세청업종코드", "업종(사업자등록증)", "국세청대분류", "국세청중분류",
             "KSIC코드", "KSIC대분류", "KSIC중분류", "KSIC소분류", "KSIC세세분류", "비고"]
        )
        for r in rows:
            w.writerow(
                [r["nts"], r["item"], r["dae"], r["jung"],
                 r["ksic"] + ("+" if r["partial"] else ""),
                 r["k_dae"], r["k_jung"], r["k_so"], r["k_item"], r["desc"]]
            )

    nts = {r["nts"] for r in rows if r["nts"]}
    ksic = {r["ksic"] for r in rows if r["ksic"]}
    print(f"rows={len(rows)}  unique NTS={len(nts)}  unique KSIC={len(ksic)}")


if __name__ == "__main__":
    main()
