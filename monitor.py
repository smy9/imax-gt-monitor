#!/usr/bin/env python3
"""
东莞万达影城（华南MALL-IMAXGT激光店）多影片 IMAX GT 放票监控脚本
支持在 config.json 中同时配置多部电影（也可通过环境变量 MOVIE_NAMES 临时覆盖），
默认仅监控周末及中国法定节假日（自动排除调休上班日），通过 Bark 推送通知。
零第三方依赖，仅使用 Python 标准库。
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

CONFIG_FILE = Path(os.environ.get("CONFIG_FILE", "config.json"))
STATE_FILE = Path(os.environ.get("STATE_FILE", "state.json"))

MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"
)

# 2027 年中国法定节假日安排（国办发明电〔2026〕10号）
HOLIDAYS: dict[str, str] = {
    # 元旦
    "2027-01-01": "元旦",
    "2027-01-02": "元旦",
    "2027-01-03": "元旦",
    # 春节
    "2027-02-05": "春节",
    "2027-02-06": "春节",
    "2027-02-07": "春节",
    "2027-02-08": "春节",
    "2027-02-09": "春节",
    "2027-02-10": "春节",
    "2027-02-11": "春节",
    "2027-02-12": "春节",
    "2027-02-13": "春节",
    # 清明节
    "2027-04-03": "清明节",
    "2027-04-04": "清明节",
    "2027-04-05": "清明节",
    # 劳动节
    "2027-05-01": "劳动节",
    "2027-05-02": "劳动节",
    "2027-05-03": "劳动节",
    "2027-05-04": "劳动节",
    "2027-05-05": "劳动节",
    # 端午节
    "2027-06-09": "端午节",
    # 中秋节
    "2027-09-15": "中秋节",
    # 国庆节
    "2027-10-01": "国庆节",
    "2027-10-02": "国庆节",
    "2027-10-03": "国庆节",
    "2027-10-04": "国庆节",
    "2027-10-05": "国庆节",
    "2027-10-06": "国庆节",
    "2027-10-07": "国庆节",
}

# 2027 年法定节假日调休上班日（虽然是周末但需上班，不触发通知）
MAKEUP_WORKDAYS: set[str] = {
    "2027-01-31",
    "2027-02-14",
    "2027-05-08",
    "2027-09-26",
    "2027-10-09",
}

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def load_config() -> dict:
    cfg = {
        "cinema_id": 1485,
        "cinema_name": "万达影城（华南MALL-IMAXGT激光店）",
        "hall_keyword": "IMAX",
        "only_weekends_and_holidays": True,
        "movies": [
            {"name": "复仇者联盟5", "id": 1474442},
            {"name": "沙丘3", "id": 1503101},
        ],
    }
    if CONFIG_FILE.exists():
        loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            cfg.update(loaded)

    # 支持通过环境变量 MOVIE_NAMES 覆盖（逗号分隔，如：复仇者联盟5,沙丘3）
    env_movies = os.environ.get("MOVIE_NAMES", "").strip()
    if env_movies:
        names = [
            x.strip()
            for x in env_movies.replace("，", ",").split(",")
            if x.strip()
        ]
        if names:
            cfg["movies"] = [{"name": n} for n in names]

    return cfg


def get_day_label(date_str: str, only_weekends_and_holidays: bool = True) -> str | None:
    """若日期符合监控范围，返回展示标签；否则返回 None。"""
    d = dt.date.fromisoformat(date_str)
    if date_str in HOLIDAYS:
        return f"{HOLIDAYS[date_str]}·{WEEKDAY_CN[d.weekday()]}"
    if not only_weekends_and_holidays:
        return WEEKDAY_CN[d.weekday()]
    if date_str in MAKEUP_WORKDAYS:
        return None
    if d.weekday() in (5, 6):
        return WEEKDAY_CN[d.weekday()]
    return None


def fetch_maoyan_cinema(cinema_id: int) -> dict:
    url = f"https://m.maoyan.com/ajax/cinemaDetail?cinemaId={cinema_id}"
    ua = os.environ.get("CUSTOM_USER_AGENT", MOBILE_UA)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": ua,
            "Referer": "https://m.maoyan.com/",
            "Accept": "application/json, text/plain, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status != 200:
            raise RuntimeError(f"猫眼接口返回 HTTP {resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def match_movie(api_movie: dict, targets: list[dict]) -> dict | None:
    mid = api_movie.get("id")
    nm = str(api_movie.get("nm") or "")
    for t in targets:
        tid = t.get("id")
        tname = str(t.get("name") or "").strip()
        if tid is not None and str(mid) == str(tid):
            return t
        if tname and tname in nm:
            return t
    return None


def extract_target_shows(data: dict, cfg: dict) -> dict[str, dict]:
    """
    返回结构:
    {
      "<movie_id>": {
        "movie_id": ...,
        "movie_name": ...,
        "all_dates": [...],
        "shows_by_date": {
          "2026-12-26": [ {seqNo, time, hall, version, lang, vipPrice}, ... ]
        }
      }
    }
    """
    show_data = data.get("showData") or {}
    api_movies = show_data.get("movies") or []
    targets = cfg.get("movies") or []
    hall_keyword = str(cfg.get("hall_keyword") or "IMAX").upper()
    only_wh = bool(cfg.get("only_weekends_and_holidays", True))

    matched_result: dict[str, dict] = {}
    for m in api_movies:
        target = match_movie(m, targets)
        if not target:
            continue

        mid = str(m.get("id"))
        mname = str(m.get("nm") or target.get("name") or mid)
        all_dates = [str(s.get("showDate") or "") for s in (m.get("shows") or []) if s.get("showDate")]
        shows_by_date: dict[str, list[dict]] = {}

        for day_block in m.get("shows") or []:
            show_date = str(day_block.get("showDate") or "")
            if not show_date:
                continue
            if get_day_label(show_date, only_wh) is None:
                continue

            for p in day_block.get("plist") or []:
                hall = str(p.get("th") or "")
                version = str(p.get("tp") or "")
                if hall_keyword not in hall.upper() and hall_keyword not in version.upper():
                    continue
                shows_by_date.setdefault(show_date, []).append(
                    {
                        "seqNo": str(p.get("seqNo") or f"{show_date}_{p.get('tm')}"),
                        "time": str(p.get("tm") or ""),
                        "hall": hall,
                        "version": version,
                        "lang": str(p.get("lang") or ""),
                        "vipPrice": p.get("vipPrice"),
                    }
                )

        matched_result[mid] = {
            "movie_id": mid,
            "movie_name": mname,
            "all_dates": all_dates,
            "shows_by_date": shows_by_date,
        }
    return matched_result


def load_state() -> dict[str, dict[str, list[str]]]:
    if not STATE_FILE.exists():
        return {}
    try:
        raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def normalize_bark_endpoint(raw: str) -> str:
    raw = raw.strip().rstrip("/")
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    return f"https://api.day.app/{raw}"


def send_bark(title: str, body: str, click_url: str) -> None:
    bark_raw = os.environ.get("BARK_URL", "").strip()
    if not bark_raw:
        print("[WARN] 未配置 BARK_URL Secret，跳过推送。推送内容预览：")
        print(f"Title: {title}\nBody:\n{body}\nURL: {click_url}")
        return

    if os.environ.get("DRY_RUN") == "1":
        print("[DRY_RUN] 模拟推送成功：")
        print(f"Title: {title}\nBody:\n{body}\nURL: {click_url}")
        return

    endpoint = normalize_bark_endpoint(bark_raw)
    payload = {
        "title": title,
        "body": body,
        "url": click_url,
        "group": "IMAX GT 放票监控",
        "level": "timeSensitive",
        "sound": "alarm",
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp_body = resp.read().decode("utf-8", errors="replace")
        print(f"[INFO] Bark 推送响应 HTTP {resp.status}: {resp_body}")


def main() -> int:
    cfg = load_config()
    cinema_id = int(cfg["cinema_id"])
    cinema_name = str(cfg["cinema_name"])
    only_wh = bool(cfg.get("only_weekends_and_holidays", True))
    movie_labels = "、".join(str(m.get("name") or m.get("id")) for m in cfg.get("movies", []))

    if os.environ.get("TEST_NOTIFY", "").lower() in ("1", "true", "yes"):
        send_bark(
            title="测试：IMAX GT 放票监控已就绪",
            body=f"影院：{cinema_name}\n监控影片：{movie_labels}\n范围：{'仅周末及法定节假日' if only_wh else '全部日期'}",
            click_url=f"https://i.maoyan.com/mtrade/cinema/cinema?cinemaId={cinema_id}",
        )
        return 0

    data = fetch_maoyan_cinema(cinema_id)
    matched = extract_target_shows(data, cfg)
    state = load_state()

    print(f"[INFO] 影院：{cinema_name} (cinemaId={cinema_id})")
    print(f"[INFO] 配置监控影片：{movie_labels}")

    # 打印每部已出现在排片接口中的目标影片状态
    for t in cfg.get("movies", []):
        found = None
        for info in matched.values():
            if (t.get("id") and str(t["id"]) == info["movie_id"]) or (
                t.get("name") and str(t["name"]) in info["movie_name"]
            ):
                found = info
                break
        if found:
            print(
                f"[INFO] 《{found['movie_name']}》({found['movie_id']}) "
                f"当前排片日期: {found['all_dates']} | "
                f"命中目标日期: {sorted(found['shows_by_date'].keys())}"
            )
        else:
            print(f"[INFO] 《{t.get('name') or t.get('id')}》暂未出现在该影院排片中")

    new_notifications: list[tuple[str, str, str, list[dict]]] = []
    for mid, info in matched.items():
        movie_state = state.setdefault(mid, {})
        for show_date in sorted(info["shows_by_date"].keys()):
            seen_ids = set(movie_state.get(show_date, []))
            fresh = [s for s in info["shows_by_date"][show_date] if s["seqNo"] not in seen_ids]
            if fresh:
                new_notifications.append((mid, info["movie_name"], show_date, fresh))
                movie_state[show_date] = sorted(seen_ids | {s["seqNo"] for s in fresh})

    if not new_notifications:
        print("[INFO] 暂无新的目标 IMAX GT 放票。")
        return 0

    for mid, mname, show_date, fresh in new_notifications:
        label = get_day_label(show_date, only_wh) or ""
        times = " / ".join(s["time"] for s in sorted(fresh, key=lambda x: x["time"]))
        title = f"《{mname}》放票！{show_date}（{label}）"
        body = (
            f"{cinema_name}\n"
            f"新放出 {len(fresh)} 场 {cfg.get('hall_keyword', 'IMAX')}：{times}\n"
            f"点击直接跳转猫眼选座"
        )
        click_url = (
            f"https://i.maoyan.com/mtrade/cinema/cinema"
            f"?cinemaId={cinema_id}&movieId={mid}&date={show_date}"
        )
        send_bark(title, body, click_url)

    save_state(state)
    print(f"[INFO] 已更新 {STATE_FILE}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except urllib.error.HTTPError as e:
        print(f"[ERROR] HTTP 错误: {e.code} {e.reason}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] 执行异常: {e}", file=sys.stderr)
        sys.exit(1)
