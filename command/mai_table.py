import re
from re import Match

import astrbot.api.message_components as Comp

from astrbot.api.event import AstrMessageEvent

from .. import comboRank, diffs, levelList, log, platecn, scoreRank, syncRank, is_reply_enabled
from ..command.mai_base import convert_message_segment_to_chain
from ..libraries.maimaidx_identity import extract_at_user_id, is_numeric_qq, resolve_at_qq, resolve_sender_qq
from ..libraries.maimaidx_music_info import (
    draw_plate_table,
    draw_rating,
    draw_rating_table,
)
from ..libraries.maimaidx_player_score import (
    level_achievement_list_data,
    level_process_data,
    player_plate_data,
    rise_score_data,
)
from ..libraries.maimaidx_oauth import OAuthError
from ..libraries.maimaidx_resource import format_missing_resource_error
from ..libraries.maimaidx_update_table import update_plate_table, update_rating_table


async def update_table_handler(event: AstrMessageEvent, superusers: list = None):
    """更新定数表命令处理"""
    sender_id = event.get_sender_id()
    if superusers and str(sender_id) not in superusers:
        yield event.plain_result('仅允许超级管理员执行此操作')
        return
    
    result = await update_rating_table()
    chain = convert_message_segment_to_chain(result)
    yield event.chain_result(chain)


async def update_plate_handler(event: AstrMessageEvent, superusers: list = None):
    """更新完成表命令处理"""
    sender_id = event.get_sender_id()
    if superusers and str(sender_id) not in superusers:
        yield event.plain_result('仅允许超级管理员执行此操作')
        return
    
    result = await update_plate_table()
    chain = convert_message_segment_to_chain(result)
    yield event.chain_result(chain)


async def _resolve_query_qq(event: AstrMessageEvent):
    if extract_at_user_id(event):
        return await resolve_at_qq(event)
    return await resolve_sender_qq(event)


async def combo_table_handler(event: AstrMessageEvent, suffix: str):
    """Render a page of matching scores, chart constants or completion status.

    Args:
        event: Incoming AstrBot event with player and optional page.
        suffix: Selected table command.
    """
    from .mai_advanced import _chain, _identity, _message
    from ..libraries.maimaidx_api_data import maiApi
    from ..libraries.maimaidx_best_query import BestQuery
    from ..libraries.maimaidx_music import mai

    label, _, args = event.message_str.strip().partition(suffix)
    query = BestQuery.parse(label.strip(), mai.total_list)
    if not query:
        yield event.plain_result("无法识别组合条件，请发送 b50 帮助 查看写法。")
        return
    page = 1
    targets = []
    for part in args.split():
        if re.fullmatch(r"p[0-9]+|[0-9]{1,4}", part, re.I):
            page = int(part.lower().removeprefix("p"))
        else:
            targets.append(part)
    try:
        matched = {}
        if suffix != "定数表":
            qq, username, error = await _identity(event, " ".join(targets))
            if error:
                yield event.plain_result(error)
                return
            filters = query.api_filters()
            profile = await maiApi.query_user_records(qqid=qq, username=username, **filters)
            played, _ = query.matching(profile.records or [], mai)
            matched = {(r.song_id, r.level_index): r for r in played}
        if suffix == "分数列表":
            rows = played
            header = f"共 {len(rows)} 条成绩"
        else:
            rows, _ = query.matching(None, mai)
            header = f"共 {len(rows)} 张谱面"
            if suffix == "完成表":
                count = sum((r.song_id, r.level_index) in matched for r in rows)
                header = f"达标 {count}/{len(rows)}"
        if not rows:
            yield event.plain_result(f"没有符合「{label}」的谱面或成绩。")
            return
        pages = (len(rows) + 29) // 30
        if not 1 <= page <= pages:
            yield event.plain_result(f"请指定 1 至 {pages} 页。")
            return
        lines = [f"{label}{suffix}  {header}  第 {page}/{pages} 页"]
        for row in rows[(page-1)*30:page*30]:
            key = row.song_id, row.level_index
            diff = "宴" if row.song_id >= 100000 else diffs[row.level_index]
            text = f"[{row.song_id}] {row.title}  {diff} {row.ds:g}"
            if suffix == "分数列表":
                text += f"  {row.achievements:.4f}%  RA {row.ra}"
            elif suffix == "完成表":
                text += f"  {matched[key].achievements:.4f}% ✓" if key in matched else "  —"
            lines.append(text)
        yield event.chain_result(_chain(event, _message("\n".join(lines))))
    except (OAuthError, ValueError) as exc:
        yield event.plain_result(str(exc))
    except FileNotFoundError as exc:
        yield event.plain_result(format_missing_resource_error(exc))


