"""make_auto.py が build.py から自動で作ったファイル（直接直さない）"""
import re
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
NAMES = {
 "音霊魂子": [
  [
   "音霊魂子"
  ],
  [
   "音霊魂子",
   "魂子",
   "たまこ"
  ]
 ],
 "石狩あかり": [
  [
   "石狩あかり"
  ],
  [
   "石狩あかり"
  ]
 ],
 "山黒音玄": [
  [
   "山黒音玄"
  ],
  [
   "山黒音玄",
   "音玄",
   "ねくろ"
  ]
 ],
 "栗駒こまる": [
  [
   "栗駒こまる"
  ],
  [
   "栗駒こまる"
  ]
 ],
 "千代浦蝶美": [
  [
   "千代浦蝶美"
  ],
  [
   "千代浦蝶美",
   "蝶美",
   "ちよみ"
  ]
 ],
 "我部りえる": [
  [
   "我部りえる"
  ],
  [
   "我部りえる",
   "りえる"
  ]
 ],
 "エトラ": [
  [
   "エトラ"
  ],
  [
   "エトラ",
   "étra"
  ]
 ],
 "春雨麗女": [
  [
   "春雨麗女"
  ],
  [
   "春雨麗女",
   "麗女",
   "うらめ"
  ]
 ],
 "ぷわぷわぽぷら": [
  [
   "ぷわぷわぽぷら"
  ],
  [
   "ぷわぷわぽぷら",
   "ぽぷら"
  ]
 ],
 "萌実": [
  [
   "萌実"
  ],
  [
   "萌実",
   "もえみ"
  ]
 ],
 "月赴ゐぶき": [
  [
   "月赴ゐぶき"
  ],
  [
   "月赴ゐぶき",
   "ゐぶき"
  ]
 ],
 "うる虎がーる": [
  [
   "うる虎がーる"
  ],
  [
   "うる虎がーる",
   "うる虎",
   "うるとら"
  ]
 ],
 "八十科むじな": [
  [
   "八十科むじな"
  ],
  [
   "八十科むじな",
   "むじな"
  ]
 ],
 "水菜月夏希": [
  [
   "水菜月夏希"
  ],
  [
   "水菜月夏希"
  ]
 ],
 "大代真白": [
  [
   "大代真白"
  ],
  [
   "大代真白",
   "真白"
  ]
 ]
}


def detect_in(text, chans, idx_by_handle, idx_by_id):
    found = set()
    nohash = re.sub(r"#\S+", " ", text)
    low = text.lower()
    for h, i in idx_by_handle.items():
        if re.search(re.escape(h) + r"(?![\w.])", low):
            found.add(i)
    for m in re.findall(r"youtube\.com/channel/(UC[\w-]{22})", text):
        if m in idx_by_id:
            found.add(idx_by_id[m])
    for i, c in enumerate(chans):
        if c["kind"] == "member" and any(n in nohash for n in NAMES[c["name"]][0]):
            found.add(i)
    return found


def cast_section(lines):
    """「出演」見出しの下の行だけを取り出す（無ければ None）。"""
    for k, l in enumerate(lines):
        if "出演" in l and len(l) < 30:
            out = []
            for m in lines[k + 1:]:
                if m.startswith("#") or "公式" in m or m.startswith("◇") or m.startswith("＿") or m.startswith("■"):
                    break
                out.append(m)
            return "\n".join(out)
    return None


def detect(v, chans, idx_by_handle, idx_by_id, bp_lines):
    lines = [l for l in v["desc"].splitlines() if l.strip() and l.strip() not in bp_lines]
    body = "\n".join(lines)
    found = detect_in(body, chans, idx_by_handle, idx_by_id)
    if sum(1 for i in found if chans[i]["kind"] == "member") >= 8:
        # 全メンバーのチャンネル紹介が並んでいるだけの概要欄は、出演欄かタイトルだけで判定する
        sec = cast_section(lines)
        found = detect_in(sec, chans, idx_by_handle, idx_by_id) if sec else set()
    title = v["title"]
    # コラボ先の動画では、愛称（真白・ぽぷら等）は一般語と紛れやすいのでフルネームだけで判定する
    k = 0 if v.get("collab") else 1
    for i, c in enumerate(chans):
        if c["kind"] == "member" and any(n in title for n in NAMES[c["name"]][k]):
            found.add(i)
    return found, body.strip()


def rule_members(v, rules):
    """その動画に、期間のルールで足すメンバー名の集合。"""
    day = datetime.fromisoformat(v["date"].replace("Z", "+00:00")).astimezone(JST).strftime("%Y-%m-%d")
    out = set()
    for r in rules:
        if v["ch"] == r["ch"] and r["from"] <= day <= r["until"] and v["id"] not in r.get("except", {}):
            out |= set(r["add"])
    return out
