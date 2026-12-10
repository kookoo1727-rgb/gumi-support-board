"""지원사업 공고 수집기 — 기업마당(중소벤처기업부) API -> data.json
환경변수: API_KEY(필수), API_URL(필수 확인), KEY_PARAM(기본 serviceKey)
공고 원문 필드는 변경하지 않고 'raw'에 그대로 저장합니다(출처표시+변경금지).
지역/마감일 등 파생값은 raw와 분리해 둡니다."""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
# 응답 필드명은 공식 명세로 확인 필요 -> 후보를 순서대로 찾는다
FIELDS = {
    "id":     ["pblancId", "pblancSn", "id"],
    "title":  ["pblancNm", "title"],
    "url":    ["pblancUrl", "url", "link"],
    "agency": ["jrsdInsttNm", "소관명", "pblancJrsdInsttNm"],
    "runner": ["excInsttNm", "수행기관명", "bsnsExcInsttNm"],
    "field":  ["pldirSportRealmLclasCodeNm", "분야", "searchLclasNm"],
    "target": ["trgetNm", "지원대상"],
    "period": ["reqstBeginEndDe", "신청기간"],
    "summary":["bsnsSumryCn", "사업개요내용"],
}

def pick(item, keys):
    for k in keys:
        if item.get(k):
            return str(item[k]).strip()
    return ""

def find_items(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for v in data.values():
            r = find_items(v)
            if r and isinstance(r[0], dict):
                return r
    return []

def parse_end(period):
    ds = re.findall(r"(\d{4})[-.]?(\d{2})[-.]?(\d{2})", period)
    return "-".join(ds[-1]) if ds else ""

SIDO = ["서울","부산","대구","인천","광주","대전","울산","세종","경기","강원","충북","충남","전북","전남","경남","제주","충청","전라","경상남도","강원특별자치도","제주특별자치도","전북특별자치도"]

def region(title, agency, target):
    """구미 > 경북 > 전국 > 타지역(다른 시도 공고). 수행기관명은 판단에 쓰지 않는다."""
    blob = " ".join([title, agency, target])
    if "구미" in blob: return "구미"
    m = re.match(r"\s*\[([^\]]+)\]", title)
    tag = m.group(1) if m else ""
    if re.search(r"경북|경상북도", tag) or re.search(r"경북|경상북도", agency): return "경북"
    if tag and any(tag.startswith(x) for x in SIDO): return "타지역"
    if any(agency.startswith(x) for x in SIDO) and "경북" not in agency: return "타지역"
    if re.search(r"경북|경상북도", title + " " + target): return "경북"
    return "전국"

def normalize(item):
    raw = {k: pick(item, v) for k, v in FIELDS.items()}
    return {"raw": raw, "region": region(raw["title"], raw["agency"], raw["target"]),
            "end": parse_end(raw["period"])}

def fetch(url, key, key_param, pages=10, per=100):
    out = []
    for p in range(1, pages + 1):
        params = {key_param: key, "dataType": "json", "pageNo": p, "numOfRows": per}
        # 명세와 다르면 EXTRA_PARAMS="resultType=json&numOfRows=50" 처럼 덮어쓰기
        params.update(urllib.parse.parse_qsl(os.environ.get("EXTRA_PARAMS", "")))
        q = urllib.parse.urlencode(params)
        items = None
        for attempt in range(1, 5):  # 일시적 네트워크 오류는 최대 4번 재시도
            try:
                with urllib.request.urlopen(f"{url}?{q}", timeout=60) as r:
                    items = find_items(json.load(r))
                break
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")[:300]  # 인증키는 포함되지 않음
                if e.code < 500 or attempt == 4:
                    sys.exit(f"API 오류 HTTP {e.code}: {body}")
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                if attempt == 4:
                    sys.exit(f"네트워크 오류(4회 시도 후 포기): {e}")
            time.sleep(5 * attempt)
        out += items
        if len(items) < per: break
    return out

def main():
    key, url = os.environ.get("API_KEY"), os.environ.get("API_URL")
    if not key or not url:
        sys.exit("API_KEY와 API_URL 환경변수를 설정하세요 (README 참고).")
    got = fetch(url, key, os.environ.get("KEY_PARAM", "serviceKey"))
    if not got:
        sys.exit("응답에서 공고 목록을 찾지 못했습니다. API_URL·인증키·응답 형식을 확인하세요.")
    print("첫 공고의 응답 필드:", list(got[0].keys()))  # FIELDS 후보 확인용 (값은 출력 안 함)
    items = [normalize(i) for i in got]
    if not items[0]["raw"]["title"]:
        print("경고: 공고명을 못 읽었습니다. 위 필드명을 보고 FIELDS를 고치세요.")
    seen, uniq = set(), []
    for it in items:
        k = it["raw"]["id"] or it["raw"]["url"] or it["raw"]["title"]
        if k and k not in seen:
            seen.add(k); uniq.append(it)
    json.dump({"fetched_at": datetime.now(KST).isoformat(timespec="minutes"),
               "source": "중소벤처기업부 기업마당 · 공공데이터포털", "items": uniq},
              open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(uniq)}건 저장")

if __name__ == "__main__":
    main()