async def rating_table_handler(event: AstrMessageEvent):
    """定数表命令处理"""
    from .. import ratingdir
    
    message_str = event.message_str.strip()
    # 移除后缀
    args, _, target = message_str.partition("定数表")
    args = args.strip()
    if args not in levelList or target.strip():
        async for result in combo_table_handler(event, "定数表"):
            yield result
        return
    
    if args in levelList[:6]:
        yield event.plain_result('只支持查询lv7-15的定数表')
        return
    elif args in levelList[6:]:
        path = ratingdir / f'{args}.png'
        pic = draw_rating(args, path)
        chain = convert_message_segment_to_chain(pic)
        if is_reply_enabled():
            chain.insert(0, Comp.Reply(id=event.message_obj.message_id))
        yield event.chain_result(chain)
    else:
        yield event.plain_result('无法识别的定数')


async def table_pfm_handler(event: AstrMessageEvent):
    """完成表命令处理"""
    message_str = event.message_str.strip()
    # 支持“<表格>完成表 <查分器用户名/QQ>”和 @ 用户。
    args, _, target = message_str.partition('完成表')
    args = args.strip()
    target = target.strip()

    rating = re.fullmatch(r'([0-9]+\+?)\s*((?:ap|fc|fs|fdx)(?:\+|p)?|s{1,3}\+?)?', args, re.I)
    plate = re.search(r'^([真超檄橙暁晓桃櫻樱紫菫堇白雪輝辉熊華华爽煌舞霸宙星祭祝双宴镜鏡彩])([極极将舞神者]舞?)$', args)

    if not rating and not plate:
        async for result in combo_table_handler(event, "完成表"):
            yield result
        return
    username = None
    qqid = None
    if extract_at_user_id(event):
        identity = await resolve_at_qq(event)
        if identity.error:
            yield event.plain_result(identity.error)
            return
        qqid = identity.qqid
    elif target:
        if is_numeric_qq(target):
            qqid = target
        else:
            username = target
    else:
        identity = await resolve_sender_qq(event)
        if identity.error:
            yield event.plain_result(identity.error)
            return
        qqid = identity.qqid

    if rating:
        ra = rating.group(1)
        plan = rating.group(2)
        if ra in levelList[:5]:
            yield event.plain_result('只支持查询lv6-15的完成表')
            return
        elif ra in levelList[5:]:
            pic = await draw_rating_table(
                qqid=qqid,
                username=username,
                rating=ra,
                goal=(plan or "").lower(),
            )
            chain = convert_message_segment_to_chain(pic)
            if is_reply_enabled():
                chain.insert(0, Comp.Reply(id=event.message_obj.message_id))
            yield event.chain_result(chain)
            return
        else:
            yield event.plain_result('无法识别的表格')
            return
    elif plate:
        ver = plate.group(1)
        plan = plate.group(2)
        if ver in platecn:
            ver = platecn[ver]
        if f'{ver}{plan}' == '真将':
            yield event.plain_result('真系没有真将哦')
            return
        pic = await draw_plate_table(qqid=qqid, username=username, version=ver, plan=plan)
        chain = convert_message_segment_to_chain(pic)
        if is_reply_enabled():
            chain.insert(0, Comp.Reply(id=event.message_obj.message_id))
        yield event.chain_result(chain)
        return
    else:
        yield event.plain_result('无法识别的表格')


async def rise_score_handler(event: AstrMessageEvent):
    """我要在x+上x分命令处理"""
    qqid = None
    message_str = event.message_str.strip()

    # 匹配正则表达式
    match = re.match(r'^我要在?([0-9]+\+?)?[上加\+]([0-9]+)?分\s?(.+)?', message_str)
    username = None
    score = 0
    
    if not match:
        rating = None
        score = None
    else:
        rating = match.group(1)
        if match.group(2):
            score = int(match.group(2))
    
    if rating and rating not in levelList:
        yield event.plain_result('无此等级')
        return
    
    if match and match.group(3):
        username = match.group(3).strip()
    if username:
        qqid = None
    else:
        identity = await _resolve_query_qq(event)
        if identity.error:
            yield event.plain_result(identity.error)
            return
        qqid = identity.qqid

    data = await rise_score_data(qqid, username, rating, score)
    chain = convert_message_segment_to_chain(data)
    if is_reply_enabled():
        chain.insert(0, Comp.Reply(id=event.message_obj.message_id))
    yield event.chain_result(chain)
    

