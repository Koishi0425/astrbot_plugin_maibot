"""Compact filters for the B50 command."""

import random
import re
import unicodedata
from bisect import bisect_right
from dataclasses import dataclass, field
from typing import NamedTuple

from .. import (
    achievementList,
    category,
    combo_rank,
    levelList,
    plate_to_dx_version,
    plate_to_sd_version,
    score_Rank,
    sync_rank,
    version_map,
)

# The first year corresponds to the original Chinese DX release.
YEAR_PLATES = ("熊&华", "爽&煌", "宙&星", "祭&祝", "双&宴", "镜", "彩")
GRADE_FLOORS = dict(zip(score_Rank, [0, *achievementList]))
BEST_COMMAND = r"(?i)^(?!(?:pk50|b40))(?:b50(?P<direct>.*)|(?!\S*(?<!n)b(?:40|50)(?:\s|$))(?P<filters>[^\s]{1,80}?)(?P<count>40|50)(?:\s+(?P<target>.+))?)$"


class CatalogChart(NamedTuple):
    song_id: int
    level_index: int
    level: str
    ds: float
    type: str
    title: str


@dataclass
class BestQuery:
    label: str
    count: int = 50
    terms: dict[str, set] = field(default_factory=dict)

    @classmethod
    def parse(cls, label, songs):
        """Parse a complete combination, giving the longest token priority.

        Args:
            label: Conditions preceding the numeric suffix.
            songs: Catalog used to resolve notes designers.

        Returns:
            Parsed conditions, or None for an unrelated message.
        """
        raw = unicodedata.normalize("NFKC", label).casefold()
        tokens = {}
        aliases = {
            "pool": {"mix": "全 完整", "split": "带new 含new 包含new 包括new"},
            "flag": {"fit": "拟合定数 拟合", "ideal": "理想", "random": "随机"},
            "era": {"legacy": "旧框", "deluxe": "dx"},
            "age": {"new": "新歌 新曲 新版本", "old": "旧曲 旧歌 老歌 旧版本"},
            "type": {"SD": "标准 标准谱 sd谱 sd", "DX": "dx谱"},
            "genre": {
                "maimai": "舞萌 maimai",
                "anime": "流行 动漫 二次元",
                "niconico": "vocaloid v家 术力口 ボカロ niconico",
                "touhou": "东方 東方 车万",
                "ongeki": "音击中二 音击 中二",
                "game": "其他游戏 variety 烤 pjsk",
            },
            "combo": {
                "fc": "fc 极 極 全连",
                "fcp": "fc+ fcp",
                "ap": "ap 神",
                "app": "理论 ap+ app",
            },
            "sync": {
                "fs": "fs",
                "fsp": "fs+ fsp",
                "fsd": "舞舞 fdx fsd",
                "fsdp": "fdx+ fsd+ fdxp fsdp",
            },
            "ach": {
                "near": "寸 寸止",
                "lock": "锁 锁血 名刀 血压",
                "high": "牛逼 nb",
                "low": "越级 丢人",
                "a": "霸 clear",
                "sssp": "大将 鸟加",
                "sss": "将 鸟",
            },
            "designer": {
                "はっぴー": "哈皮",
                "mai-star": "maistar mai-star",
                "譜面-100号": "谱面-100号",
            },
        }
        for group, values in aliases.items():
            for value, names in values.items():
                for name in names.split():
                    tokens[name] = group, value
        for rank in ("aaa", "s", "sp", "ss", "ssp", "sss", "sssp"):
            for name in (rank, rank.replace("p", "+")):
                tokens[name] = "ach", rank
                for prefix in ("纯", "仅"):
                    tokens[prefix + name] = "ach", "=" + rank
        for name in (*plate_to_dx_version, "鏡", "舞", "霸", "真超檄"):
            for spelling in (name, name + "代"):
                tokens.setdefault(spelling, ("plate", name.replace("鏡", "镜")))
        for index, color in enumerate("绿黄红紫白宴"):
            tokens[color + "谱"] = "difficulty", index
            tokens[color] = "difficulty", index
        tokens["宴会场"] = "difficulty", 5
        for i, year_plate in enumerate(YEAR_PLATES, 2020):
            tokens[f"dx{i}"] = tokens[f"舞萌dx{i}"] = "year", year_plate
        for i, name in enumerate("一二三四五", 1):
            tokens[f"{i}星"] = tokens[name + "星"] = "stars", i
        for level in levelList:
            tokens[level] = tokens[level + "级"] = "level", level

        # Only build the catalog of names if a literal token cannot be resolved.
        designers = None
        query = cls(label)
        while raw:
            number = re.match(r"(?:\d{1,3}(?:\.\d{1,4})?%|\d{1,2}\.\d)", raw)
            if number:
                word = number[0]
                key, value = (
                    ("ach", word) if word.endswith("%") else ("ds", float(word))
                )
            else:
                word = max(
                    (t for t in tokens if raw.startswith(t)), key=len, default=""
                )
                if not word or (
                    word.isascii()
                    and word[-1].isalpha()
                    and re.match(r"[a-z]", raw[len(word) :])
                ):
                    if designers is None:
                        designers = {
                            unicodedata.normalize("NFKC", chart.charter).casefold()
                            for song in songs
                            for chart in song.charts
                            if chart.charter and chart.charter != "-"
                        }
                    designer = max(
                        (d for d in designers if raw.startswith(d)), key=len, default=""
                    )
                    if len(designer) > len(word):
                        tokens[designer] = "designer", designer
                        word = designer
                if not word or word == "b":
                    return None
                key, value = tokens[word]
            query.terms.setdefault(key, set()).add(value)
            raw = raw[len(word) :]
        return query

    def api_filters(self):
        """Build prober filters that are safe to apply before local scoring.

        Returns:
            Query parameters with alternatives encoded as comma-separated values.
        """
        result = {}
        for field_name in ("level", "ds"):
            if values := self.terms.get(field_name):
                result[field_name] = ",".join(map(str, sorted(values)))
        for key, field_name, order in (
            ("combo", "fc", combo_rank),
            ("sync", "fs", sync_rank),
        ):
            if values := self.terms.get(key):
                floor = min(order.index(value) for value in values)
                result[field_name] = ",".join(order[floor:])
        return result

    def matching(self, records, catalog):
        """Filter played records or enumerate chart metadata for a table.

        Args:
            records: Authorized prober chart records, or None to list catalog charts.
            catalog: Loaded song and plate catalog.

        Returns:
            Matching records or catalog charts, and the selected new-song pool.

        Raises:
            ValueError: The pool options conflict or historical data is unavailable.
        """
        from .maimai_best_50 import computeRa, dxScore

        terms = self.terms
        if len(terms.get("pool", ())) > 1:
            raise ValueError("全曲混排和含new分池只能选一种。")
        songs = {int(s.id): s for s in catalog.total_list}
        new_ids = catalog.current_pool_song_ids()
        if not new_ids and not songs and "age" in terms:
            raise ValueError("缺少新旧曲分池数据，请先更新舞萌数据。")
        plate_ids = catalog.total_plate_id_list
        allowed_ids = None
        if years := terms.get("year"):
            if len(years) != 1:
                raise ValueError("每次只能指定一个历史版本。")
            year = next(iter(years))
            needed = YEAR_PLATES[: YEAR_PLATES.index(year) + 1]
            if any(key not in plate_ids for key in needed):
                raise ValueError("缺少该年度的牌子曲库，请先更新舞萌数据。")
            new_ids = set(plate_ids[year])
            allowed_ids = set().union(*(plate_ids[k] for k in needed))
            allowed_ids.update(
                i
                for i, s in songs.items()
                if s.basic_info.version in plate_to_sd_version.values()
            )

        versions, version_ids = set(), set()
        for token in terms.get("plate", ()):
            for ch in "真超檄" if token == "真超檄" else [token]:
                if ch == "真":
                    versions.update(version_map[ch][0])
                key = version_map.get(ch, ([], ch))[1]
                if key in plate_ids:
                    version_ids.update(plate_ids[key])
                elif ch in plate_to_dx_version:
                    versions.add(plate_to_dx_version[ch])
                elif ch in version_map:
                    versions.update(version_map[ch][0])

        flags = terms.get("flag", set())
        rows = []
        charts_only = records is None
        if charts_only:
            records = (
                CatalogChart(i, idx, level, ds, song.type, song.title)
                for i, song in songs.items()
                for idx, (level, ds) in enumerate(zip(song.level, song.ds))
            )
        for record in records:
            song = songs.get(record.song_id)
            idx = record.level_index
            utage = record.song_id >= 100000
            if utage and 5 not in terms.get("difficulty", ()):
                continue
            if allowed_ids is not None and record.song_id not in allowed_ids:
                continue
            info = song.basic_info if song else None
            chart = song.charts[idx] if song and 0 <= idx < len(song.charts) else None
            if (
                "plate" in terms
                and record.song_id not in version_ids
                and (not info or info.version not in versions)
            ):
                continue
            if "era" in terms and (
                not info
                or (
                    "legacy"
                    if info.version in plate_to_sd_version.values()
                    else "deluxe"
                )
                not in terms["era"]
            ):
                continue
            if "genre" in terms and (
                not info or category.get(info.genre) not in terms["genre"]
            ):
                continue
            if "designer" in terms and (
                not chart
                or not any(
                    value
                    in unicodedata.normalize("NFKC", chart.charter or "").casefold()
                    for value in terms["designer"]
                )
            ):
                continue
            attributes = {
                "level": record.level,
                "ds": record.ds,
                "type": record.type,
                "difficulty": 5 if utage else idx,
                "age": "new" if record.song_id in new_ids else "old",
            }
            if any(
                key in terms and value not in terms[key]
                for key, value in attributes.items()
            ):
                continue
            if charts_only:
                rows.append(record)
                continue
            if "stars" in terms:
                maximum = sum(chart.notes) * 3 if chart else 0
                if (
                    not maximum
                    or dxScore(100 * record.dxScore / maximum) not in terms["stars"]
                ):
                    continue
            if "combo" in terms and not any(
                record.fc in combo_rank[combo_rank.index(v) :] for v in terms["combo"]
            ):
                continue
            sync = {"fdx": "fsd", "fdxp": "fsdp"}.get(record.fs, record.fs)
            if "sync" in terms and not any(
                sync in sync_rank[sync_rank.index(v) :] for v in terms["sync"]
            ):
                continue
            points = round(record.achievements * 10000)
            fraction = points % 10000
            near = 994250 <= points < 1005000 and (
                4250 <= fraction < 5000 or fraction >= 9250
            )
            lock = 1000000 <= points <= 1005250 and (
                fraction <= 1250 or 5000 <= fraction <= 5250
            )
            if achievements := terms.get("ach"):
                grade = computeRa(record.ds, record.achievements, onlyrate=True).lower()
                special = {
                    "near": near,
                    "lock": lock,
                    "low": points < 950000,
                    "high": points >= 1008000,
                }
                if not any(
                    special.get(v, False)
                    or v == "=" + grade
                    or (v in GRADE_FLOORS and points >= GRADE_FLOORS[v] * 10000)
                    or (v.endswith("%") and points == round(float(v[:-1]) * 10000))
                    for v in achievements
                ):
                    continue
            if "fit" in flags or "ideal" in flags:
                ds, achievement, fc = record.ds, record.achievements, record.fc
                if (
                    "fit" in flags
                    and song
                    and song.stats
                    and 0 <= idx < len(song.stats)
                ):
                    stat = song.stats[idx]
                    if stat and stat.fit_diff and stat.fit_diff > 0:
                        ds = stat.fit_diff
                if "ideal" in flags:
                    if achievement >= 100.5:
                        achievement, fc = 101, "app"
                    else:
                        achievement = next(
                            v for v in achievementList if v > achievement
                        )
                ra, grade = computeRa(ds, achievement, israte=True)
                record = record.model_copy(
                    update={
                        "ra": ra,
                        "ds": ds,
                        "achievements": achievement,
                        "fc": fc,
                        "rate": grade,
                    }
                )
            if self.count == 40:
                coefficients = (
                    0,
                    5,
                    6,
                    7,
                    7.5,
                    8.5,
                    9.5,
                    10.5,
                    12.5,
                    12.7,
                    13,
                    13.2,
                    13.5,
                    14,
                )
                factor = coefficients[
                    bisect_right(achievementList, record.achievements)
                ]
                record = record.model_copy(
                    update={
                        "ra": int(
                            record.ds * min(100.5, record.achievements) * factor / 100
                        )
                    }
                )
            distance = 0
            if near and "near" in terms.get("ach", ()):
                distance = 5000 - points % 5000
            elif lock and "lock" in terms.get("ach", ()):
                distance = points % 5000
            rows.append((distance, record))

        if charts_only:
            return sorted(
                rows, key=lambda c: (-c.ds, c.song_id, c.level_index)
            ), new_ids
        rows.sort(
            key=lambda pair: (
                pair[0],
                -pair[1].ra,
                -pair[1].achievements,
                pair[1].song_id,
                pair[1].level_index,
            )
        )
        if "random" in flags:
            random.shuffle(rows)
        return [record for _, record in rows], new_ids

    def select(self, records, catalog):
        """Take the requested number of ranked charts.

        Args:
            records: Authorized prober chart records.
            catalog: Loaded song and plate catalog.

        Returns:
            Old and new records, or a single mixed list.
        """
        ranked, new_ids = self.matching(records, catalog)
        pool = self.terms.get("pool", set())
        restricts_release = bool(
            self.terms.keys() & {"plate", "era", "year", "type", "age"}
        )
        if "mix" in pool or (not pool and restricts_release):
            return [], [], ranked[: self.count]
        if ranked and not new_ids and not catalog.total_list:
            raise ValueError("缺少新旧曲分池数据，请先更新舞萌数据。")
        return (
            [r for r in ranked if r.song_id not in new_ids][: self.count - 15],
            [r for r in ranked if r.song_id in new_ids][:15],
            None,
        )
