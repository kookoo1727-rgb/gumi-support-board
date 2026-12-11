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

# 지원대상(기업 규모) 구분 — 원문 target은 그대로 두고, 화면 필터용 묶음을 파생값으로 만든다
SIZE_GROUPS = ("소상공인", "중소기업", "창업벤처", "기타")  # 화면 필터 순서와 같게(변경 시 index.html도 함께)

def size_groups(target, title):
    """원문 지원대상(target) -> 필터용 구분 목록.
    기업마당은 공고마다 지원대상을 한 값으로 주므로(예: 중소기업), 제목에 '소상공인'이
    함께 적힌 공고는 소상공인도 해당으로 본다(예: '중소기업ㆍ소상공인 포장재 지원사업').
    target이 '중소기업,소상공인'처럼 여러 값이어도 모두 살린다."""
    t = (target or "").replace(" ", "")
    groups = []
    if "소상공인" in t or "소공인" in t:  # 소공인(10인 미만 제조업)도 소상공인 범위
        groups.append("소상공인")
    if "중소기업" in t or "제조업" in t:
        groups.append("중소기업")
    if "창업" in t or "벤처" in t:
        groups.append("창업벤처")
    if t and not groups:
        groups.append("기타")  # 사회적기업·마을기업·장애인기업·여성기업 등
    if "소상공인" in (title or "").replace(" ", "") and "소상공인" not in groups:
        groups.append("소상공인")
    return groups or ["기타"]  # 지원대상 값이 없는 경우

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
            "end": parse_end(raw["period"]),
            "size": size_groups(raw["target"], raw["title"])}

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

def item_key(it):
    r = it["raw"]
    return r["id"] or r["url"] or r["title"]

def load_old():
    try:
        d = json.load(open("data.json", encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return None if d.get("sample") else d  # 예시 데이터면 알림 대상 없음

def write_digest(old, items, today):
    """이전 수집에 없던 구미·경북 공고를 new_items.md로 남긴다(알림 메일 본문)."""
    if os.path.exists("new_items.md"):
        os.remove("new_items.md")
    if old is None:
        return 0
    seen = {item_key(i) for i in old["items"]}
    fresh = [i for i in items if item_key(i) not in seen]
    local = [i for i in fresh if i["region"] in ("구미", "경북")]
    test = os.environ.get("FORCE_NOTIFY") == "1"  # 시험 발송: 새 공고가 없어도 최근 3건으로 메일 작성
    if test and not local:
        local = [i for i in items if i["region"] in ("구미", "경북")][:3]
    if not local:
        return 0
    n_nat = sum(1 for i in fresh if i["region"] == "전국")
    head = "(시험 발송) 구미·경북 공고 샘플" if test and not fresh else "새로 올라온 구미·경북 공고"
    lines = [f"@kookoo1727-rgb {head} {len(local)}건 ({today})", ""]
    for i in local[:30]:
        r = i["raw"]
        who = "·".join(i.get("size") or [])
        lines.append(f"- **[{i['region']}] {r['title']}** — {r['agency'] or r['runner']}, {r['period']}"
                     + (f" · 대상 {who}" if who else "") + f"\n  {r['url']}")
    if len(local) > 30:
        lines.append(f"- … 외 {len(local) - 30}건")
    if n_nat:
        lines += ["", f"전국 단위 새 공고도 {n_nat}건 있습니다. 공고판에서 확인하세요."]
    lines += ["", "출처: 중소벤처기업부 기업마당(공공데이터포털). 신청 전 공고 원문을 확인하세요."]
    open("new_items.md", "w", encoding="utf-8").write("\n".join(lines))
    return len(local)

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
        k = item_key(it)
        if k and k not in seen:
            seen.add(k); uniq.append(it)
    now = datetime.now(KST)
    n_new = write_digest(load_old(), uniq, now.strftime("%Y-%m-%d"))
    print(f"새 구미·경북 공고 {n_new}건")
    json.dump({"fetched_at": datetime.now(KST).isoformat(timespec="minutes"),
               "source": "중소벤처기업부 기업마당 · 공공데이터포털", "items": uniq},
              open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(uniq)}건 저장")

if __name__ == "__main__":
    main()