async def plate_process_handler(event: AstrMessageEvent):
    """牌子进度命令处理"""
    qqid = None
    message_str = event.message_str.strip()

    # 匹配正则表达式
    match = re.match(r'^([真超檄橙暁晓桃櫻樱紫菫堇白雪輝辉舞霸熊華华爽煌星宙祭祝双宴镜鏡彩])([極极将舞神者]舞?)进度\s?(.+)?', message_str)
    if not match:
        return  # 不匹配则不处理
    
    username = ''
    ver = match.group(1)
    plan = match.group(2)
    
    if f'{ver}{plan}' == '真将':
        yield event.plain_result('真系没有真将哦')
        return
    
    if match.group(3):
        username = match.group(3).strip()
    if username:
        qqid = None
    else:
        identity = await _resolve_query_qq(event)
        if identity.error:
            yield event.plain_result(identity.error)
            return
        qqid = identity.qqid

    data = await player_plate_data(qqid, username, ver, plan)
    chain = convert_message_segment_to_chain(data)
    if is_reply_enabled():
        chain.insert(0, Comp.Reply(id=event.message_obj.message_id))
    yield event.chain_result(chain)


async def level_process_handler(event: AstrMessageEvent):
    """等级进度命令处理"""
    qqid = None
    message_str = event.message_str.strip()

    # 匹配正则表达式
    match = re.match(r'^([0-9]+\+?)([abcdsfxp\+]+)([\u4e00-\u9fa5]+)?进度\s?([0-9]+)?\s?(.+)?', message_str)
    if not match:
        return  # 不匹配则不处理
    
    username = ''
    level = match.group(1)
    plan = match.group(2)
    category = match.group(3)
    page = match.group(4)
    if match.group(5):
        username = match.group(5).strip()
    
    if level not in levelList:
        yield event.plain_result('无此等级')
        return
    
    if plan.lower() not in scoreRank + comboRank + syncRank:
        yield event.plain_result('无此评价等级')
        return
    
    if levelList.index(level) < 11 or (plan.lower() in scoreRank and scoreRank.index(plan.lower()) < 8):
        yield event.plain_result('兄啊，有点志向好不好')
        return
    
    if category:
        if category in ['已完成', '未完成', '未开始', '未游玩']:
            _c = {
                '已完成': 'completed',
                '未完成': 'unfinished',
                '未开始': 'notstarted',
                '未游玩': 'notstarted'
            }
            category = _c[category]
        else:
            yield event.plain_result(f'无法指定查询「{category}」')
            return
    else:
        category = 'default'
    
    if username:
        qqid = None
    else:
        identity = await _resolve_query_qq(event)
        if identity.error:
            yield event.plain_result(identity.error)
            return
        qqid = identity.qqid

    data = await level_process_data(qqid, username, level, plan, category, int(page) if page else 1)
    chain = convert_message_segment_to_chain(data)
    if is_reply_enabled():
        chain.insert(0, Comp.Reply(id=event.message_obj.message_id))
    yield event.chain_result(chain)
    
    
async def level_achievement_list_handler(event: AstrMessageEvent):
    """分数列表命令处理"""
    qqid = None
    message_str = event.message_str.strip()

    # 匹配正则表达式
    match = re.match(r'^([0-9]+\.?[0-9]?\+?)分数列表\s?([0-9]+)?\s?(.+)?', message_str)
    if not match:
        async for result in combo_table_handler(event, "分数列表"):
            yield result
        return

    username = ''
    rating = match.group(1)
    page = match.group(2)
    if match.group(3):
        username = match.group(3).strip()
    
    try:
        if '.' in rating:
            rating = round(float(rating), 1)
        elif rating not in levelList:
            yield event.plain_result('无此等级')
            return
    except ValueError:
        if rating not in levelList:
            yield event.plain_result('无此等级')
            return

    if username:
        qqid = None
    else:
        identity = await _resolve_query_qq(event)
        if identity.error:
            yield event.plain_result(identity.error)
            return
        qqid = identity.qqid

    data = await level_achievement_list_data(qqid, username, rating, int(page) if page else 1)
    chain = convert_message_segment_to_chain(data)
    if is_reply_enabled():
        chain.insert(0, Comp.Reply(id=event.message_obj.message_id))
    yield event.chain_result(chain)
