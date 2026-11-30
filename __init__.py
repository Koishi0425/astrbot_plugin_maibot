from pathlib import Path
import os
import shutil
import tempfile
from typing import Dict, List

from astrbot.api import logger
from astrbot.api.star import StarTools

### 必须
log = logger
loga = logger

# BOTNAME 变量，会在插件初始化时从配置中读取并更新
_BOTNAME = "Bot"

# 是否使用“引用回复”（Reply）组件。默认开启，让多数指令更好用；
# 如不需要，可在 AstrBot 插件配置里关闭。
_ENABLE_REPLY = True

def get_botname():
    """获取机器人名称"""
    return _BOTNAME


def is_reply_enabled() -> bool:
    """是否启用引用回复（Reply）"""
    return bool(_ENABLE_REPLY)

# 为了向后兼容，保留 BOTNAME 作为属性访问
# 其他模块应该使用 get_botname() 函数或通过模块访问 BOTNAME
BOTNAME = _BOTNAME


# 兼容 MessageSegment 类，避免依赖 hoshino 包
class MessageSegment:
    """兼容 hoshino.typing.MessageSegment 的类"""
    def __init__(self, type: str, data: dict):
        self.type = type
        self.data = data
    
    @staticmethod
    def image(file: str) -> 'MessageSegment':
        """
        创建图片消息段
        
        Args:
            file: 图片文件路径、URL 或 base64 字符串
        
        Returns:
            MessageSegment 对象
        """
        return MessageSegment('image', {'file': file})
    
    @staticmethod
    def text(text: str) -> 'MessageSegment':
        """
        创建文本消息段
        
        Args:
            text: 文本内容
        
        Returns:
            MessageSegment 对象
        """
        return MessageSegment('text', {'text': text})
    
    def __str__(self):
        return f"MessageSegment(type={self.type}, data={self.data})"
    
    def __repr__(self):
        return self.__str__()

public_addr = 'https://www.yuzuchan.moe/maimaidx/aliases'


# echartsjs
SNAPSHOT_JS = (
    "echarts.getInstanceByDom(document.querySelector('div[_echarts_instance_]'))."
    "getDataURL({type: 'PNG', pixelRatio: 2, excludeComponents: ['toolbox']})"
)


# 文件路径
Root: Path = Path(__file__).parent
static: Path = Root / "static"

data_dir: Path = StarTools.get_data_dir("astrbot_plugin_maibot")
resource_dir: Path = data_dir / "static"
fontdir: Path = resource_dir / "font"
arcades_json: Path = data_dir / "arcades.json"
alias_file: Path = data_dir / "music_alias.json"
local_alias_file: Path = data_dir / "local_music_alias.json"
music_file: Path = data_dir / "music_data.json"
chart_file: Path = data_dir / "music_chart.json"
guess_file: Path = data_dir / "group_guess_switch.json"
group_alias_file: Path = data_dir / "group_alias_switch.json"
user_qq_bindings_file: Path = data_dir / "user_qq_bindings.json"
group_rating_file: Path = data_dir / "group_rating_users.json"
pie_html_file: Path = data_dir / "temp_pie.html"

# Keep user stores separate from both replaceable code and resource archives.
LEGACY_DATA_FILES = (
    "arcades.json",
    "music_alias.json",
    "local_music_alias.json",
    "music_data.json",
    "music_chart.json",
    "music_plate.json",
    "group_guess_switch.json",
    "group_alias_switch.json",
    "user_qq_bindings.json",
    "group_rating_users.json",
    "disabled_groups.json",
)
_legacy_files = [(static / name, data_dir / name, True) for name in LEGACY_DATA_FILES]
for _directory in (static / "mai", static / "font"):
    if _directory.is_dir():
        _legacy_files.extend(
            (_file, resource_dir / _file.relative_to(static), False)
            for _file in _directory.rglob("*")
            if _file.is_file()
        )
