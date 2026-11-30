"""Offline regressions for the November maimaiDX sync."""

import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from astrbot_plugin_maibot.command import mai_score, mai_search
from astrbot_plugin_maibot.libraries import image
from astrbot_plugin_maibot.libraries import maimai_best_50 as best
from astrbot_plugin_maibot.libraries import maimaidx_music_info as tables
from astrbot_plugin_maibot.libraries import maimaidx_player_score as rise
from astrbot_plugin_maibot.libraries.maimaidx_best_query import BEST_COMMAND, BestQuery
from astrbot_plugin_maibot.libraries.maimaidx_model import PlayInfoDev, UserInfoDev
from astrbot_plugin_maibot.libraries.maimaidx_music import MusicList, mai


def play(song, rating, **values):
    """Build one prober record for a synthetic chart.

    Args:
        song: Song ID.
        rating: Chart rating.
        **values: Fields overriding the defaults.

    Returns:
        A typed prober record.
    """
    fields = {
        "song_id": song,
        "title": str(song),
        "level": "14",
        "level_index": 3,
        "level_label": "Master",
        "achievements": 100,
        "ra": rating,
        "fc": "ap",
        "type": "DX",
    }
    return PlayInfoDev(**(fields | values))


class UpstreamNovemberTests(unittest.IsolatedAsyncioTestCase):
    async def test_ap50_keeps_pool_limits_and_breaks_rating_ties(self):
        records = [play(i, 200 + i) for i in range(1, 38)]
        records.extend(
            [
                play(50, 100),
                play(51, 100, achievements=100.5, fc="app"),
                play(52, 400, fc="fc"),
                play(100001, 500),
            ]
        )
        profile = UserInfoDev(
            nickname="test",
            additional_rating=0,
            username="test",
            rating=15000,
            records=records,
        )
        with (
            patch.object(mai, "total_plate_id_list", {"彩": [50, 51]}),
            patch.object(
                best.maiApi, "query_user_records", AsyncMock(return_value=profile)
            ) as query,
            patch.object(best, "DrawBest") as renderer,
            patch.object(best, "image_to_base64", return_value="base64://AA=="),
        ):
            renderer.return_value.draw = AsyncMock()
            await best.generate(username="test", query=BestQuery.parse("ap", []))
            query.assert_awaited_once_with(qqid=None, username="test", fc="ap,app")
            user = renderer.call_args.args[0]
            self.assertEqual(
                [r.song_id for r in user.charts.sd], list(range(37, 2, -1))
            )
            self.assertEqual([r.song_id for r in user.charts.dx], [51, 50])
            self.assertEqual(user.rating, sum(r.ra for r in user.charts.sd) + 200)
            self.assertEqual(renderer.call_args.kwargs["filter_label"], "ap")

            await best.generate(username="test", query=BestQuery.parse("ap全", []))
            mixed = renderer.call_args.kwargs["mixed_records"]
            self.assertEqual(len(mixed), 39)
            self.assertEqual([r.song_id for r in mixed[-2:]], [51, 50])
            self.assertEqual(
                renderer.call_args.args[0].rating, sum(r.ra for r in mixed)
            )

    async def test_b50_command_grammar_and_identity(self):
        for command, label, name in [
            ("ap50 tester", "ap", "tester"),
            ("ap全50 tester", "ap全", "tester"),
            ("全50", "全", ""),
            ("旧框mai-star紫50", "旧框mai-star紫", ""),
            ("全1350 tester", "全13", "tester"),
            ("B50 alice", "", "alice"),
            ("b50alice", "", "alice"),
        ]:
            with (
                self.subTest(command=command),
                patch.object(mai_score, "extract_at_user_id", return_value=None),
                patch.object(
                    mai_score,
                    "resolve_sender_qq",
                    AsyncMock(return_value=SimpleNamespace(error=None, qqid="123456")),
                ),
                patch.object(
                    mai_score, "generate", AsyncMock(return_value="ok")
                ) as generate,
                patch.object(mai_score, "is_reply_enabled", return_value=False),
                patch.object(
                    mai_score, "convert_message_segment_to_chain", return_value=[]
                ),
            ):
                event = SimpleNamespace(message_str=command, chain_result=list)
                replies = [m async for m in mai_score.best50_handler(event)]
                self.assertEqual(replies, [[]])
                self.assertEqual(
                    generate.call_args.args, (None, name) if name else ("123456", "")
                )
                query = generate.call_args.kwargs["query"]
                self.assertEqual(query.label if query else "", label)
                self.assertEqual(
                    bool(query and "mix" in query.terms.get("pool", ())), "全" in label
                )
        for command in ("ap全b50", "apb50", "旧框mai-star紫b50"):
            event = SimpleNamespace(message_str=command)
            self.assertEqual([m async for m in mai_score.best50_handler(event)], [])
        self.assertIsNone(re.fullmatch(BEST_COMMAND, "pk50 player"))

    def test_combination_filters_and_simulation(self):
        songs = MusicList()
        for i, genre, designer in [(1, "东方Project", "はっぴー"), (2, "舞萌", "Jack")]:
            songs.append(
                SimpleNamespace(
                    id=str(i),
                    basic_info=SimpleNamespace(
                        genre=genre, version="maimai", is_new=False
                    ),
                    charts=[SimpleNamespace(charter=designer, notes=[100])] * 5,
                    stats=[SimpleNamespace(fit_diff=14.4)] * 5,
                )
            )
        records = [
            play(1, 300, ds=14.2, level="14+", achievements=99.4999, dxScore=285),
            play(2, 303, ds=14.2, level="14+", achievements=100.51, dxScore=294),
        ]
        with (
            patch.object(mai, "total_list", songs),
            patch.object(mai, "total_plate_id_list", {}),
        ):
            for label, ids in [
                ("东方紫谱14+哈皮4星ap全", [1]),
                ("仅ss全", [1]),
                ("ss全", [2, 1]),
                ("99.4999%全", [1]),
                ("寸全", [1]),
                ("名刀全", [2]),
                ("牛逼全", []),
                ("东方舞萌全", [2, 1]),
                ("Jack全", [2]),
                ("红谱全", []),
            ]:
                with self.subTest(label=label):
                    query = BestQuery.parse(label, songs)
                    self.assertIsNotNone(query)
                    self.assertEqual(
                        [r.song_id for r in query.select(records, mai)[2]], ids
                    )
            self.assertIsNone(BestQuery.parse("不认识", songs))
            query = BestQuery.parse("理想拟合全", songs)
            mixed = query.select(records, mai)[2]
            self.assertEqual([r.achievements for r in mixed], [101, 99.5])
            self.assertEqual([r.ds for r in mixed], [14.4, 14.4])
            self.assertEqual(records[0].achievements, 99.4999)

    async def test_designer_era_difficulty_tables_and_mixed_top_fifty(self):
        from astrbot_plugin_maibot.command import mai_advanced, mai_table

        songs = MusicList()
        records = []
        for i in range(1, 61):
            info = SimpleNamespace(is_new=False, genre="舞萌", version="maimai")
            chart = SimpleNamespace(charter="mai-Star vs Jack", notes=[100])
            songs.append(
                SimpleNamespace(
                    id=str(i),
                    title=str(i),
                    type="SD",
                    basic_info=info,
                    ds=[14] * 4,
                    level=["14"] * 4,
                    charts=[chart] * 4,
                )
            )
            records.append(play(i, i, ds=14, type="SD", fc="fc" if i % 2 else "ap"))
        with (
            patch.object(mai, "total_list", songs),
            patch.object(mai, "total_plate_id_list", {"彩": []}),
        ):
            for label, count, expected, lowest in [
                ("旧框mai-star紫", 50, 50, 11),
                ("旧框mai-star紫含new", 50, 35, 26),
                ("标准", 50, 50, 11),
                ("旧曲", 50, 50, 11),
                ("真代", 50, 50, 11),
                ("标准含new", 50, 35, 26),
                ("紫", 50, 35, 26),
                ("旧框mai-star紫全", 50, 50, 11),
                ("旧框mai-star紫全ap", 50, 30, 2),
                ("全", 50, 50, 11),
            ]:
                query = BestQuery.parse(label, songs)
                query.count = count
                old, new, mixed = query.select(records, mai)
                ranked = old + new if mixed is None else mixed
                self.assertEqual((len(ranked), ranked[-1].song_id), (expected, lowest))
            q40 = BestQuery.parse("旧框mai-star紫含new", songs)
            q40.count = 40
            old, new, _ = q40.select(records, mai)
            self.assertEqual((len(old), len(new), old[0].ra), (25, 0, 189))
            event = SimpleNamespace(plain_result=str, chain_result=str)
            with (
                patch.object(mai_advanced, "_message", side_effect=lambda x: x),
                patch.object(mai_advanced, "_chain", side_effect=lambda e, x: x),
                patch.object(
                    mai_advanced,
                    "_identity",
                    AsyncMock(return_value=(None, "tester", None)),
                ) as identity,
                patch.object(
                    best.maiApi,
                    "query_user_records",
                    AsyncMock(return_value=SimpleNamespace(records=records)),
                ) as query_api,
            ):
                for suffix, header in [
                    ("定数表", "共 60 张谱面"),
                    ("分数列表", "共 30 条成绩"),
                    ("完成表", "达标 30/60"),
                ]:
                    label = (
                        "旧框mai-star紫" if suffix == "定数表" else "旧框mai-star紫ap"
                    )
                    event.message_str = label + suffix
                    reply = [
                        m async for m in mai_table.combo_table_handler(event, suffix)
                    ]
                    self.assertIn(header, reply[0])
                    if suffix == "定数表":
                        identity.assert_not_awaited()
                        query_api.assert_not_awaited()

    def test_dx_type_mixes_both_ages_and_new_songs_can_fill_fifty(self):
        records = [play(i, 100 + i) for i in range(1, 71)]
        with (
            patch.object(mai, "total_list", []),
            patch.object(mai, "total_plate_id_list", {"彩": list(range(21, 71))}),
        ):
            for label, sizes in [
                ("DX谱", (0, 0, 50)),
                ("新歌", (0, 0, 50)),
                ("ap", (20, 15, 0)),
                ("新歌带new", (0, 15, 0)),
            ]:
                old, new, mixed = BestQuery.parse(label, []).select(records, mai)
                self.assertEqual((len(old), len(new), len(mixed or [])), sizes)
            old, new, mixed = BestQuery.parse("dx谱含new", []).select(records, mai)
            self.assertIsNone(mixed)
            self.assertEqual(
                ([r.song_id for r in old], [r.song_id for r in new]),
                (list(range(20, 0, -1)), list(range(70, 55, -1))),
            )

    def test_rise_scores_use_per_chart_replacement_gain(self):
        song = SimpleNamespace(
            id="1",
            title="test",
            type="DX",
            level=["14", "14"],
            ds=[14, 14],
            basic_info=SimpleNamespace(is_new=False),
        )
        pool = [play(i + 10, 280) for i in range(33)] + [
            play(1, 315, level_index=0, achievements=100.5),
            play(1, 302, level_index=1, achievements=100),
        ]
        with (
            patch.object(mai, "total_list", [song]),
            patch.object(mai, "total_plate_id_list", {}),
        ):
            results, floor = rise.get_rise_score_list({}, "SD", pool, "14", 10)
            self.assertEqual(floor, 280)
            self.assertEqual(
                [(r.level_index, r.ra, r.gain) for r in results], [(1, 315, 13)]
            )
            results, _ = rise.get_rise_score_list({}, "SD", pool, "14", 14)
            self.assertEqual(results, [])
            results, floor = rise.get_rise_score_list({1: {0: 100.5, 1: 97}}, "SD", [])
            self.assertEqual(floor, 0)
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].gain, results[0].ra)

    def test_title_and_plate_variants(self):
        songs = MusicList(
            [SimpleNamespace(id=str(i), title=f"Night {i}") for i in (100, 9, 8)]
        )
        with (
            patch.object(mai, "total_list", songs),
            patch.object(mai, "total_alias_list", []),
        ):
            self.assertEqual(mai_score._resolve_song("nIGHT 100")[0].id, "100")
            self.assertEqual(mai_score._resolve_song("ht 9")[0].id, "9")
            _, reply = mai_score._resolve_song("night")
            self.assertLess(reply.index("8："), reply.index("100："))
        with (
            TemporaryDirectory() as tmp,
            patch.object(image, "plate_versiondir", Path(tmp)),
        ):
            plate = Path(tmp) / "鏡極.png"
            plate.touch()
            self.assertEqual(image.plate_picture("镜极"), plate)
            self.assertEqual(image.plate_picture("鏡極"), plate)
            self.assertEqual(image.plate_picture("missing").name, "UI_Plate_550101.png")

    async def test_constant_search_range_and_page(self):
        with (
            patch.object(mai, "total_list", [1]),
            patch.object(mai_search, "song_level", return_value=[]) as search,
        ):
            for args, expected in [
                ("13 14", (13, 14)),
                ("13 2", (13, 13)),
                ("13.2 13.5 2", (13.2, 13.5)),
                ("13 x", None),
            ]:
                search.reset_mock()
                event = SimpleNamespace(
                    message_str="定数查歌 " + args, plain_result=str
                )
                replies = [m async for m in mai_search.search_base_handler(event)]
                self.assertEqual(len(replies), 1)
                if expected:
                    search.assert_called_once_with(*expected)
                else:
                    search.assert_not_called()

    async def test_table_goal_uses_requested_badges_and_real_denominator(self):
        catalog = {
            "14": {"14.0": [SimpleNamespace(id=str(i), lv="3", ds=14) for i in (1, 2)]}
        }
        for goal, lookup, badges, states in [
            ("ap+", {"fc": "app"}, ["APp"], [{"fc": "ap"}, {"fc": "app"}]),
            ("fdx+", {"fs": "fsdp"}, ["FSDp"], [{"fs": "fsd"}, {"fs": "fsdp"}]),
            (
                "fs",
                {"fs": "fs,fsp,fsd,fsdp"},
                ["FS", "FSDp"],
                [{"fs": "fs"}, {"fs": "fdxp"}],
            ),
        ]:
            obj = SimpleNamespace(
                records=[play(i, 100, **fields) for i, fields in enumerate(states, 1)]
            )
            with (
                self.subTest(goal=goal),
                patch.object(mai, "total_level_data", catalog),
                patch.object(
                    tables.maiApi, "query_user_records", AsyncMock(return_value=obj)
                ) as query,
                patch.object(tables.Image, "open", return_value=MagicMock()) as opened,
                patch.object(tables.ImageDraw, "Draw"),
                patch.object(tables, "DrawText", return_value=Mock()) as text,
                patch.object(tables, "image_to_base64", return_value="base64://AA=="),
            ):
                await tables.draw_rating_table(username="test", rating="14", goal=goal)
                query.assert_awaited_once_with(
                    qqid=None, username="test", level="14", **lookup
                )
                paths = [call.args[0].name for call in opened.call_args_list]
                self.assertEqual(
                    [p for p in paths if "MBase" in p][: len(badges)],
                    [f"UI_MSS_MBase_Icon_{badge}.png" for badge in badges],
                )
                self.assertIn(
                    f"{len(badges)}/2",
                    [c.args[3] for c in text.return_value.draw.call_args_list],
                )
