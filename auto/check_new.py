#!/usr/bin/env python3
"""新着動画の自動チェック（GitHub Actions で動く。追加の部品は不要）

  python3 auto/check_new.py          # 新着を new.json に足す（約3時間ごと）
  python3 auto/check_new.py monthly  # 上に加えて、新着を index.json・desc/ に移し、全動画の再生数を取り直す（月1回）

APIキーは環境変数 YOUTUBE_API_KEY から読む。画面には出さない。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from cast_detect import JST, detect, rule_members  # noqa: E402
import re  # noqa: E402

API = "https://www.googleapis.com/youtube/v3/"
KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
DAY = 86400
TYPES = {"video": 0, "short": 1, "live": 2, "members": 3}
calls = 0


def call(endpoint, **params):
    global calls
    url = API + endpoint + "?" + urllib.parse.urlencode({**params, "key": KEY})
    for n in range(4):
        calls += 1
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None  # プレイリストが無い（例：ショートが無いチャンネル）
            if e.code >= 500 and n < 3:
                time.sleep(3 * (n + 1))
                continue
            try:
                reason = json.load(e)["error"]["errors"][0]["reason"]
            except Exception:
                reason = ""
            raise SystemExit(f"YouTube API エラー {e.code} {reason}（{endpoint}）")
        except (urllib.error.URLError, TimeoutError):
            if n == 3:
                raise SystemExit(f"YouTube に接続できませんでした（{endpoint}）")
            time.sleep(3 * (n + 1))


def ts_of(s):
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def dur_of(s):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    d, h, mi, se = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0)
    return d * DAY + h * 3600 + mi * 60 + se


def recent(pid, since):
    """プレイリストから since より後に公開された動画 {ID: 公開時刻}"""
    out, token = {}, None
    while True:
        res = call("playlistItems", part="contentDetails", playlistId=pid, maxResults=50, **({"pageToken": token} if token else {}))
        if res is None:
            return out
        got = {it["contentDetails"]["videoId"]: ts_of(it["contentDetails"]["videoPublishedAt"])
               for it in res.get("items", []) if it["contentDetails"].get("videoPublishedAt")}
        fresh = {k: t for k, t in got.items() if t >= since}
        out.update(fresh)
        token = res.get("nextPageToken")
        if not token or not fresh:
            return out


def batches(ids, part):
    ids = list(ids)
    groups = [ids[i:i + 50] for i in range(0, len(ids), 50)]
    out = {}
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(lambda g: call("videos", part=part, id=",".join(g)), groups):
            out.update({it["id"]: it for it in (res or {}).get("items", [])})
    return out


def counts(it):
    st = it.get("statistics", {})
    return [int(st[k]) if k in st else None for k in ("viewCount", "likeCount", "commentCount")]


def load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def dump(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def check(now):
    cfg = json.loads((HERE / "settings.json").read_text(encoding="utf-8"))
    index = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    chans = cfg["channels"]
    if [c["id"] for c in chans] != [c["id"] for c in index["channels"]]:
        raise SystemExit("auto/settings.json と index.json のチャンネルの並びが違います")
    base = {r[0]: r for r in index["videos"]}
    old = load(ROOT / "new.json", {"videos": []})
    state = load(HERE / "state.json", {"checked": {}})
    updated = datetime.strptime(index["updated"], "%Y-%m-%d %H:%M").replace(tzinfo=JST).timestamp()
    since = int(updated) - 14 * DAY  # 前回の整理より少し前から見て、取りこぼしを防ぐ
    checked = {k: t for k, t in state["checked"].items() if t >= since}

    # いま持っている新着（ID → 種類・見つけた時刻）
    items = {r[0]: {"type": r[4], "add": r[9]} for r in old["videos"]}
    # 予約枠のまま取り込んだ動画は、時間や長さを取り直す
    for r in index["videos"]:
        if r[5] == 0 and r[3] > now - 60 * DAY:
            items.setdefault(r[0], {"type": r[4], "add": 0})

    jobs = []
    for c in chans:
        s = c["id"][2:]
        if c["kind"] == "collab":
            jobs.append((c, "collab", "UU" + s))
        else:
            jobs += [(c, k, p + s) for p, k in (("UULF", "video"), ("UUSH", "short"), ("UULV", "live"), ("UUMO", "members"), ("UU", "any"))]
    found = {}
    with ThreadPoolExecutor(6) as ex:
        for (c, kind, _), got in zip(jobs, ex.map(lambda j: recent(j[2], since), jobs)):
            for vid, t in got.items():
                if vid not in base and vid not in items and vid not in checked:
                    found.setdefault(vid, (kind, t))  # 種類別のリストを先に見るので、先に入ったほうを使う
    det = batches([*items, *found], "snippet,contentDetails,liveStreamingDetails,statistics")

    by_id = {c["id"]: i for i, c in enumerate(chans)}
    by_handle = {c["handle"].lower(): i for i, c in enumerate(chans) if c.get("handle")}
    by_name = {c["name"]: i for i, c in enumerate(chans)}
    bp = {k: set(v) for k, v in cfg["boilerplate"].items()}
    rows, descs, stats, shorts = [], {}, {}, {}
    for vid in [*items, *found]:
        it = det.get(vid)
        if not it or it["snippet"]["channelId"] not in by_id:
            continue  # 消えた・非公開になった動画は載せない
        sn, live = it["snippet"], it.get("liveStreamingDetails") or {}
        ci = by_id[sn["channelId"]]
        ext = chans[ci]["kind"] == "collab"
        date = live.get("actualStartTime") or live.get("scheduledStartTime") or sn["publishedAt"]
        v = {"id": vid, "ch": sn["channelId"], "title": sn["title"], "desc": sn.get("description", ""), "date": date, "collab": ext}
        ts, dur = ts_of(date), dur_of(it.get("contentDetails", {}).get("duration"))
        waiting = sn.get("liveBroadcastContent") == "upcoming"
        if waiting and ts > now + 14 * DAY:
            continue  # ずっと先の日付の待機所（フリーチャットなど）
        mem, desc = detect(v, chans, by_handle, by_id, bp.get(sn["channelId"], set()))
        mem |= {by_name[n] for n in rule_members(v, cfg["rules"])}
        mem.discard(ci)
        guests = sorted(i for i in mem if chans[i]["kind"] == "collab")
        mem = sorted(i for i in mem if chans[i]["kind"] == "member")
        if vid in base:
            mem, guests = base[vid][6], base[vid][8]
        elif ext and not mem:
            if vid in found and not waiting:
                checked[vid] = found[vid][1]
            continue
        if vid in items:
            typ, add = items[vid]["type"], items[vid]["add"]
        else:
            kind, add = found[vid][0], now if old["videos"] else min(now, ts)  # 最初の1回は公開日時を基準にする
            if kind in ("collab", "any"):
                kind = "live" if live else "video"
                if not live and dur <= 180:
                    if ci not in shorts:
                        shorts[ci] = recent("UUSH" + sn["channelId"][2:], since)
                    kind = "short" if vid in shorts[ci] else "video"
            typ = TYPES[kind]
        rows.append([vid, ci, sn["title"], ts, typ, dur, mem, 0, guests, add, 1 if waiting else 0])
        descs[vid], stats[vid] = desc, counts(it)
    rows.sort(key=lambda r: (r[3], r[0]))
    added = [r for r in rows if r[0] in found]
    data = {"at": datetime.fromtimestamp(now, JST).strftime("%Y-%m-%d %H:%M"), "videos": rows, "desc": descs, "s": stats}
    print(f"新しく見つけた動画 {len(added)} 本 ／ 新着の合計 {len(rows)} 本")
    for r in added[-40:]:
        print(" ", datetime.fromtimestamp(r[3], JST).strftime("%m/%d %H:%M"), chans[r[1]]["name"], r[2][:50])
    return index, data, {"checked": checked}


def monthly(index, data, now):
    """落ち着いた新着（3日以上前で長さが決まったもの）を本体に移し、全動画の再生数を取り直す"""
    base = {r[0]: r for r in index["videos"]}
    move = [r for r in data["videos"] if r[5] and r[3] < now - 3 * DAY]
    months = {}
    for r in move:
        base[r[0]] = r[:9]
        months.setdefault(datetime.fromtimestamp(r[3], timezone.utc).strftime("%Y%m"), {})[r[0]] = data["desc"].pop(r[0])
        data["s"].pop(r[0])
    gone = {r[0] for r in move}
    data["videos"] = [r for r in data["videos"] if r[0] not in gone]
    index["videos"] = sorted(base.values(), key=lambda r: r[3])
    index["updated"] = data["at"]
    st = {k: counts(it) for k, it in batches(base, "statistics").items()}
    if len(st) < len(base) * 0.9:
        raise SystemExit("再生数があまり取れなかったので、今回は保存しません")
    for m, d in months.items():
        p = ROOT / "desc" / f"{m}.json"
        dump(p, {**load(p, {}), **d})
    dump(ROOT / "index.json", index)
    dump(ROOT / "stats.json", {"at": data["at"][:10], "s": st})
    print(f"本体へ移した動画 {len(move)} 本 ／ 再生数 {len(st)} 本")


def main():
    if not KEY:
        raise SystemExit("YOUTUBE_API_KEY が登録されていません（Settings → Secrets and variables → Actions）")
    now = int(time.time())
    index, data, state = check(now)
    if "monthly" in sys.argv[1:]:
        monthly(index, data, now)
    dump(ROOT / "new.json", data)
    dump(HERE / "state.json", state)
    print("APIの使用量 約", calls, "単位（1日の上限 10,000）")


if __name__ == "__main__":
    main()