for _source, _destination, _required in _legacy_files:
    if _source.is_file() and not _destination.exists():
        _temporary = None
        try:
            _destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                dir=_destination.parent,
                prefix=f".{_destination.name}.",
                suffix=".tmp",
                delete=False,
            ) as _output:
                _temporary = Path(_output.name)
            shutil.copy2(_source, _temporary)
            os.replace(_temporary, _destination)
        except OSError:
            log.exception("Unable to migrate legacy plugin file: %s", _source.name)
            if _required:
                raise
        finally:
            if _temporary is not None:
                _temporary.unlink(missing_ok=True)


# 静态资源路径
maimaidir: Path = resource_dir / "mai" / "pic"
themepicdir: Path = maimaidir / "prism_plus"
coverdir: Path = resource_dir / "mai" / "cover"
plate_versiondir: Path = resource_dir / "mai" / "plate_version"
shougoudir: Path = resource_dir / "mai" / "shougou"
# 新版资源将生成表与牌子图分离：rating_table/plate_table 为生成表，plate_version 为牌子图。
ratingdir: Path = data_dir / "rating_table"
platedir: Path = data_dir / "plate_table"


# 字体路径
SIYUAN: Path = fontdir / "ResourceHanRoundedCN-Bold.ttf"
SHANGGUMONO: Path = fontdir / "ShangguMonoSC-Regular.otf"
TBFONT: Path = fontdir / 'Torus SemiBold.otf'


# 常用变量
SONGS_PER_PAGE: int = 25
scoreRank: List[str] = ['d', 'c', 'b', 'bb', 'bbb', 'a', 'aa', 'aaa', 's', 's+', 'ss', 'ss+', 'sss', 'sss+']
score_Rank: List[str] = ['d', 'c', 'b', 'bb', 'bbb', 'a', 'aa', 'aaa', 's', 'sp', 'ss', 'ssp', 'sss', 'sssp']
score_Rank_l: Dict[str, str] = {
    'd': 'D', 
    'c': 'C', 
    'b': 'B', 
    'bb': 'BB', 
    'bbb': 'BBB', 
    'a': 'A', 
    'aa': 'AA', 
    'aaa': 'AAA', 
    's': 'S', 
    'sp': 'Sp', 
    'ss': 'SS', 
    'ssp': 'SSp', 
    'sss': 'SSS', 
    'sssp': 'SSSp'
}
comboRank: List[str] = ['fc', 'fc+', 'ap', 'ap+']
combo_rank: List[str] = ['fc', 'fcp', 'ap', 'app']
syncRank: List[str] = ['fs', 'fs+', 'fdx', 'fdx+']
sync_rank: List[str] = ['fs', 'fsp', 'fsd', 'fsdp']
sync_rank_p: List[str] = ['fs', 'fsp', 'fdx', 'fdxp']
diffs: List[str] = ['Basic', 'Advanced', 'Expert', 'Master', 'Re:Master']
levelList: List[str] = [
    '1', 
    '2', 
    '3', 
    '4', 
    '5', 
    '6', 
    '7', 
    '7+', 
    '8', 
    '8+', 
    '9', 
    '9+', 
    '10', 
    '10+', 
    '11', 
    '11+', 
    '12', 
    '12+', 
    '13', 
    '13+', 
    '14', 
    '14+', 
    '15'
]
achievementList: List[float] = [50.0, 60.0, 70.0, 75.0, 80.0, 90.0, 94.0, 97.0, 98.0, 99.0, 99.5, 100.0, 100.5]
BaseRaSpp: List[float] = [7.0, 8.0, 9.6, 11.2, 12.0, 13.6, 15.2, 16.8, 20.0, 20.3, 20.8, 21.1, 21.6, 22.4]
fcl: Dict[str, str] = {'fc': 'FC', 'fcp': 'FCp', 'ap': 'AP', 'app': 'APp'}
fsl: Dict[str, str] = {'fs': 'FS', 'fsp': 'FSp', 'fsd': 'FSD', 'fdx': 'FSD', 'fsdp': 'FSDp', 'fdxp': 'FSDp', 'sync': 'Sync'}
plate_to_sd_version: Dict[str, str] = {
    '初': 'maimai',
    '真': 'maimai PLUS',
    '超': 'maimai GreeN',
    '檄': 'maimai GreeN PLUS',
    '橙': 'maimai ORANGE',
    '暁': 'maimai ORANGE PLUS',
    '晓': 'maimai ORANGE PLUS',
    '桃': 'maimai PiNK',
    '櫻': 'maimai PiNK PLUS',
    '樱': 'maimai PiNK PLUS',
    '紫': 'maimai MURASAKi',
    '菫': 'maimai MURASAKi PLUS',
    '堇': 'maimai MURASAKi PLUS',
    '白': 'maimai MiLK',
    '雪': 'MiLK PLUS',
    '輝': 'maimai FiNALE',
    '辉': 'maimai FiNALE'
}
plate_to_dx_version: Dict[str, str] = {
    **plate_to_sd_version,
    '熊': 'maimai でらっくす',
    '華': 'maimai でらっくす PLUS',
    '华': 'maimai でらっくす PLUS',
    '爽': 'maimai でらっくす Splash',
    '煌': 'maimai でらっくす Splash PLUS',
    '宙': 'maimai でらっくす UNiVERSE',
    '星': 'maimai でらっくす UNiVERSE PLUS',
    '祭': 'maimai でらっくす FESTiVAL',
    '祝': 'maimai でらっくす FESTiVAL PLUS',
    '双': 'maimai でらっくす BUDDiES',
    '宴': 'maimai でらっくす BUDDiES PLUS',
    '镜': 'maimai でらっくす PRiSM',
    '彩': 'maimai でらっくす PRiSM PLUS'
}
all_version_names: List[str] = list(dict.fromkeys(plate_to_dx_version.values()))
current_dx_version_names: List[str] = [plate_to_dx_version['彩']]
version_map = {
    '真': ([plate_to_dx_version['真'], plate_to_dx_version['初']], '真'),
    '超': ([plate_to_sd_version['超']], '超'),
    '檄': ([plate_to_sd_version['檄']], '檄'),
    '橙': ([plate_to_sd_version['橙']], '橙'),
    '暁': ([plate_to_sd_version['暁']], '暁'),
    '桃': ([plate_to_sd_version['桃']], '桃'),
    '櫻': ([plate_to_sd_version['櫻']], '櫻'),
    '紫': ([plate_to_sd_version['紫']], '紫'),
    '菫': ([plate_to_sd_version['菫']], '菫'),
    '白': ([plate_to_sd_version['白']], '白'),
    '雪': ([plate_to_sd_version['雪']], '雪'),
    '輝': ([plate_to_sd_version['輝']], '輝'),
    '霸': (list(set(plate_to_sd_version.values())), '舞'),
    '舞': (list(set(plate_to_sd_version.values())), '舞'),
    '熊': ([plate_to_dx_version['熊']], '熊&华'),
    '华': ([plate_to_dx_version['熊']], '熊&华'),
    '華': ([plate_to_dx_version['熊']], '熊&华'),
    '爽': ([plate_to_dx_version['爽']], '爽&煌'),
    '煌': ([plate_to_dx_version['爽']], '爽&煌'),
    '宙': ([plate_to_dx_version['宙']], '宙&星'),
    '星': ([plate_to_dx_version['宙']], '宙&星'),
    '祭': ([plate_to_dx_version['祭']], '祭&祝'),
    '祝': ([plate_to_dx_version['祭']], '祭&祝'),
    '双': ([plate_to_dx_version['双']], '双&宴'),
    '宴': ([plate_to_dx_version['双']], '双&宴'),
    '镜': ([plate_to_dx_version['镜']], '镜'),
    '彩': ([plate_to_dx_version['彩']], '彩')
}
platecn = {
    '鏡': '镜',
    '晓': '暁',
    '樱': '櫻',
    '堇': '菫',
    '辉': '輝',
    '华': '華'
}
category: Dict[str, str] = {
    '流行&动漫': 'anime',
    '舞萌': 'maimai',
    'niconico & VOCALOID': 'niconico',
    '东方Project': 'touhou',
    '其他游戏': 'game',
    '音击&中二节奏': 'ongeki',
    'POPSアニメ': 'anime',
    'maimai': 'maimai',
    'niconicoボーカロイド': 'niconico',
    '東方Project': 'touhou',
    'ゲームバラエティ': 'game',
    'オンゲキCHUNITHM': 'ongeki',
    '宴会場': '宴会场'
}
