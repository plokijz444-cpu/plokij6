import discord
from discord.ext import commands, tasks
from discord import app_commands
import datetime
import asyncio
from flask import Flask
from threading import Thread
import os
import json
import tempfile
import traceback
import io
import re
import aiohttp
import imageio_ffmpeg
from gtts import gTTS

# ================= [ Render 24시간 가동을 위한 웹서버 ] =================
app = Flask('')

@app.route('/')
def home():
    return "Bot is running perfectly!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run)
    t.daemon = True
    t.start()

# ====================================================================
# 🧷 하드코딩 설정 (더 이상 /활성화, /설정 명령어가 없습니다. 아래 값만 고치면 됩니다)
# ====================================================================

# ---- 채널 ID ----
ADMIN_GUIDE_CHANNEL_ID = 1586028664284258324     # 관리자용 전체 기능 가이드
MEMBER_GUIDE_CHANNEL_ID = 1575826390744567828    # 일반 멤버용 가이드 (번역 등)
JOIN_LOG_CHANNEL_ID = 1558096103147311224        # 서버입장 알림
LEAVE_LOG_CHANNEL_ID = 1558096131534364692       # 서버퇴장 알림
SORIHAM_CHANNEL_ID = 1566788022693793792         # （📩）∶마음의소리 안내 채널
AUTH_CHANNEL_ID = 1579842852551397496            # 인증방
WARNING_LOG_CHANNEL_ID = 1579845514327883917     # 경고알람방
EVENT_CHANNEL_ID = 1575427736833495040           # 이벤트 공지 채널

PATCH_NOTE_CHANNEL_ID = 1586332941578014800      # 패치 노트
REQUEST_CHANNEL_ID = 1575103272040276089         # ﹙💌﹚∶채널요청함

# ---- 버전 / 패치 노트 ----
# 코드를 고칠 때마다 아래 두 값을 바꿔 주세요. 버전이 바뀌면 패치 노트와 가이드가 자동으로 새로 올라갑니다.
#   큰 업데이트: 1.0 → 2.0 / 작은 업데이트: 1.0 → 1.1 / 버그·패치: 1.0 → 1.0.1
BOT_VERSION = "1.1"
PATCH_NOTES = [
    "🔊 TTS 소리가 안 나던 문제 수정",
    "📩 마음의소리·채널요청함 티켓의 위치, 안내 임베드, 에브리원 알림 수정",
    "🎉 이벤트 만료 날짜·시간을 직접 입력 (분 단위, 날짜 제한 없음)",
    "🙅 이벤트에 `참가취소`, `참가현황` 버튼 추가",
    "👋 인증방 인사에 닉네임 표시",
    "📖 TTS 사용 설명 정리",
]

REQUEST_TITLE = "﹙💌﹚∶채널요청함"
REQUEST_DESCRIPTION = "여기서버에 없는 채널을 원한다면 티켓을 열고 관리자를 기다려주세요"

# ---- 마음의소리 상담 역할 (이 역할을 가진 사람 + 제보자만 티켓을 볼 수 있음) ----
SORIHAM_STAFF_ROLE_IDS = [
    1575828084697993377,
    1529350893827395714,
    1538814952880738394,
    1564570080212156556,
    1575827393761902602,
]

# ---- 고정 문구 ----
SORIHAM_TITLE = "（📩）∶마음의소리"
SORIHAM_DESCRIPTION = "（📩）∶마음의소리에 문의, 또는 신고하고 싶은 내용이 있다면 아래 버튼을 눌러주세요"
SORIHAM_WAIT_TEXT = "커피 한잔의 여유를 가지세요 ☕☕"

JOIN_EMBED_TITLE = "서버입장📥"
JOIN_EMBED_DESCRIPTION = "안녕하세요! 놀이터 서버에 오신걸 환영해요..ㅎㅎ"
LEAVE_EMBED_TITLE = "서버퇴장📤"
LEAVE_EMBED_DESCRIPTION = "다시 만날날을 기다릴게요.."

AUTH_EMBED_CONTENT = "성별/활동명/경로/관리자멘션 형식으로 인증을 진행한후에 서버에 참여해주세요!"

# ---- 자동 검열(삭제 후 스포일러 처리) 단어: 서버 규칙 위반이지만 경고까지는 안 가는 가벼운 욕설 ----
CENSOR_WORDS = ["시발", "ㅅㅂ", "ㅈㄹ", "지랄", "슈발", "시벌", "슈벌", "좆까", "조까", "ㅈㄲ", "ㅄ", "병신", "ㅂ ㅅ"]

# ---- 자동 경고(즉시 경고+타임아웃) 단어 ----
AUTO_WARN_WORDS = ["장애인", "엄마없", "엄마 없", "아빠없", "아빠 없", "섹스", "sex", "고아"]

# ---- 경고 시스템 ----
WARNING_FORGIVE_COUNT = 5   # 1~5회까지는 타임아웃만, 6회째에 영구 차단
WARNING_TIMEOUT_UNIT = "days"  # 경고 N회 = N일 타임아웃

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

# ================= [ 데이터베이스 관리 로직 (티켓 번호/번역모드/이벤트 상태 저장용) ] =================
DATA_DIR = os.getenv("DATA_DIR", ".")
DATA_FILE = os.path.join(DATA_DIR, "guild_settings.json")

def load_settings():
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {int(k): v for k, v in data.items() if str(k).isdigit()}
    except Exception as e:
        print(f"❌ 데이터 로드 중 오류 발생 (초기화 진행): {e}")
        return {}

def save_settings(settings):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        data_to_save = {str(k): v for k, v in settings.items()}
        dir_name = os.path.dirname(DATA_FILE) or '.'
        with tempfile.NamedTemporaryFile('w', dir=dir_name, delete=False, encoding='utf-8') as tf:
            json.dump(data_to_save, tf, ensure_ascii=False, indent=4)
            temp_name = tf.name
        os.replace(temp_name, DATA_FILE)
    except Exception as e:
        print(f"❌ 데이터 저장 중 치명적 오류 발생: {e}")

GUILD_SETTINGS = load_settings()

def get_gs(guild_id: int) -> dict:
    return GUILD_SETTINGS.setdefault(guild_id, {})

_GUILD_LOCKS = {}

def get_lock(guild_id: int) -> asyncio.Lock:
    return _GUILD_LOCKS.setdefault(guild_id, asyncio.Lock())

class NattoBot(commands.Bot):
    async def setup_hook(self):
        self.add_view(SoriHamOpenView())
        self.add_view(RequestOpenView())
        self.add_view(SoriHamCloseView())
        self.add_view(ReportDecisionView())
        self.add_view(EventView())
        await self.tree.sync()

bot = NattoBot(command_prefix="!", intents=intents)

# ================= [ 공통 헬퍼 ] =================
KST = datetime.timezone(datetime.timedelta(hours=9))

def format_kst(dt: datetime.datetime) -> str:
    return dt.astimezone(KST).strftime("%Y년 %m월 %d일 %H:%M")

def format_member_name(member: discord.Member) -> str:
    server_nick = member.display_name
    original_nick = member.global_name or member.name
    def clean(text: str) -> str:
        return discord.utils.escape_mentions(discord.utils.escape_markdown(text))
    if server_nick == original_nick:
        return clean(server_nick)
    return f"{clean(server_nick)} ({clean(original_nick)})"

def josa(word: str, with_final: str, without_final: str) -> str:
    last = word.strip()[-1:]
    if "가" <= last <= "힣":
        return with_final if (ord(last) - 0xAC00) % 28 != 0 else without_final
    return without_final

def safe_text(text: str) -> str:
    return discord.utils.escape_mentions(discord.utils.escape_markdown(text))

admin_only = app_commands.checks.has_permissions(administrator=True)

async def send_temp(interaction: discord.Interaction, content: str, *, delete_after: float = 5, **kwargs):
    """followup 메시지를 보내고 잠시 뒤 지웁니다. (followup.send 는 delete_after 를 지원하지 않습니다)"""
    message = await interaction.followup.send(content, wait=True, **kwargs)
    try:
        await message.delete(delay=delete_after)
    except discord.HTTPException:
        pass

# ---------- ✅/❌ 확인 버튼 ----------
CONFIRM_TIMEOUT = 60

async def confirm_by_reaction(interaction: discord.Interaction, warn_text: str, action: str) -> bool:
    class ConfirmView(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=CONFIRM_TIMEOUT)
            self.value = None

        async def interaction_check(self, button_interaction: discord.Interaction) -> bool:
            if button_interaction.user.id != interaction.user.id:
                await button_interaction.response.send_message(
                    "이 확인 버튼은 명령어를 실행한 사람만 사용할 수 있습니다.", ephemeral=True
                )
                return False
            return True

        @discord.ui.button(label="진행", style=discord.ButtonStyle.secondary, emoji="✅")
        async def confirm(self, button_interaction: discord.Interaction, button: discord.ui.Button):
            self.value = True
            await button_interaction.response.defer()
            self.stop()

        @discord.ui.button(label="취소", style=discord.ButtonStyle.secondary, emoji="❌")
        async def cancel(self, button_interaction: discord.Interaction, button: discord.ui.Button):
            self.value = False
            await button_interaction.response.defer()
            self.stop()

    view = ConfirmView()
    await interaction.response.send_message(warn_text, view=view)
    try:
        await view.wait()
    except Exception as exc:
        print(f"확인 버튼 처리 오류: {exc}")
        return False

    try:
        await interaction.edit_original_response(view=None)
    except discord.HTTPException:
        pass

    if view.value is True:
        return True
    if view.value is False:
        try:
            await send_temp(interaction, f"🚫 **{action}**{josa(action, '이', '가')} 취소되었습니다.", ephemeral=True, delete_after=5)
        except discord.HTTPException:
            pass
        return False
    try:
        await send_temp(interaction, f"⏰ 시간 초과로 **{action}**{josa(action, '이', '가')} 취소되었습니다.", ephemeral=True, delete_after=5)
    except discord.HTTPException:
        pass
    return False

def _grantable(perms: discord.Permissions, *names: str) -> discord.PermissionOverwrite:
    return discord.PermissionOverwrite(**{n: True for n in names if getattr(perms, n, False)})

_VIEWER_PERMS = ("view_channel", "send_messages", "read_message_history", "attach_files", "embed_links")

# ====================================================================
# 🔨 경고(타임아웃 누적) 시스템
#   경고1~5 = N일 타임아웃 + 경고N 역할 부여, 6번째 경고 = 영구 차단
# ====================================================================
async def send_punish_log(guild: discord.Guild, embed: discord.Embed = None, content: str = None):
    log_channel = guild.get_channel(WARNING_LOG_CHANNEL_ID)
    if log_channel:
        try:
            await log_channel.send(content=content, embed=embed)
        except discord.HTTPException:
            pass

async def punish_user(guild: discord.Guild, member: discord.Member, reason: str, punisher: str = "시스템 자동 검열") -> bool:
    """경고를 누적합니다. 1~5회는 N일 타임아웃 + 경고N 역할, 6회째에 영구 차단합니다."""
    if not guild or not member or not guild.me:
        return False

    if member.bot or member.id == guild.owner_id or member.top_role >= guild.me.top_role:
        embed = discord.Embed(title="❌ 경고 권한 실패", color=discord.Color.dark_red())
        embed.description = f"{member.mention}님은 봇의 역할 순위 또는 대상 조건 때문에 경고할 수 없습니다."
        await send_punish_log(guild, embed=embed)
        return False

    current_count = 0
    roles_to_remove = []
    for role in member.roles:
        match = re.fullmatch(r"경고(\d+)", role.name)
        if match:
            count = int(match.group(1))
            current_count = max(current_count, count)
            roles_to_remove.append(role)
    current_count += 1

    try:
        if current_count > WARNING_FORGIVE_COUNT:
            await member.ban(reason=f"경고 {current_count}회 누적 (최대 {WARNING_FORGIVE_COUNT}회 용서): {reason}"[:512])
            embed = discord.Embed(title="🚨 경고 누적에 따른 영구 차단", color=discord.Color.red(), timestamp=discord.utils.utcnow())
            embed.add_field(name="대상자", value=f"{member.mention} ({member.name})", inline=True)
            embed.add_field(name="집행자", value=str(punisher), inline=True)
            embed.add_field(name="누적 경고", value=f"{current_count}회 (최대 {WARNING_FORGIVE_COUNT}회 용서)", inline=True)
            embed.add_field(name="최종 사유", value=reason[:1024], inline=False)
            embed.add_field(name="안내", value="추후 `/추방해제`에서 다시 선택해 데려올 수 있습니다.", inline=False)
            await send_punish_log(guild, embed=embed)
            return True

        timeout_days = current_count
        await member.edit(
            timed_out_until=discord.utils.utcnow() + datetime.timedelta(days=timeout_days),
            reason=f"경고 {current_count}회 ({timeout_days}일 타임아웃): {reason}"[:512],
        )
        if roles_to_remove:
            await member.remove_roles(*roles_to_remove, reason="경고 단계 갱신")
        role_name = f"경고{current_count}"
        role = discord.utils.get(guild.roles, name=role_name)
        if not role:
            role = await guild.create_role(name=role_name, reason="경고 시스템 자동 생성")
        await member.add_roles(role, reason="경고 단계 갱신")

        embed = discord.Embed(title="⚠️ 유저 경고 알림", color=discord.Color.orange(), timestamp=discord.utils.utcnow())
        embed.add_field(name="대상자", value=f"{member.mention} ({member.name})", inline=True)
        embed.add_field(name="집행자", value=str(punisher), inline=True)
        embed.add_field(name="경고 단계", value=f"**{role_name}** ({current_count}/{WARNING_FORGIVE_COUNT})", inline=True)
        embed.add_field(name="타임아웃", value=f"{timeout_days}일", inline=True)
        embed.add_field(name="경고 사유", value=reason[:1024], inline=False)
        await send_punish_log(guild, embed=embed)
        return True
    except discord.Forbidden:
        await send_punish_log(guild, content=f"❌ **경고 권한 부족:** {member.mention}에게 조치를 할 권한이 없습니다. 봇 역할 순위를 확인해 주세요.")
        return False
    except discord.HTTPException as exc:
        await send_punish_log(guild, content=f"❌ **경고 실행 실패:** `{str(exc)[:500]}`")
        return False

@app_commands.describe(멤버="경고할 멤버를 선택하세요.", 사유="경고 사유를 입력하세요.")
@app_commands.default_permissions(moderate_members=True)
@app_commands.guild_only()
@app_commands.checks.has_permissions(moderate_members=True)
async def manual_punish_cb(interaction: discord.Interaction, 멤버: discord.Member, 사유: str = "관리자 수동 경고"):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    display = format_member_name(멤버)
    if 멤버.top_role >= guild.me.top_role:
        await send_temp(interaction, f"❌ **경고 실패:** {display} (봇 역할 순위를 확인해 주세요.)", delete_after=5)
        return
    ok = await punish_user(guild, 멤버, 사유, str(interaction.user.name))
    if ok:
        await send_temp(interaction, f"✅ **경고 완료:** {display}", delete_after=5)
    else:
        await send_temp(interaction, f"❌ **경고 실패:** {display} (조치 실행 실패)", delete_after=5)

@app_commands.describe(멤버="경고를 삭제할 멤버를 선택하세요.", 사유="경고 삭제 사유를 입력하세요.")
@app_commands.default_permissions(moderate_members=True)
@app_commands.guild_only()
@app_commands.checks.has_permissions(moderate_members=True)
async def clear_punish_cb(interaction: discord.Interaction, 멤버: discord.Member, 사유: str = "관리자 수동 경고 삭제"):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    log_channel = guild.get_channel(WARNING_LOG_CHANNEL_ID)

    if 멤버.top_role >= guild.me.top_role:
        await send_temp(interaction, "❌ 대상 유저의 서열이 봇보다 높거나 같아 경고를 삭제할 수 없습니다.", delete_after=5)
        return
    try:
        await 멤버.edit(timed_out_until=None, reason=f"경고 삭제: {사유}"[:512])
        current_count = 0
        roles_to_remove = []
        for r in 멤버.roles:
            match = re.fullmatch(r"경고(\d+)", r.name)
            if match:
                current_count = max(current_count, int(match.group(1)))
                roles_to_remove.append(r)
        if roles_to_remove:
            await 멤버.remove_roles(*roles_to_remove)
        next_count = max(0, current_count - 1)
        action_description = "대상자의 타임아웃 해제 및 경고 누적 단계를 초기화했습니다."
        if next_count > 0:
            new_role_name = f"경고{next_count}"
            role = discord.utils.get(guild.roles, name=new_role_name)
            if not role:
                role = await guild.create_role(name=new_role_name)
            await 멤버.add_roles(role)
            action_description = f"타임아웃을 해제하고 경고 스택을 1단계 격하했습니다. (**경고{current_count}** ➡️ **{new_role_name}**)"
        if log_channel:
            embed = discord.Embed(title="🔓 유저 경고 감면 및 복구 리포트", color=discord.Color.green(), timestamp=discord.utils.utcnow())
            embed.add_field(name="👤 대상자", value=f"{멤버.mention} ({멤버.name})", inline=True)
            embed.add_field(name="🔨 실행 관리자", value=str(interaction.user.name), inline=True)
            embed.description = action_description
            embed.add_field(name="📝 경고 삭제 사유", value=safe_text(사유)[:1024], inline=False)
            await log_channel.send(embed=embed)
        await send_temp(interaction, f"🔓 {format_member_name(멤버)} 유저의 경고 삭제를 완료했습니다.\n📝 사유: {safe_text(사유)}", delete_after=5)
    except discord.Forbidden:
        await send_temp(interaction, "❌ 봇의 권한 등급(서열)이 멤버 권한보다 낮아 조치를 거부당했습니다.", delete_after=5)
    except Exception as e:
        await send_temp(interaction, f"❌ 예외 에러 발생: {e}", delete_after=5)

# ---------- 추방 = 영구 차단(밴) ----------
@app_commands.describe(멤버="추방(영구 차단)할 멤버를 선택하세요.", 사유="추방 사유를 입력하세요.")
@app_commands.default_permissions(ban_members=True)
@app_commands.guild_only()
@app_commands.checks.has_permissions(ban_members=True)
async def ban_member_cb(interaction: discord.Interaction, 멤버: discord.Member, 사유: str = "관리자 수동 추방"):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    display = format_member_name(멤버)

    if 멤버.id == interaction.user.id:
        await interaction.followup.send("❌ 자기 자신은 추방할 수 없습니다.")
        return
    if 멤버.id == guild.me.id:
        await interaction.followup.send("❌ 봇 자신은 추방할 수 없습니다.")
        return
    if 멤버.id == guild.owner_id:
        await interaction.followup.send("❌ 서버 소유자는 추방할 수 없습니다.")
        return
    if 멤버.top_role >= guild.me.top_role:
        await interaction.followup.send(f"❌ **추방 실패:** {display}\n봇의 역할 순위가 대상보다 낮거나 같습니다.")
        return
    if interaction.user.id != guild.owner_id and 멤버.top_role >= interaction.user.top_role:
        await interaction.followup.send("❌ 자신과 같거나 더 높은 역할을 가진 멤버는 추방할 수 없습니다.")
        return

    try:
        await guild.ban(멤버, reason=f"{사유} (집행자: {interaction.user.name})"[:512])
    except discord.Forbidden:
        await interaction.followup.send(f"❌ **추방 실패:** {display}\n봇에게 '멤버 차단하기' 권한이 없거나 역할 순위가 부족합니다.")
        return
    except discord.HTTPException as e:
        await interaction.followup.send(f"❌ **추방 실패:** {display}\n`{e}`")
        return

    safe_reason = discord.utils.escape_mentions(사유)
    await send_temp(interaction, f"🔨 **추방(영구 차단) 완료:** {display}\n📝 **사유:** {safe_reason}\n다시 들어오려면 `/추방해제` 가 필요합니다.", delete_after=5)

    embed = discord.Embed(title="🔨 유저 추방(영구 차단) 알림", color=discord.Color.red(), timestamp=discord.utils.utcnow())
    embed.add_field(name="👤 대상자", value=f"{멤버.mention} ({멤버.name})", inline=True)
    embed.add_field(name="🔨 집행자", value=str(interaction.user.name), inline=True)
    embed.add_field(name="💬 추방 사유", value=safe_reason[:1024], inline=False)
    await send_punish_log(guild, embed=embed)

# ---------- 추방해제: 차단 목록에서 선택 ----------
class UnbanConfirmView(discord.ui.View):
    def __init__(self, invoker_id: int, user: discord.User, reason: str, created_at: datetime.datetime):
        super().__init__(timeout=60)
        self.invoker_id = invoker_id
        self.user = user
        self.reason = reason
        self.created_at = created_at
        self.message_interaction = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message("이 확인 버튼은 명령어를 실행한 관리자만 사용할 수 있습니다.", ephemeral=True, delete_after=5)
            return False
        return True

    @discord.ui.button(label="동의", emoji="✅", style=discord.ButtonStyle.secondary)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        user = self.user
        stamp = discord.utils.utcnow()
        embed = discord.Embed(title="🔓 유저 추방 해제 알림", color=discord.Color.green(), timestamp=stamp)
        embed.add_field(name="👤 대상자", value=f"{user} (`{user.id}`)", inline=False)
        embed.add_field(name="🗓️ 계정 생성", value=format_kst(user.created_at), inline=False)
        embed.add_field(name="🔨 해제 관리자", value=interaction.user.mention, inline=True)
        embed.add_field(name="🕒 해제 일시", value=format_kst(stamp), inline=False)
        embed.add_field(name="📝 해제 사유", value=safe_text(self.reason)[:1024], inline=False)
        if user.display_avatar:
            embed.set_thumbnail(url=user.display_avatar.url)
        try:
            await guild.unban(user, reason=f"{self.reason} (집행자: {interaction.user})"[:512])
        except discord.NotFound:
            await interaction.response.edit_message(content="⚠️ 해당 사용자는 이미 차단 목록에 없습니다.", embed=None, view=None)
            self.stop(); return
        except discord.Forbidden:
            await interaction.response.edit_message(content="❌ 봇에게 차단 해제 권한이 없어 처리하지 못했습니다.", embed=None, view=None)
            self.stop(); return
        except discord.HTTPException as exc:
            await interaction.response.edit_message(content=f"❌ 차단 해제 중 오류가 발생했습니다: `{exc}`", embed=None, view=None)
            self.stop(); return

        dm_ok = True
        try:
            await user.send(embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            dm_ok = False
        await send_punish_log(guild, embed=embed)
        suffix = "해제 안내 DM도 발송했습니다." if dm_ok else "⚠️ 대상자가 DM을 받을 수 없어 개인 메시지는 전달하지 못했습니다."
        await interaction.response.edit_message(content=f"✅ **{user}** 님의 차단을 해제했습니다.\n{suffix}", embed=embed, view=None)
        self.stop()
        try:
            await asyncio.sleep(5)
            await interaction.delete_original_response()
        except discord.HTTPException:
            pass

    @discord.ui.button(label="취소", emoji="❌", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="❎ 추방 해제를 취소했습니다.", embed=None, view=None)
        self.stop()
        try:
            await asyncio.sleep(5)
            await interaction.delete_original_response()
        except discord.HTTPException:
            pass

    async def on_timeout(self):
        if self.message_interaction:
            try:
                await self.message_interaction.edit_original_response(content="⏰ 확인 시간이 만료되었습니다. 다시 `/추방해제`를 실행해 주세요.", embed=None, view=None)
                await asyncio.sleep(5)
                await self.message_interaction.delete_original_response()
            except discord.HTTPException:
                pass

class UnbanReasonModal(discord.ui.Modal):
    def __init__(self, invoker_id: int, user: discord.User):
        super().__init__(title="추방 해제 사유", timeout=180)
        self.invoker_id = invoker_id
        self.user = user
        self.reason_input = discord.ui.TextInput(label="해제 사유", style=discord.TextStyle.paragraph, required=True, max_length=900, placeholder="차단을 해제하는 이유를 입력하세요.")
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message("명령어를 실행한 관리자만 진행할 수 있습니다.", ephemeral=True, delete_after=5)
            return
        user = self.user
        embed = discord.Embed(title="🔎 추방 해제 최종 확인", description=f"**{user}** 님의 차단을 해제할까요?", color=discord.Color.orange())
        embed.add_field(name="👤 대상자", value=f"{user} (`{user.id}`)", inline=False)
        embed.add_field(name="🗓️ 계정 생성", value=format_kst(user.created_at), inline=False)
        embed.add_field(name="📝 해제 사유", value=safe_text(self.reason_input.value)[:1024], inline=False)
        if user.display_avatar:
            embed.set_thumbnail(url=user.display_avatar.url)
        view = UnbanConfirmView(self.invoker_id, user, self.reason_input.value.strip(), user.created_at)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        view.message_interaction = interaction

class UnbanView(discord.ui.View):
    PAGE_SIZE = 25
    def __init__(self, invoker_id: int, entries: list):
        super().__init__(timeout=180)
        self.invoker_id, self.entries, self.page = invoker_id, entries, 0
        self.message_interaction = None
        self.message = None
        self._render()
    @property
    def last_page(self):
        return max(0, (len(self.entries)-1)//self.PAGE_SIZE)
    def make_embed(self):
        embed = discord.Embed(title="🔓 추방 해제", description=f"차단된 사용자 **{len(self.entries)}명**\n해제할 사용자를 선택하세요. 선택 후 사유 입력과 최종 확인을 진행합니다.", color=discord.Color.green())
        embed.set_footer(text=f"{self.page+1} / {self.last_page+1} 페이지")
        return embed
    def _render(self):
        self.clear_items(); chunk=self.entries[self.page*self.PAGE_SIZE:(self.page+1)*self.PAGE_SIZE]
        select=discord.ui.Select(placeholder="해제할 사용자를 선택하세요", options=[discord.SelectOption(label=e["label"][:100], value=str(e["id"]), description=e["desc"][:100]) for e in chunk])
        select.callback=self.on_select; self.add_item(select)
        if self.last_page:
            prev=discord.ui.Button(label="◀ 이전", style=discord.ButtonStyle.secondary, disabled=self.page==0, row=1)
            nxt=discord.ui.Button(label="다음 ▶", style=discord.ButtonStyle.secondary, disabled=self.page>=self.last_page, row=1)
            prev.callback=self.on_prev; nxt.callback=self.on_next; self.add_item(prev); self.add_item(nxt)
    async def interaction_check(self, interaction):
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message("명령어를 실행한 본인만 선택할 수 있습니다.", ephemeral=True, delete_after=5); return False
        return True
    async def on_prev(self, interaction):
        self.page=max(0,self.page-1); self._render(); await interaction.response.edit_message(embed=self.make_embed(),view=self)
    async def on_next(self, interaction):
        self.page=min(self.last_page,self.page+1); self._render(); await interaction.response.edit_message(embed=self.make_embed(),view=self)
    async def on_select(self, interaction):
        uid=int(interaction.data["values"][0]); entry=next(e for e in self.entries if e["id"]==uid)
        await interaction.response.send_modal(UnbanReasonModal(self.invoker_id, entry["user"]))
    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(content="⏰ 선택 시간이 만료되었습니다. 다시 `/추방해제`를 실행해 주세요.", embed=None, view=None)
                await asyncio.sleep(5)
                await self.message.delete()
            except discord.HTTPException:
                pass

@app_commands.default_permissions(ban_members=True)
@app_commands.guild_only()
@app_commands.checks.has_permissions(ban_members=True)
async def unban_member_cb(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    try:
        bans = [entry async for entry in guild.bans(limit=None)]
    except discord.Forbidden:
        await send_temp(interaction, "❌ 봇에게 '멤버 차단하기' 권한이 없어 차단 목록을 불러올 수 없습니다.", delete_after=5)
        return
    except discord.HTTPException as e:
        await send_temp(interaction, f"❌ 차단 목록을 불러오지 못했습니다: `{e}`", delete_after=5)
        return

    if not bans:
        await send_temp(interaction, "✅ 이 서버에는 차단된 유저가 없습니다.", delete_after=5)
        return

    entries = []
    for be in bans:
        u = be.user
        shown = u.global_name or u.name
        label = f"{shown} ({u.name})" if shown != u.name else u.name
        reason = (be.reason or "사유 없음").replace("\n", " ")
        entries.append({"id": u.id, "label": label, "desc": f"ID {u.id} · {reason}", "user": u})
    entries.sort(key=lambda e: e["label"].lower())

    view = UnbanView(interaction.user.id, entries)
    view.message = await interaction.followup.send(embed=view.make_embed(), view=view, wait=True, ephemeral=True)

# ====================================================================
# 🧹 /청소 (채널을 동일 설정으로 재생성해 메시지를 비움. 고정 메시지/포스트는 복원)
# ====================================================================
RUNNING_CLEANS = set()

def _channel_kind(channel):
    if isinstance(channel, discord.CategoryChannel):
        return "category"
    if hasattr(discord, "ForumChannel") and isinstance(channel, discord.ForumChannel):
        return "forum"
    if hasattr(discord, "StageChannel") and isinstance(channel, discord.StageChannel):
        return "stage"
    if hasattr(discord, "NewsChannel") and isinstance(channel, discord.NewsChannel):
        return "news"
    if isinstance(channel, discord.TextChannel):
        return "text"
    if isinstance(channel, discord.VoiceChannel):
        return "voice"
    return None

async def _snapshot_message(message, guild):
    files = []
    for attachment in message.attachments:
        limit = getattr(guild, "filesize_limit", 8 * 1024 * 1024)
        if attachment.size > limit:
            raise RuntimeError(f"첨부파일 '{attachment.filename}'이 서버 업로드 제한({limit}바이트)을 초과합니다.")
        data = await attachment.read()
        files.append({"filename": attachment.filename, "description": getattr(attachment, "description", None), "data": data, "spoiler": attachment.is_spoiler()})
    return {"content": message.content or None, "embeds": [embed.to_dict() for embed in message.embeds], "files": files,
            "was_pinned": bool(getattr(message, "pinned", False)), "created_at": message.created_at}

async def _send_message_snapshot(destination, snapshot, *, pin=False):
    files = [discord.File(io.BytesIO(item["data"]), filename=item["filename"], description=item["description"], spoiler=item["spoiler"]) for item in snapshot.get("files", [])]
    embeds = [discord.Embed.from_dict(item) for item in snapshot.get("embeds", [])[:10]]
    content = snapshot.get("content")
    if not content and not embeds and not files:
        content = "‎"
    try:
        message = await destination.send(content=content, embeds=embeds, files=files, allowed_mentions=discord.AllowedMentions.none())
    except Exception:
        for file in files:
            try: file.close()
            except Exception: pass
        raise
    if pin:
        await message.pin(reason="나또봇 채널 청소: 기존 고정 메시지 복원")
    return message

async def _get_forum_threads(forum):
    threads = {thread.id: thread for thread in getattr(forum, "threads", [])}
    try:
        async for thread in forum.archived_threads(limit=None):
            threads[thread.id] = thread
    except discord.HTTPException as exc:
        raise RuntimeError(f"포럼 게시글 목록을 읽지 못했습니다: {exc}") from exc
    return list(threads.values())

async def _snapshot_forum_posts(forum, guild):
    posts = []
    for thread in await _get_forum_threads(forum):
        try:
            pinned = await thread.pins()
        except discord.HTTPException as exc:
            raise RuntimeError(f"포럼 게시글 '{thread.name}'의 고정 메시지를 읽지 못했습니다: {exc}") from exc
        flags = getattr(thread, "flags", None)
        thread_is_pinned = bool(getattr(thread, "pinned", False) or getattr(flags, "pinned", False))
        if not pinned and not thread_is_pinned:
            continue
        try:
            starter = await thread.fetch_message(thread.id)
        except discord.HTTPException as exc:
            raise RuntimeError(f"포럼 게시글 '{thread.name}'의 원본 게시글을 읽지 못했습니다: {exc}") from exc
        starter_snapshot = await _snapshot_message(starter, guild)
        pinned_ids = {message.id for message in pinned}
        replies = []
        for message in sorted(pinned, key=lambda m: m.created_at):
            if message.id == starter.id:
                continue
            snap = await _snapshot_message(message, guild)
            snap["was_pinned"] = True
            replies.append(snap)
        posts.append({"name": thread.name, "starter": starter_snapshot, "starter_pinned": starter.id in pinned_ids,
                      "thread_pinned": thread_is_pinned, "replies": replies,
                      "tag_names": [tag.name for tag in getattr(thread, "applied_tags", [])],
                      "auto_archive_duration": getattr(thread, "auto_archive_duration", 1440), "locked": bool(getattr(thread, "locked", False))})
    return posts

async def _snapshot_channel(channel, guild):
    kind = _channel_kind(channel)
    if kind is None:
        raise RuntimeError(f"지원하지 않는 채널 유형({getattr(channel, 'type', '알 수 없음')}): '{getattr(channel, 'name', '알 수 없음')}'. 안전을 위해 아무 채널도 삭제하지 않았습니다.")
    snap = {"old": channel, "id": channel.id, "name": channel.name, "kind": kind, "position": getattr(channel, "position", 0),
            "category_id": getattr(getattr(channel, "category", None), "id", None), "overwrites": dict(getattr(channel, "overwrites", {})),
            "permissions_synced": bool(getattr(channel, "permissions_synced", False))}
    if kind in ("text", "news"):
        snap.update({"topic": getattr(channel, "topic", None), "slowmode_delay": getattr(channel, "slowmode_delay", 0),
                     "nsfw": getattr(channel, "nsfw", False), "default_auto_archive_duration": getattr(channel, "default_auto_archive_duration", 1440),
                     "default_thread_slowmode_delay": getattr(channel, "default_thread_slowmode_delay", 0)})
        pins = await channel.pins()
        snap["pins"] = [await _snapshot_message(message, guild) for message in sorted(pins, key=lambda m: m.created_at)]
    elif kind == "forum":
        snap.update({"topic": getattr(channel, "topic", None), "slowmode_delay": getattr(channel, "slowmode_delay", 0),
                     "nsfw": getattr(channel, "nsfw", False), "default_auto_archive_duration": getattr(channel, "default_auto_archive_duration", 1440),
                     "default_thread_slowmode_delay": getattr(channel, "default_thread_slowmode_delay", 0), "sort_order": getattr(channel, "sort_order", None),
                     "layout": getattr(channel, "layout", None), "available_tags": list(getattr(channel, "available_tags", [])),
                     "forum_posts": await _snapshot_forum_posts(channel, guild)})
    elif kind in ("voice", "stage"):
        snap.update({"bitrate": getattr(channel, "bitrate", None), "user_limit": getattr(channel, "user_limit", 0),
                     "rtc_region": getattr(channel, "rtc_region", None), "video_quality_mode": getattr(channel, "video_quality_mode", None)})
    return snap

def _clone_forum_tags(tags):
    cloned = []
    for tag in tags:
        kwargs = {"name": tag.name, "moderated": getattr(tag, "moderated", False)}
        emoji = getattr(tag, "emoji", None)
        if emoji is not None:
            kwargs["emoji"] = emoji
        cloned.append(discord.ForumTag(**kwargs))
    return cloned

async def _create_channel_copy(guild, snap, category=None):
    kind = snap["kind"]; name = snap["name"]; overwrites = snap["overwrites"]
    reason = "나또봇 채널 청소: 기존 채널 설정 복원"
    if kind == "category":
        new_channel = await guild.create_category(name, overwrites=overwrites, reason=reason)
    elif kind in ("text", "news"):
        new_channel = await guild.create_text_channel(name, category=category, overwrites=overwrites, topic=snap.get("topic"),
                                                        slowmode_delay=snap.get("slowmode_delay", 0), nsfw=snap.get("nsfw", False),
                                                        default_auto_archive_duration=snap.get("default_auto_archive_duration", 1440),
                                                        default_thread_slowmode_delay=snap.get("default_thread_slowmode_delay", 0), news=(kind == "news"), reason=reason)
    elif kind == "voice":
        kwargs = {"category": category, "overwrites": overwrites, "user_limit": snap.get("user_limit", 0), "reason": reason}
        if snap.get("bitrate") is not None: kwargs["bitrate"] = snap["bitrate"]
        if snap.get("rtc_region") is not None: kwargs["rtc_region"] = snap["rtc_region"]
        if snap.get("video_quality_mode") is not None: kwargs["video_quality_mode"] = snap["video_quality_mode"]
        new_channel = await guild.create_voice_channel(name, **kwargs)
    elif kind == "stage":
        kwargs = {"category": category, "overwrites": overwrites, "user_limit": snap.get("user_limit", 0), "reason": reason}
        if snap.get("bitrate") is not None: kwargs["bitrate"] = snap["bitrate"]
        if snap.get("rtc_region") is not None: kwargs["rtc_region"] = snap["rtc_region"]
        if snap.get("video_quality_mode") is not None: kwargs["video_quality_mode"] = snap["video_quality_mode"]
        new_channel = await guild.create_stage_channel(name, **kwargs)
    elif kind == "forum":
        kwargs = {"category": category, "overwrites": overwrites, "topic": snap.get("topic"), "slowmode_delay": snap.get("slowmode_delay", 0),
                  "nsfw": snap.get("nsfw", False), "default_auto_archive_duration": snap.get("default_auto_archive_duration", 1440),
                  "default_thread_slowmode_delay": snap.get("default_thread_slowmode_delay", 0), "available_tags": _clone_forum_tags(snap.get("available_tags", [])), "reason": reason}
        if snap.get("sort_order") is not None: kwargs["sort_order"] = snap["sort_order"]
        if snap.get("layout") is not None: kwargs["layout"] = snap["layout"]
        new_channel = await guild.create_forum_channel(name, **kwargs)
    else:
        raise RuntimeError(f"지원하지 않는 채널 유형: {kind}")
    if snap.get("permissions_synced") and category is not None:
        await new_channel.edit(sync_permissions=True, reason=reason)
    return new_channel

async def _restore_forum_posts(new_forum, posts):
    restored = 0
    tags_by_name = {tag.name: tag for tag in getattr(new_forum, "available_tags", [])}
    for post in posts:
        starter = post["starter"]
        files = [discord.File(io.BytesIO(item["data"]), filename=item["filename"], description=item["description"], spoiler=item["spoiler"]) for item in starter.get("files", [])]
        embeds = [discord.Embed.from_dict(item) for item in starter.get("embeds", [])[:10]]
        kwargs = {"name": post["name"], "content": starter.get("content") or "‎", "embeds": embeds, "files": files,
                  "applied_tags": [tags_by_name[name] for name in post.get("tag_names", []) if name in tags_by_name],
                  "auto_archive_duration": post.get("auto_archive_duration", 1440), "allowed_mentions": discord.AllowedMentions.none(),
                  "reason": "나또봇 채널 청소: 기존 포럼 게시글 복원"}
        created = await new_forum.create_thread(**kwargs)
        new_thread = getattr(created, "thread", created)
        starter_message = getattr(created, "message", None)
        if starter_message is None:
            starter_message = await new_thread.fetch_message(new_thread.id)
        if post.get("starter_pinned"):
            await starter_message.pin(reason="나또봇 채널 청소: 고정 포스트 복원")
        if post.get("thread_pinned"):
            try: await new_thread.edit(pinned=True, reason="나또봇 채널 청소: 고정 포스트 복원")
            except (discord.HTTPException, TypeError): pass
        for reply in post.get("replies", []):
            await _send_message_snapshot(new_thread, reply, pin=True)
        if post.get("locked"):
            try: await new_thread.edit(locked=True, archived=True, reason="나또봇 채널 청소: 게시글 상태 복원")
            except discord.HTTPException: pass
        restored += 1
    return restored

async def _restore_channel_pins(new_channel, snap):
    restored = 0
    if snap["kind"] in ("text", "news"):
        for message_snapshot in snap.get("pins", []):
            await _send_message_snapshot(new_channel, message_snapshot, pin=True)
            restored += 1
    elif snap["kind"] == "forum":
        restored += await _restore_forum_posts(new_channel, snap.get("forum_posts", []))
    return restored

async def _recreate_one_channel(interaction, channel):
    guild = interaction.guild
    if _channel_kind(channel) is None or _channel_kind(channel) == "category":
        raise RuntimeError("텍스트/공지/음성/스테이지/포럼 채널에서만 /청소를 사용할 수 있습니다.")
    if not guild.me.guild_permissions.manage_channels:
        raise RuntimeError("봇에게 채널 관리 권한이 필요합니다.")
    if not channel.permissions_for(guild.me).manage_channels:
        raise RuntimeError("봇에게 이 채널의 채널 관리 권한이 없습니다.")
    snap = await _snapshot_channel(channel, guild)
    category = channel.category
    new_channel = None
    try:
        new_channel = await _create_channel_copy(guild, snap, category=category)
        await _restore_channel_pins(new_channel, snap)
        await channel.delete(reason=f"/청소 (집행자: {interaction.user})")
        try:
            await new_channel.edit(position=snap["position"], reason="나또봇 채널 청소: 채널 순서 복원")
        except discord.HTTPException:
            pass
        return new_channel
    except Exception:
        if new_channel is not None and channel.id in {c.id for c in guild.channels}:
            try: await new_channel.delete(reason="나또봇 청소 취소: 복원 실패")
            except discord.HTTPException: pass
        raise

@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@admin_only
async def clean_channel_cb(interaction: discord.Interaction):
    channel = interaction.channel
    guild = interaction.guild
    if guild.id in RUNNING_CLEANS:
        await interaction.response.send_message("⏳ 이 서버에서 이미 청소가 진행 중입니다. 끝난 뒤 다시 시도해 주세요.", ephemeral=True)
        return
    if not isinstance(channel, (discord.TextChannel, discord.VoiceChannel, discord.StageChannel)) and not (hasattr(discord, "ForumChannel") and isinstance(channel, discord.ForumChannel)):
        await interaction.response.send_message("❌ 일반 채널·공지 채널·음성·스테이지·포럼 채널에서만 사용할 수 있습니다.", ephemeral=True)
        return
    warn_text = (f"🧹 **경고: 채널 청소**\n{interaction.user.mention}님, {channel.mention} 채널을 같은 설정으로 새로 만들고 기존 채널을 삭제합니다.\n"
                 f"채널 권한·설정·위치와 고정 메시지/고정 포스트는 그대로 복원되며, 일반 메시지는 복원되지 않습니다.\n"
                 f"⚠️ 이 봇의 고정 채널(가이드/인증/입퇴장/마음의소리/경고알람/이벤트)을 청소하면 채널 ID가 바뀌어 해당 기능이 멈출 수 있습니다.\n\n"
                 f"✅ 진행 / ❌ 취소 (본인만 선택 가능, {CONFIRM_TIMEOUT}초 후 자동 취소)")
    if not await confirm_by_reaction(interaction, warn_text, "청소"):
        return
    RUNNING_CLEANS.add(guild.id)
    try:
        new_channel = await _recreate_one_channel(interaction, channel)
        await send_temp(interaction, f"✅ **청소 완료:** {new_channel.mention}\n채널 설정과 고정 메시지/포스트를 복원했습니다. 일반 메시지는 복원하지 않았습니다.", ephemeral=True, delete_after=5)
    except Exception as exc:
        await send_temp(interaction, f"❌ 청소에 실패했습니다. 기존 채널이 남아 있는지 확인해 주세요.\n`{str(exc)[:1200]}`", ephemeral=True, delete_after=5)
    finally:
        RUNNING_CLEANS.discard(guild.id)

@app_commands.describe(대상="역할을 지급할 멤버", 역할="지급할 역할")
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_roles=True)
async def give_role_cb(interaction: discord.Interaction, 대상: discord.Member, 역할: discord.Role):
    if 역할 >= interaction.guild.me.top_role:
        await interaction.response.send_message("❌ 봇보다 높거나 같은 역할은 지급할 수 없습니다.", ephemeral=True); return
    try:
        await 대상.add_roles(역할, reason=f"/역할지급 실행자: {interaction.user}")
        await interaction.response.send_message(f"✅ {대상.mention}님에게 {역할.mention} 역할을 지급했습니다.", ephemeral=True)
    except discord.Forbidden:
        await interaction.response.send_message("❌ 봇의 역할 순위 또는 권한이 부족합니다.", ephemeral=True)

# ====================================================================
# 🪪 인증
# ====================================================================
@app_commands.describe(유저="인증을 승인할 유저를 선택하세요.", 역할1="지급할 역할", 역할2="추가로 지급할 역할 (선택사항)")
@app_commands.default_permissions(manage_roles=True)
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_roles=True)
async def approve_user_cb(interaction: discord.Interaction, 유저: discord.Member, 역할1: discord.Role, 역할2: discord.Role = None):
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    roles_to_add = [r for r in (역할1, 역할2) if r is not None]
    for r in roles_to_add:
        if r >= guild.me.top_role:
            await send_temp(interaction, f"❌ **{r.name}** 역할의 서열이 봇의 서열보다 높거나 같아 지급할 수 없습니다.", delete_after=5)
            return
    try:
        await 유저.add_roles(*roles_to_add, reason="관리자 인증 완료 승인")
        target_channel = guild.get_channel(AUTH_CHANNEL_ID) or interaction.channel
        if target_channel:
            done_embed = discord.Embed(title="인증이 성공적으로 완료 됐어요!", color=discord.Color.green(), timestamp=discord.utils.utcnow())
            done_embed.set_thumbnail(url=유저.display_avatar.url)
            done_embed.add_field(name="인증된 유저", value=유저.mention, inline=False)
            done_embed.add_field(name="부여받은 역할", value="\n".join(role.mention for role in roles_to_add), inline=False)
            await target_channel.send(embed=done_embed)
        await send_temp(interaction, f"✅ 인증이 완료되었습니다. 역할 {len(roles_to_add)}개를 지급했습니다.", delete_after=5)
    except discord.Forbidden:
        await send_temp(interaction, "❌ 봇의 서열(역할 순위)이 타겟 유저 또는 지급 역할보다 낮아 처리에 실패했습니다.", delete_after=5)

# ====================================================================
# 🌐 번역 (모든 멤버 사용 가능)
# ====================================================================
TRANSLATION_LANGUAGES = [
    app_commands.Choice(name="영어", value="en"),
    app_commands.Choice(name="일본어", value="ja"),
    app_commands.Choice(name="한국어", value="ko"),
]
TRANSLATION_LANGUAGE_NAMES = {"en": "영어", "ja": "일본어", "ko": "한국어"}

SLANG_MEANINGS = {
    "ty": "thank you", "thx": "thanks", "tx": "thanks", "gg": "good game",
    "ggs": "good games", "ggwp": "good game, well played", "wp": "well played",
    "ez": "easy", "ezz": "easy", "np": "no problem", "nvm": "never mind",
    "yw": "you're welcome", "pls": "please", "plz": "please", "brb": "be right back",
    "afk": "away from keyboard", "idk": "I don't know", "ikr": "I know, right",
    "imo": "in my opinion", "imho": "in my humble opinion", "tbh": "to be honest",
    "ngl": "not gonna lie", "btw": "by the way", "fyi": "for your information",
    "asap": "as soon as possible", "omg": "oh my god", "lol": "laughing out loud",
    "lmao": "that's hilarious", "smh": "shaking my head", "rn": "right now",
    "fr": "for real", "irl": "in real life", "wyd": "what are you doing",
    "wdym": "what do you mean", "wym": "what do you mean", "hbu": "how about you",
    "wbu": "what about you", "jk": "just kidding", "gl": "good luck", "hf": "have fun",
    "glhf": "good luck, have fun", "omw": "on my way", "ttyl": "talk to you later",
    "cya": "see you", "bc": "because", "u": "you", "ur": "your", "r": "are",
    "k": "okay", "kk": "okay",
}

def expand_slang(value: str) -> str:
    pattern = re.compile(r"(?<!\w)([A-Za-z]+(?:/[A-Za-z]+)?)(?!\w)")
    return pattern.sub(lambda m: SLANG_MEANINGS.get(m.group(1).lower(), m.group(1)), value)

async def translate_text(text_to_translate: str, language: str) -> str:
    expanded = expand_slang(text_to_translate)
    timeout = aiohttp.ClientTimeout(total=20)
    params = {"client": "gtx", "sl": "auto", "tl": language, "dt": "t", "q": expanded}
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get("https://translate.googleapis.com/translate_a/single", params=params) as response:
            response.raise_for_status()
            data = await response.json(content_type=None)
    translated = "".join(part[0] for part in (data[0] or []) if isinstance(part, list) and part and isinstance(part[0], str)).strip()
    if not translated:
        raise ValueError("번역 결과가 비어 있습니다.")
    return translated

@app_commands.choices(언어=TRANSLATION_LANGUAGES)
@app_commands.describe(언어="이후 내가 보내는 메시지를 번역할 언어를 선택하세요.")
@app_commands.guild_only()
async def translate_cb(interaction: discord.Interaction, 언어: app_commands.Choice[str]):
    gs = get_gs(interaction.guild.id)
    modes = gs.setdefault("translation_modes", {})
    modes[str(interaction.user.id)] = 언어.value
    save_settings(GUILD_SETTINGS)
    await interaction.response.send_message(
        f"🌐 번역 모드를 켰어요! 이제 보내는 메시지에 **{TRANSLATION_LANGUAGE_NAMES[언어.value]}** 번역을 답장으로 달게요.\n중지하려면 `/번역중지`를 사용하세요.",
        ephemeral=True,
    )

@app_commands.guild_only()
async def stop_translation_cb(interaction: discord.Interaction):
    gs = get_gs(interaction.guild.id)
    modes = gs.setdefault("translation_modes", {})
    modes.pop(str(interaction.user.id), None)
    save_settings(GUILD_SETTINGS)
    await interaction.response.send_message("⏹️ 번역 모드를 중지했어요.", ephemeral=True)

# ====================================================================
# 📩 마음의소리 (문의 / 신고 통합 접수창구)
# ====================================================================
def _soriham_overwrites(guild: discord.Guild, owner: discord.Member = None, *, hidden: tuple = ()):
    me = guild.me
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        me: _grantable(me.guild_permissions, "view_channel", "send_messages", "read_message_history",
                       "embed_links", "manage_channels", "manage_messages", "attach_files", "mention_everyone"),
    }
    if owner is not None:
        overwrites[owner] = _grantable(me.guild_permissions, *_VIEWER_PERMS)
    for rid in SORIHAM_STAFF_ROLE_IDS:
        role = guild.get_role(rid)
        if role and not role.is_default():
            overwrites[role] = _grantable(me.guild_permissions, *_VIEWER_PERMS)
    # 멤버 개별 차단은 담당 역할 허용보다 우선합니다. (봇 자신은 제외)
    for member in hidden:
        if member is not None and member.id != me.id:
            overwrites[member] = discord.PermissionOverwrite(view_channel=False)
    return overwrites

def _is_soriham_staff(interaction: discord.Interaction) -> bool:
    if interaction.permissions.administrator:
        return True
    member = interaction.user
    return any(r.id in SORIHAM_STAFF_ROLE_IDS for r in getattr(member, "roles", []))

async def _find_own_embed(channel, match, limit: int = 50):
    """채널 최근 기록에서 봇이 올린, 조건에 맞는 임베드 메시지를 찾습니다."""
    async for message in channel.history(limit=limit):
        if message.author.id == bot.user.id and message.embeds and match(message.embeds[0]):
            return message
    return None

async def _ensure_panel(guild: discord.Guild, channel_id: int, title: str, description: str, view, gs_key: str, *, purge: bool):
    channel = guild.get_channel(channel_id)
    if channel is None:
        return
    gs = get_gs(guild.id)
    embed = discord.Embed(title=title, description=description, color=discord.Color.blurple())
    try:
        message = None
        if gs.get(gs_key):
            try:
                message = await channel.fetch_message(gs[gs_key])
            except discord.NotFound:
                pass
        if message is None:
            message = await _find_own_embed(channel, lambda e: e.title == title)
        if message is not None:
            await message.edit(embed=embed, view=view)  # 버튼 모양이 바뀌었을 수 있어 갱신합니다.
        else:
            if purge:
                await channel.purge(limit=1000)
            message = await channel.send(embed=embed, view=view)
        gs[gs_key] = message.id
        save_settings(GUILD_SETTINGS)
    except discord.HTTPException as exc:
        print(f"{title} 안내글 확인 실패: {exc}")

async def ensure_soriham_panel(guild: discord.Guild):
    await _ensure_panel(guild, SORIHAM_CHANNEL_ID, SORIHAM_TITLE, SORIHAM_DESCRIPTION, SoriHamOpenView(), "soriham_panel_message", purge=True)

async def ensure_request_panel(guild: discord.Guild):
    await _ensure_panel(guild, REQUEST_CHANNEL_ID, REQUEST_TITLE, REQUEST_DESCRIPTION, RequestOpenView(), "request_panel_message", purge=False)

_TICKET_TOPIC = re.compile(r"(?:soriham|request|report):\d+:\d+")

async def place_below_panel(channel, panel_channel):
    """티켓을 안내 채널 바로 아래에 번호 순서대로 배치합니다."""
    if panel_channel is None:
        return
    # 안내 채널 바로 밑에 연달아 붙어 있는 티켓까지만 따라 내려갑니다. (멀리 떨어진 티켓은 무시)
    siblings = sorted((c for c in channel.guild.text_channels
                       if c.id != channel.id and c.category_id == panel_channel.category_id),
                      key=lambda c: (c.position, c.id))
    anchor = panel_channel
    for other in siblings:
        if (other.position, other.id) <= (panel_channel.position, panel_channel.id):
            continue
        if not _TICKET_TOPIC.search(other.topic or ""):
            break
        anchor = other
    try:
        await channel.move(after=anchor, reason="안내 채널 아래에 배치")
    except (discord.HTTPException, ValueError, TypeError) as exc:
        print(f"티켓 위치 이동 실패 (봇의 채널 관리 권한 확인): {exc}")

def next_ticket_number(guild: discord.Guild, gs: dict, key: str, kind: str) -> int:
    """저장된 번호와 열려 있는 티켓 번호 중 큰 값의 다음 번호를 씁니다."""
    numbers = [int(gs.get(key, 0))]
    for channel in guild.text_channels:
        topic = channel.topic or ""
        if kind == "report":  # 신고방 번호는 채널 이름에 있습니다.
            match = re.search(r"-(\d+)$", channel.name) if "report:" in topic else None
        else:
            match = re.search(kind + r":\d+:(\d+)", topic)
        if match:
            numbers.append(int(match.group(1)))
    return max(numbers) + 1

_CLOSE_REQUESTS = {}

class SoriHamCloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="티켓 닫기", emoji="🔒", style=discord.ButtonStyle.secondary, custom_id="natto:soriham:close2")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not _is_soriham_staff(interaction):
            await interaction.response.send_message("❌ 담당 관리자만 티켓을 닫을 수 있습니다.", ephemeral=True, delete_after=5)
            return
        await interaction.response.send_message("🔒 5초 후 이 채널이 닫힙니다.", delete_after=5)
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason=f"{interaction.user}가 마음의소리 티켓을 닫음")
        except discord.HTTPException:
            pass

    @discord.ui.button(label="닫기 요청", emoji="🙋", style=discord.ButtonStyle.secondary, custom_id="natto:soriham:closereq")
    async def request_close(self, interaction: discord.Interaction, button: discord.ui.Button):
        now = discord.utils.utcnow()
        last = _CLOSE_REQUESTS.get(interaction.channel.id)
        if last and now - last < datetime.timedelta(minutes=5):
            await interaction.response.send_message("이미 요청했어요. 관리자를 기다려 주세요.", ephemeral=True)
            return
        _CLOSE_REQUESTS[interaction.channel.id] = now
        await interaction.response.send_message(
            f"@everyone {interaction.user.mention}님이 티켓 닫기를 요청했어요.",
            allowed_mentions=discord.AllowedMentions(everyone=True, users=False),
        )

async def open_ticket(interaction: discord.Interaction, *, kind: str, panel_id: int, title: str, count_key: str, guide_text: str, done_text: str):
    guild = interaction.guild
    owner = interaction.user
    panel_channel = guild.get_channel(panel_id)
    category = panel_channel.category if panel_channel else None
    async with get_lock(guild.id):
        gs = get_gs(guild.id)
        number = next_ticket_number(guild, gs, count_key, kind)
        try:
            channel = await guild.create_text_channel(
                name=f"{title}-{number:03d}", category=category, overwrites=_soriham_overwrites(guild, owner),
                topic=f"{title} | {kind}:{owner.id}:{number}", reason=f"{title}: {owner} 님이 티켓을 열었습니다.",
            )
        except discord.HTTPException as exc:
            await interaction.followup.send(f"❌ 티켓을 만들지 못했습니다. ({exc})", ephemeral=True)
            return
        gs[count_key] = number
        save_settings(GUILD_SETTINGS)
        await send_temp(interaction, f"✅ {done_text}: {channel.mention}", ephemeral=True, delete_after=15)
        await place_below_panel(channel, panel_channel)

    embed = discord.Embed(
        title=title,
        description=f"{owner.mention}님,\n{guide_text}\n\n{SORIHAM_WAIT_TEXT}",
        color=discord.Color.blurple(), timestamp=discord.utils.utcnow(),
    )
    try:
        # 비공개 채널의 @everyone 은 그 채널을 볼 수 있는 사람에게만 알림이 갑니다.
        await channel.send(content="@everyone", embed=embed, view=SoriHamCloseView(),
                            allowed_mentions=discord.AllowedMentions(everyone=True))
    except discord.HTTPException as exc:
        print(f"티켓 임베드 전송 실패: {exc}")
        await interaction.followup.send("⚠️ 티켓 안내글을 올리지 못했습니다. 관리자에게 알려주세요.", ephemeral=True)

async def open_soriham_inquiry(interaction: discord.Interaction):
    await open_ticket(interaction, kind="soriham", panel_id=SORIHAM_CHANNEL_ID, title=SORIHAM_TITLE,
                      count_key="soriham_count", guide_text="문의하실 내용을 편하게 남겨주세요.", done_text="문의 티켓을 열었습니다")

class RequestOpenView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label=f"{REQUEST_TITLE} 열기", style=discord.ButtonStyle.secondary, custom_id="natto:request:open")
    async def open_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        await open_ticket(interaction, kind="request", panel_id=REQUEST_CHANNEL_ID, title=REQUEST_TITLE,
                          count_key="request_count", guide_text="원하시는 채널을 남겨주세요.", done_text="채널 요청 티켓을 열었습니다")

class SoriHamKindSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="문의", value="문의"),
            discord.SelectOption(label="신고", value="신고"),
        ]
        super().__init__(placeholder="문의 / 신고 중 하나를 선택하세요", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "신고":
            view = discord.ui.View(timeout=180)
            view.add_item(ReportTargetSelect())
            await interaction.response.edit_message(content="🚨 **신고할 사용자**를 선택해 주세요.", view=view)
        else:
            await interaction.response.defer(ephemeral=True, thinking=True)
            await open_soriham_inquiry(interaction)

class SoriHamOpenView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label=f"{SORIHAM_TITLE} 열기", style=discord.ButtonStyle.secondary, custom_id="natto:soriham:open2")
    async def open_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = discord.ui.View(timeout=180)
        view.add_item(SoriHamKindSelect())
        await interaction.response.send_message("문의와 신고 중 무엇을 접수하시겠어요?", view=view, ephemeral=True)

# ---------- 신고 ----------
def _report_info(channel):
    match = re.search(r"report:(\d+):(\d+)", getattr(channel, "topic", None) or "")
    return (int(match.group(1)), int(match.group(2))) if match else None

class ReportTargetSelect(discord.ui.UserSelect):
    """신고할 사람 선택 (제한 없음: 누구든 선택 가능)"""
    def __init__(self):
        super().__init__(placeholder="신고할 사람을 선택하세요", min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        target = self.values[0]
        if not hasattr(discord.ui, "FileUpload"):
            print(f"❌ discord.py {discord.__version__} 은 사진 첨부 팝업을 지원하지 않습니다. 2.7 이상이 필요합니다.")
            await interaction.response.send_message("❌ 봇 업데이트가 필요해 지금은 신고를 접수할 수 없습니다. 관리자에게 알려주세요.", ephemeral=True)
            return
        await interaction.response.send_modal(ReportReasonModal(target.id))

class ReportReasonModal(discord.ui.Modal):
    def __init__(self, target_id: int):
        super().__init__(title="신고 접수", timeout=600)
        self.target_id = target_id
        self.reason_input = discord.ui.TextInput(
            style=discord.TextStyle.paragraph, required=True, max_length=900,
            placeholder="언제, 어떤 일이 있었는지 구체적으로 적어주세요.",
        )
        self.file_input = discord.ui.FileUpload(required=False, min_values=0, max_values=4)
        self.add_item(discord.ui.Label(text="어떤 잘못을 했나요?", component=self.reason_input))
        self.add_item(discord.ui.Label(text="증거 사진 (선택, 최대 4개)", component=self.file_input))

    async def on_submit(self, interaction: discord.Interaction):
        await create_report_room(interaction, self.target_id, self.reason_input.value.strip(), list(self.file_input.values))

async def create_report_room(interaction: discord.Interaction, target_id: int, reason: str, attachments: list):
    guild = interaction.guild
    reporter = interaction.user
    target = guild.get_member(target_id)
    target_display = target.mention if target else f"<@{target_id}>"

    await interaction.response.defer(ephemeral=True, thinking=True)

    # 첨부파일은 먼저 내려받아 신고방에 다시 올립니다. (파일명은 임베드에서 쓸 수 있게 영문으로 변경)
    files, image_names = [], []
    for index, attachment in enumerate(attachments, start=1):
        ext = os.path.splitext(attachment.filename)[1].lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,8}", ext):
            ext = ""
        name = f"evidence{index}{ext}"
        try:
            if attachment.size > guild.filesize_limit:
                raise ValueError("서버 업로드 용량 제한 초과")
            files.append(discord.File(io.BytesIO(await attachment.read()), filename=name))
        except (discord.HTTPException, ValueError) as exc:
            await interaction.followup.send(f"❌ 첨부파일을 처리하지 못해 접수를 중단했습니다. 다시 신고해 주세요. ({exc})", ephemeral=True)
            return
        if (attachment.content_type or "").startswith("image/") and ext in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            image_names.append(name)

    panel_channel = guild.get_channel(SORIHAM_CHANNEL_ID)
    category = panel_channel.category if panel_channel else None

    async with get_lock(guild.id):
        gs = get_gs(guild.id)
        number = next_ticket_number(guild, gs, "report_count", "report")
        # 신고방은 담당자만 볼 수 있습니다. 제보자와 신고 대상자는 차단합니다.
        overwrites = _soriham_overwrites(guild, hidden=(reporter, target))
        try:
            channel = await guild.create_text_channel(
                name=f"신고함-{number:03d}", category=category, overwrites=overwrites,
                topic=f"신고방 | report:{reporter.id}:{target_id}", reason="신고함: 새 신고 접수",
            )
        except discord.HTTPException as exc:
            await interaction.followup.send(f"❌ 신고를 접수하지 못했습니다. ({exc})", ephemeral=True)
            return
        gs["report_count"] = number
        save_settings(GUILD_SETTINGS)

    await place_below_panel(channel, panel_channel)

    embed = discord.Embed(title="🚨 신고 접수", url=channel.jump_url, color=discord.Color.red(), timestamp=discord.utils.utcnow())
    embed.description = safe_text(reason)[:4000]
    embed.add_field(name="신고자", value=reporter.mention, inline=True)
    embed.add_field(name="신고 대상자", value=target_display, inline=True)
    embed.set_footer(text="아래 버튼으로 신고를 수락하거나 기각해 주세요.")
    embeds = [embed]
    if image_names:
        embed.set_image(url=f"attachment://{image_names[0]}")
        # 같은 url 을 가진 임베드는 한 묶음(사진 모음)으로 보입니다.
        for name in image_names[1:]:
            extra = discord.Embed(url=channel.jump_url)
            extra.set_image(url=f"attachment://{name}")
            embeds.append(extra)

    try:
        await channel.send(content="@everyone", embeds=embeds, files=files, view=ReportDecisionView(),
                            allowed_mentions=discord.AllowedMentions(everyone=True))
    except discord.HTTPException as exc:
        print(f"신고 임베드 전송 실패: {exc}")
        try:
            await channel.delete(reason="신고 임베드 전송 실패")
        except discord.HTTPException:
            pass
        await interaction.followup.send("❌ 신고를 접수하지 못했습니다. 잠시 후 다시 시도해 주세요.", ephemeral=True)
        return

    await interaction.followup.send("✅ 신고가 완료되었습니다.", ephemeral=True)

_DECIDING_REPORTS = set()

async def _report_decide(interaction: discord.Interaction, accept: bool):
    guild = interaction.guild
    channel = interaction.channel
    message = interaction.message
    info = _report_info(channel)
    if guild is None or info is None or message is None:
        await interaction.response.send_message("❌ 신고방에서만 사용할 수 있습니다.", ephemeral=True)
        return
    reporter_id, target_id = info
    if not _is_soriham_staff(interaction):
        await interaction.response.send_message("❌ 담당 관리자만 처리할 수 있습니다.", ephemeral=True)
        return
    if message.id in _DECIDING_REPORTS:
        await interaction.response.send_message("⏳ 이미 처리 중입니다.", ephemeral=True)
        return
    _DECIDING_REPORTS.add(message.id)
    try:
        await interaction.response.defer()
        embed0 = message.embeds[0] if message.embeds else None
        reason = embed0.description if embed0 else "신고 접수 내용"
        reporter = guild.get_member(reporter_id)
        target = guild.get_member(target_id)

        warned = False
        if accept:
            if target is not None:
                warned = await punish_user(guild, target, reason, f"신고 승인 ({interaction.user.name})")
            dm_embed = discord.Embed(title="신고수락", description=reason, color=discord.Color.green(), timestamp=discord.utils.utcnow())
            dm_embed.add_field(name="신고자", value=reporter.mention if reporter else f"<@{reporter_id}>", inline=True)
            dm_embed.add_field(name="신고 대상자", value=target.mention if target else f"<@{target_id}>", inline=True)
        else:
            dm_embed = discord.Embed(title="신고기각", description=reason, color=discord.Color.red(), timestamp=discord.utils.utcnow())
            dm_embed.add_field(name="신고자", value=reporter.mention if reporter else f"<@{reporter_id}>", inline=True)
            dm_embed.add_field(name="신고 대상자", value=target.mention if target else f"<@{target_id}>", inline=True)

        if reporter is not None:
            try:
                await reporter.send(embed=dm_embed, allowed_mentions=discord.AllowedMentions.none())
            except (discord.Forbidden, discord.HTTPException):
                pass

        disabled = ReportDecisionView()
        for child in disabled.children:
            child.disabled = True
        try:
            await interaction.edit_original_response(view=disabled)
        except discord.HTTPException:
            pass

        if not accept:
            result_text = "❌ 신고가 **기각**되었습니다. 5초 후 채널이 닫힙니다."
        elif warned:
            result_text = "✅ 신고가 **수락**되어 경고가 적용되었습니다. 5초 후 채널이 닫힙니다."
        else:
            result_text = "⚠️ 신고는 **수락**되었지만 경고는 적용되지 않았습니다. (대상자 퇴장 또는 봇 권한 부족) 5초 후 채널이 닫힙니다."
        await channel.send(result_text, allowed_mentions=discord.AllowedMentions.none())
        await asyncio.sleep(5)
        try:
            await channel.delete(reason="신고 처리 완료")
        except discord.HTTPException:
            pass
    finally:
        _DECIDING_REPORTS.discard(message.id)

class ReportDecisionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="신고수락", emoji="✅", style=discord.ButtonStyle.success, custom_id="natto:report:accept")
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _report_decide(interaction, True)

    @discord.ui.button(label="신고기각", emoji="❌", style=discord.ButtonStyle.danger, custom_id="natto:report:deny")
    async def deny(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _report_decide(interaction, False)

# ====================================================================
# 🎉 이벤트
# ====================================================================
def find_event(guild_id: int, message_id: int):
    """진행 중이거나 종료된 이벤트를 공지 메시지 ID로 찾습니다."""
    gs = get_gs(guild_id)
    active = gs.get("active_event")
    if active and active.get("message_id") == message_id:
        return active
    return gs.get("ended_events", {}).get(str(message_id))

def event_ranking(event: dict) -> list:
    """[(등수, 유저ID, 점수)] 를 점수 높은 순으로 돌려줍니다. 동점은 같은 등수입니다."""
    scores = event.get("scores", {})
    user_ids = {int(uid) for uid in event.get("participants", [])} | {int(uid) for uid in scores}
    ordered = sorted(user_ids, key=lambda uid: (-scores.get(str(uid), 0), uid))
    ranking, rank, previous = [], 0, None
    for position, uid in enumerate(ordered, start=1):
        score = scores.get(str(uid), 0)
        if score != previous:
            rank, previous = position, score
        ranking.append((rank, uid, score))
    return ranking

def rank_line(rank: int, uid: int, score: int) -> str:
    medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank, "▫️")
    return f"{medal} **{rank}등** <@{uid}> — {score}점"

def split_lines(lines: list, limit: int = 3800) -> list:
    """긴 목록을 임베드 글자 수 제한에 맞게 나눕니다."""
    chunks, current = [], ""
    for line in lines:
        if current and len(current) + len(line) + 1 > limit:
            chunks.append(current)
            current = ""
        current += ("\n" if current else "") + line
    if current:
        chunks.append(current)
    return chunks

def event_expired(event: dict) -> bool:
    return bool(event.get("ended")) or discord.utils.utcnow() >= datetime.datetime.fromisoformat(event["deadline"])

class EventCancelConfirmView(discord.ui.View):
    def __init__(self, guild_id: int, message_id: int):
        super().__init__(timeout=60)
        self.guild_id, self.message_id = guild_id, message_id

    @discord.ui.button(label="예", style=discord.ButtonStyle.danger)
    async def yes(self, interaction: discord.Interaction, button: discord.ui.Button):
        event = find_event(self.guild_id, self.message_id)
        if not event or event_expired(event):
            text = "⏰ 이벤트 참가 기간이 만료되었어요"
        else:
            participants = event.setdefault("participants", [])
            if interaction.user.id in participants:
                participants.remove(interaction.user.id)
            event.get("scores", {}).pop(str(interaction.user.id), None)
            save_settings(GUILD_SETTINGS)
            text = "✅ 참가 취소가 완료되었어요."
        await interaction.response.edit_message(content=text, view=None)
        self.stop()

    @discord.ui.button(label="아니오", style=discord.ButtonStyle.secondary)
    async def no(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="👍 참가가 유지되었어요.", view=None)
        self.stop()

class EventView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="참가하기", emoji="✅", style=discord.ButtonStyle.success, custom_id="natto:event:join")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        event = find_event(interaction.guild.id, interaction.message.id)
        if not event or event_expired(event):
            await interaction.response.send_message("⏰ 이벤트 참가 기간이 만료되었어요", ephemeral=True)
            return
        participants = event.setdefault("participants", [])
        if interaction.user.id in participants:
            await interaction.response.send_message("이미 참가하셨어요!", ephemeral=True)
            return
        participants.append(interaction.user.id)
        save_settings(GUILD_SETTINGS)
        await interaction.response.send_message("✅ 이벤트에 참가했어요!", ephemeral=True)

    @discord.ui.button(label="점수보기", emoji="🏆", style=discord.ButtonStyle.primary, custom_id="natto:event:score")
    async def score(self, interaction: discord.Interaction, button: discord.ui.Button):
        event = find_event(interaction.guild.id, interaction.message.id)
        if not event:
            await interaction.response.send_message("❌ 이벤트 정보를 찾을 수 없습니다.", ephemeral=True)
            return
        ranking = event_ranking(event)
        if not ranking:
            await interaction.response.send_message("아직 참가자와 점수가 없어요.", ephemeral=True)
            return
        top = [rank_line(*row) for row in ranking if row[0] <= 3]
        others = [rank_line(*row) for row in ranking if row[0] > 3]
        lines = ["**[ TOP 3 ]**", *top]
        if others:
            lines += ["", "**[ 그 외 ]**", *others]
        for index, chunk in enumerate(split_lines(lines)):
            embed = discord.Embed(title="🏆 점수 현황" if index == 0 else None, description=chunk, color=discord.Color.gold())
            if index == 0:
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="참가취소", style=discord.ButtonStyle.danger, custom_id="natto:event:cancel")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        event = find_event(interaction.guild.id, interaction.message.id)
        if not event or event_expired(event):
            await interaction.response.send_message("⏰ 이벤트 참가 기간이 만료되었어요", ephemeral=True)
            return
        if interaction.user.id not in event.get("participants", []):
            await interaction.response.send_message("아직 참가하지 않았어요.", ephemeral=True)
            return
        warning = " 받은 점수도 함께 사라져요." if event.get("scores", {}).get(str(interaction.user.id)) else ""
        await interaction.response.send_message(
            f"참가를 취소하시겠어요?{warning}",
            view=EventCancelConfirmView(interaction.guild.id, interaction.message.id), ephemeral=True,
        )

    @discord.ui.button(label="참가현황", style=discord.ButtonStyle.secondary, custom_id="natto:event:status")
    async def status(self, interaction: discord.Interaction, button: discord.ui.Button):
        event = find_event(interaction.guild.id, interaction.message.id)
        if not event:
            await interaction.response.send_message("❌ 이벤트 정보를 찾을 수 없습니다.", ephemeral=True)
            return
        participants = event.get("participants", [])
        chunks = split_lines([f"<@{uid}>" for uid in participants]) or ["아직 참가자가 없어요."]
        for index, chunk in enumerate(chunks):
            embed = discord.Embed(title=f"참가현황 · {len(participants)}명" if index == 0 else None,
                                  description=chunk, color=discord.Color.light_grey())
            if index == 0:
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send(embed=embed, ephemeral=True)

def parse_event_date(raw: str) -> datetime.date:
    """'2027-03-15', '2027년 3월 15일', '3/15', '20270315' 형태를 받습니다. 연도를 빼면 다가오는 날짜입니다."""
    text = raw.strip()
    if re.fullmatch(r"\d{8}", text):
        numbers = [int(text[:4]), int(text[4:6]), int(text[6:])]
    else:
        numbers = [int(n) for n in re.findall(r"\d+", text)]
    today = datetime.datetime.now(KST).date()
    if len(numbers) == 3:
        year, month, day = numbers
        if year < 100:
            year += 2000
        return datetime.date(year, month, day)
    if len(numbers) == 2:
        date = datetime.date(today.year, *numbers)
        return date if date >= today else datetime.date(today.year + 1, *numbers)
    raise ValueError("날짜를 알 수 없습니다.")

def parse_event_time(raw: str) -> datetime.time:
    """'23:59', '오후 3:30', '15시 30분', '오전 9시', '3시 반', '1530' 형태를 받습니다."""
    text = raw.strip().lower()
    numbers = re.findall(r"\d+", text)
    if len(numbers) == 1 and len(numbers[0]) in (3, 4):
        numbers = [numbers[0][:-2], numbers[0][-2:]]
    if len(numbers) not in (1, 2):
        raise ValueError("시간을 알 수 없습니다.")
    hour = int(numbers[0])
    minute = int(numbers[1]) if len(numbers) == 2 else (30 if "반" in text else 0)
    is_am = "오전" in text or "am" in text
    is_pm = "오후" in text or "pm" in text
    if is_am or is_pm:
        if not 1 <= hour <= 12:
            raise ValueError("오전/오후를 쓸 때는 1~12시로 적어주세요.")
        hour = hour % 12 + (12 if is_pm else 0)
    return datetime.time(hour, minute)

async def has_active_event(guild: discord.Guild) -> bool:
    """진행 중인 이벤트가 있는지 확인합니다. 공지 글이 삭제됐다면 진행 중으로 치지 않습니다."""
    gs = get_gs(guild.id)
    event = gs.get("active_event")
    if not event:
        return False
    channel = guild.get_channel(event["channel_id"])
    if channel is not None:
        try:
            await channel.fetch_message(event["message_id"])
        except discord.NotFound:
            gs.pop("active_event", None)
            save_settings(GUILD_SETTINGS)
            return False
        except discord.HTTPException:
            pass
    return True

EVENT_BUSY_TEXT = "❌ 이미 게시된 이벤트가 있습니다. `/이벤트종료` 후 만들어 주세요."

class EventCreateModal(discord.ui.Modal):
    def __init__(self, values: dict = None):
        super().__init__(title="이벤트 생성", timeout=900)
        values = values or {}
        tomorrow = datetime.datetime.now(KST).date() + datetime.timedelta(days=1)
        self.title_input = discord.ui.TextInput(max_length=200, default=values.get("title"))
        self.content_input = discord.ui.TextInput(style=discord.TextStyle.paragraph, max_length=1500, default=values.get("content"))
        self.prize_input = discord.ui.TextInput(max_length=200, default=values.get("prize"))
        self.date_input = discord.ui.TextInput(max_length=20, default=values.get("date", tomorrow.isoformat()), placeholder="예) 2027-03-15")
        self.time_input = discord.ui.TextInput(max_length=20, default=values.get("time", "23:59"), placeholder="예) 23:59 또는 오후 3:30")
        for text, component in (("이벤트 제목", self.title_input), ("이벤트 내용", self.content_input),
                                ("이벤트 경품", self.prize_input), ("만료 날짜 (년-월-일)", self.date_input), ("만료 시간 (시:분)", self.time_input)):
            self.add_item(discord.ui.Label(text=text, component=component))

    def values(self) -> dict:
        return {"title": self.title_input.value, "content": self.content_input.value, "prize": self.prize_input.value,
                "date": self.date_input.value, "time": self.time_input.value}

    async def on_submit(self, interaction: discord.Interaction):
        try:
            date = parse_event_date(self.date_input.value)
            time = parse_event_time(self.time_input.value)
            deadline = datetime.datetime.combine(date, time, tzinfo=KST)
            if deadline <= discord.utils.utcnow():
                raise ValueError("이미 지난 시간입니다.")
        except ValueError:
            await interaction.response.send_message(
                "❌ 만료 날짜/시간을 확인해 주세요. (지난 시간은 안 됩니다)\n예) `2027-03-15` / `23:59` 또는 `오후 3:30`",
                view=EventRetryView(self.values()), ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        channel = guild.get_channel(EVENT_CHANNEL_ID)
        if channel is None:
            await interaction.followup.send("❌ 이벤트 채널을 찾을 수 없습니다.", ephemeral=True)
            return
        async with get_lock(guild.id):
            if await has_active_event(guild):
                await interaction.followup.send(EVENT_BUSY_TEXT, ephemeral=True)
                return
            embed = discord.Embed(title=self.title_input.value.strip(), description=self.content_input.value.strip(), color=discord.Color.gold(), timestamp=discord.utils.utcnow())
            embed.add_field(name="⏰ 만료일", value=format_kst(deadline), inline=False)
            embed.add_field(name="🎁 **이벤트 경품**", value=f"**{self.prize_input.value.strip()}**", inline=False)
            embed.set_footer(text="✅ 참가하기 버튼을 누르면 참가됩니다!")
            try:
                message = await channel.send(embed=embed, view=EventView())
            except discord.HTTPException as exc:
                await interaction.followup.send(f"❌ 이벤트 공지를 올리지 못했습니다: {exc}", ephemeral=True)
                return
            get_gs(guild.id)["active_event"] = {
                "message_id": message.id, "channel_id": channel.id, "deadline": deadline.isoformat(),
                "prize": self.prize_input.value.strip(), "title": self.title_input.value.strip(),
                "announced": False, "participants": [], "scores": {},
            }
            save_settings(GUILD_SETTINGS)
        await interaction.followup.send(f"✅ 이벤트가 등록되었습니다: {message.jump_url}", ephemeral=True)

class EventRetryView(discord.ui.View):
    """입력이 틀렸을 때, 적었던 내용을 그대로 담아 팝업을 다시 엽니다."""
    def __init__(self, values: dict):
        super().__init__(timeout=600)
        self.values_to_restore = values

    @discord.ui.button(label="다시 입력", style=discord.ButtonStyle.primary)
    async def retry(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(EventCreateModal(self.values_to_restore))

@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@admin_only
async def event_create_cb(interaction: discord.Interaction):
    # 팝업은 3초 안에 띄워야 해서, 여기서는 저장된 상태만 빠르게 확인하고 제출할 때 다시 확인합니다.
    event = get_gs(interaction.guild.id).get("active_event")
    if event and datetime.datetime.fromisoformat(event["deadline"]) > discord.utils.utcnow():
        await interaction.response.send_message(EVENT_BUSY_TEXT, ephemeral=True)
        return
    await interaction.response.send_modal(EventCreateModal())

async def _change_score(interaction: discord.Interaction, member: discord.Member, delta: int):
    event = get_gs(interaction.guild.id).get("active_event")
    if not event:
        await interaction.response.send_message("❌ 현재 진행 중인 이벤트가 없습니다.", ephemeral=True)
        return
    if member.bot:
        await interaction.response.send_message("❌ 봇에게는 점수를 줄 수 없습니다.", ephemeral=True)
        return
    scores = event.setdefault("scores", {})
    before = scores.get(str(member.id), 0)
    after = max(0, before + delta)
    scores[str(member.id)] = after
    save_settings(GUILD_SETTINGS)
    action = "지급" if delta > 0 else "제거"
    await interaction.response.send_message(
        f"✅ {member.mention}님 점수 {abs(after - before)}점 {action} (총 **{after}점**)",
        allowed_mentions=discord.AllowedMentions.none(),
    )

@app_commands.describe(사용자="점수를 지급할 사용자", 점수="지급할 점수")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@admin_only
async def score_add_cb(interaction: discord.Interaction, 사용자: discord.Member, 점수: app_commands.Range[int, 1, 1000000]):
    await _change_score(interaction, 사용자, 점수)

@app_commands.describe(사용자="점수를 제거할 사용자", 점수="제거할 점수")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@admin_only
async def score_remove_cb(interaction: discord.Interaction, 사용자: discord.Member, 점수: app_commands.Range[int, 1, 1000000]):
    await _change_score(interaction, 사용자, -점수)

@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
@admin_only
async def event_end_cb(interaction: discord.Interaction):
    gs = get_gs(interaction.guild.id)
    event = gs.get("active_event")
    if not event:
        await interaction.response.send_message("❌ 현재 진행 중인 이벤트가 없습니다.", ephemeral=True)
        return
    channel = interaction.guild.get_channel(event["channel_id"])
    if channel is None:
        await interaction.response.send_message("❌ 이벤트 채널을 찾을 수 없습니다.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        original = await channel.fetch_message(event["message_id"])
    except discord.HTTPException:
        original = None

    # 전송 중에 참가/점수가 바뀌지 않도록 먼저 종료 상태로 옮깁니다.
    gs.pop("active_event", None)
    event["ended"] = True
    gs.setdefault("ended_events", {})[str(event["message_id"])] = event
    save_settings(GUILD_SETTINGS)

    lines = [rank_line(*row) for row in event_ranking(event)] or ["참여자가 없습니다."]
    chunks = split_lines(lines)
    try:
        for index, chunk in enumerate(chunks):
            embed = discord.Embed(title="이벤트 종료 · 최종 순위" if index == 0 else None, description=chunk, color=discord.Color.purple())
            if index == len(chunks) - 1:
                embed.add_field(name="🎁 **이벤트 경품**", value=f"**{event['prize']}**", inline=False)
            if original is not None:
                await original.reply(embed=embed, mention_author=False, allowed_mentions=discord.AllowedMentions.none())
            else:
                await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as exc:
        gs.get("ended_events", {}).pop(str(event["message_id"]), None)
        event.pop("ended", None)
        gs["active_event"] = event
        save_settings(GUILD_SETTINGS)
        await interaction.followup.send(f"❌ 종료 공지를 올리지 못했습니다: {exc}", ephemeral=True)
        return
    await interaction.followup.send("✅ 이벤트를 종료했습니다.", ephemeral=True)

@tasks.loop(minutes=1)
async def event_deadline_loop():
    for guild in list(bot.guilds):
        event = GUILD_SETTINGS.get(guild.id, {}).get("active_event")
        if not event or event.get("announced"):
            continue
        try:
            deadline = datetime.datetime.fromisoformat(event["deadline"])
            if discord.utils.utcnow() < deadline:
                continue
            channel = guild.get_channel(event["channel_id"])
            if channel is None:
                continue
            message = await channel.fetch_message(event["message_id"])
            participants = event.get("participants", [])
            chunks = split_lines([f"<@{uid}>" for uid in participants]) or ["참여자가 없습니다."]
            for index, chunk in enumerate(chunks):
                embed = discord.Embed(title=f"이벤트 참여자 · 총 {len(participants)}명" if index == 0 else None,
                                      description=chunk, color=discord.Color.blue())
                await message.reply(embed=embed, mention_author=False, allowed_mentions=discord.AllowedMentions.none())
            event["announced"] = True
            save_settings(GUILD_SETTINGS)
        except (ValueError, discord.HTTPException) as exc:
            print(f"이벤트 만료 처리 실패: {exc}")

# ====================================================================
# 📖 가이드 (관리자용 전체설명 / 멤버용 번역가이드, 두 채널에 고정 게시)
# ====================================================================
GUIDE_EMBED_TITLE = "나또봇 사용법"

def build_member_guide_embed() -> discord.Embed:
    embed = discord.Embed(title=GUIDE_EMBED_TITLE, color=discord.Color.blurple())
    embed.add_field(
        name="번역",
        value=(
            "선택한 언어로 이후 본인이 보내는 메시지를 자동 번역해 원문에 답장합니다.\n"
            "`/번역중지`로 종료합니다.\n\n"
            "**사용** `/번역시작 언어`"
        ),
        inline=False,
    )
    embed.add_field(
        name="TTS",
        value=(
            "음성 채널 채팅에 본인이나 다른 사람이 쓴 글을 음성으로 읽어 줍니다. (한글·영어)\n"
            "`/tts종료`로 종료합니다.\n\n"
            "**사용** 원하는 음성 채널에 들어간 뒤, 그 채널 채팅에서 `/tts시작`"
        ),
        inline=False,
    )
    return embed

def build_admin_guide_embed() -> discord.Embed:
    embed = discord.Embed(title=GUIDE_EMBED_TITLE, color=discord.Color.blurple(), description="나또봇의 모든 기능 사용법입니다.")
    embed.add_field(
        name="🌐 번역",
        value="`/번역시작 언어` 로 자동 번역을 켜고, `/번역중지`로 끕니다. 모든 멤버 사용 가능.",
        inline=False,
    )
    embed.add_field(
        name="🔊 TTS",
        value="원하는 음성 채널에 들어간 뒤 그 채팅에서 `/tts시작`, 끌 때는 `/tts종료`. 모든 멤버 사용 가능.",
        inline=False,
    )
    embed.add_field(
        name="💌 채널요청함",
        value=f"<#{REQUEST_CHANNEL_ID}>의 열기 버튼으로 채널 요청 티켓을 만듭니다.",
        inline=False,
    )
    embed.add_field(
        name="🪪 인증",
        value=f"신입이 들어오면 <#{AUTH_CHANNEL_ID}>에 인증 안내가 자동으로 올라갑니다.\n`/인증완료 유저 역할1 [역할2]` 로 역할을 지급해 인증을 완료합니다.",
        inline=False,
    )
    embed.add_field(
        name="🚨 경고 시스템",
        value=(
            "`/경고 멤버 사유` — 경고 1회당 N일 타임아웃(1→1일, 2→2일 … 5→5일)과 경고N 역할을 부여합니다.\n"
            "`/경고삭제 멤버 사유` — 타임아웃 해제 및 경고 1단계 감면.\n"
            "경고가 6회째 누적되면 자동으로 영구 차단됩니다.\n"
            f"모든 기록은 <#{WARNING_LOG_CHANNEL_ID}>에 남습니다.\n"
            "`/추방 멤버 사유`, `/추방해제` (차단 목록에서 선택)도 사용할 수 있습니다."
        ),
        inline=False,
    )
    embed.add_field(
        name="🧹 자동 검열 / 자동 경고 단어",
        value=(
            f"검열 단어(스포일러 처리): {', '.join(CENSOR_WORDS)}\n"
            f"자동 경고 단어(즉시 경고): {', '.join(AUTO_WARN_WORDS)}"
        ),
        inline=False,
    )
    embed.add_field(
        name="📩 마음의소리",
        value=(
            f"<#{SORIHAM_CHANNEL_ID}>의 **{SORIHAM_TITLE} 열기** 버튼으로 문의/신고를 접수합니다.\n"
            "문의 → 번호가 올라가는 비공개 티켓 생성. 티켓의 `닫기 요청`으로 담당자를 부르고, `티켓 닫기`는 담당자만 가능.\n"
            "신고 → 대상자 선택 → 팝업에서 사유 작성 + 증거 사진 첨부 → 담당자 전용 신고함-00N 방 생성 → 신고수락/신고기각 처리 → 신고자에게 DM.\n"
            "신고수락 시 자동으로 경고가 적용됩니다."
        ),
        inline=False,
    )
    embed.add_field(
        name="📥📤 입장 / 퇴장",
        value=f"<#{JOIN_LOG_CHANNEL_ID}>에 입장 알림, <#{LEAVE_LOG_CHANNEL_ID}>에 퇴장 알림이 자동으로 올라갑니다.",
        inline=False,
    )
    embed.add_field(
        name="🎉 이벤트",
        value=(
            f"`/이벤트` — 팝업에서 제목/내용/경품/만료 날짜·시간을 정하면 <#{EVENT_CHANNEL_ID}>에 공지됩니다.\n"
            "참가는 ✅ 참가하기 버튼, 순위 확인은 🏆 점수보기 버튼.\n"
            "`/점수지급 사용자 점수`, `/점수제거 사용자 점수`\n"
            "만료일이 지나면 참여자 명단이 올라옵니다.\n"
            "`/이벤트종료` 로 최종 순위와 경품을 안내합니다."
        ),
        inline=False,
    )
    embed.add_field(
        name="🧹 기타",
        value="`/청소` — 현재 채널을 동일 설정으로 재생성(고정 메시지 복원).\n`/역할지급 대상 역할` — 멤버에게 역할을 지급합니다.",
        inline=False,
    )
    return embed

async def refresh_event_buttons(guild: discord.Guild):
    event = GUILD_SETTINGS.get(guild.id, {}).get("active_event")
    channel = guild.get_channel(event["channel_id"]) if event else None
    if channel is None:
        return
    try:
        message = await channel.fetch_message(event["message_id"])
        await message.edit(view=EventView())
    except discord.HTTPException as exc:
        print(f"이벤트 버튼 갱신 실패: {exc}")

async def publish_guides(guild: discord.Guild):
    """버전이 바뀌면 가이드 채널의 모든 메시지를 지우고 새 가이드를 올립니다."""
    marker = f"나또봇 {BOT_VERSION}"
    for channel_id, builder in ((ADMIN_GUIDE_CHANNEL_ID, build_admin_guide_embed),
                                (MEMBER_GUIDE_CHANNEL_ID, build_member_guide_embed)):
        channel = guild.get_channel(channel_id)
        if channel is None:
            continue
        try:
            if await _find_own_embed(channel, lambda e: e.footer.text == marker):
                continue  # 이번 버전 가이드가 이미 있음
            await channel.purge(limit=None)
            embed = builder()
            embed.set_footer(text=marker)
            await channel.send(embed=embed)
        except discord.HTTPException as exc:
            print(f"가이드 갱신 실패 ({channel_id}): {exc}")

async def publish_patch_note(guild: discord.Guild):
    channel = guild.get_channel(PATCH_NOTE_CHANNEL_ID)
    if channel is None:
        return
    kind = "패치" if BOT_VERSION.count(".") == 2 else "업데이트"
    title = f"🚀 나또봇 {BOT_VERSION} {kind}"
    try:
        if await _find_own_embed(channel, lambda e: e.title == title):
            return
        embed = discord.Embed(title=title, description="\n".join(f"• {line}" for line in PATCH_NOTES)[:4000], color=discord.Color.blurple())
        embed.set_footer(text=f"패치 일시 · {format_kst(discord.utils.utcnow())}")
        await channel.send(embed=embed)
    except discord.HTTPException as exc:
        print(f"패치 노트 게시 실패: {exc}")

# ====================================================================
# 🔊 TTS (음성방 채팅 읽어주기, 모든 멤버 사용 가능)
# ====================================================================
FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()
TTS_MAX_CHARS = 150
_TTS_QUEUES = {}
_TTS_WORKERS = {}

def clean_tts_text(text: str) -> str:
    text = re.sub(r"\|\|.*?\|\|", " ", text, flags=re.S)   # 스포일러는 읽지 않음
    text = re.sub(r"https?://\S+", " 링크 ", text)
    text = re.sub(r"<a?:\w+:\d+>", " ", text)                # 커스텀 이모지
    return " ".join(text.split())[:TTS_MAX_CHARS]

def split_tts_languages(text: str) -> list:
    """[(언어, 문장)] 영어 단어 묶음은 en, 나머지는 ko 로 읽습니다."""
    parts = re.split(r"([A-Za-z][A-Za-z' ,.!?-]*)", text)
    result = []
    for index, part in enumerate(parts):
        part = part.strip()
        if re.search(r"[0-9A-Za-z가-힣ㄱ-ㅎㅏ-ㅣ]", part):
            result.append(("en" if index % 2 else "ko", part))
    return result

def synthesize_tts(segments: list) -> str:
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as handle:
        try:
            for language, part in segments:
                gTTS(text=part, lang=language).write_to_fp(handle)
        except Exception:
            os.unlink(handle.name)
            raise
        return handle.name

async def _tts_worker(guild: discord.Guild):
    queue = _TTS_QUEUES[guild.id]
    loop = asyncio.get_running_loop()
    while True:
        text = await queue.get()
        path = None
        try:
            segments = split_tts_languages(text)
            if not segments:
                continue
            path = await asyncio.wait_for(asyncio.to_thread(synthesize_tts, segments), timeout=20)
            voice = guild.voice_client
            if voice is None or not voice.is_connected():
                continue
            done = asyncio.Event()
            source = discord.FFmpegOpusAudio(path, executable=FFMPEG_PATH)
            errors = []
            def _after(error):
                errors.append(error)
                loop.call_soon_threadsafe(done.set)
            voice.play(source, after=_after)
            await asyncio.wait_for(done.wait(), timeout=60)
            if errors and errors[0]:
                raise errors[0]
        except Exception as exc:
            print(f"TTS 재생 실패: {type(exc).__name__}: {exc}")
            voice = guild.voice_client
            if voice is not None:
                try:
                    await voice.channel.send(f"⚠️ 음성을 만들거나 재생하지 못했어요. ({type(exc).__name__})", delete_after=10)
                except discord.HTTPException:
                    pass
        finally:
            if path and os.path.exists(path):
                try: os.unlink(path)
                except OSError: pass

def _stop_tts_worker(guild_id: int):
    worker = _TTS_WORKERS.pop(guild_id, None)
    if worker:
        worker.cancel()
    _TTS_QUEUES.pop(guild_id, None)

def _start_tts_worker(guild: discord.Guild):
    _stop_tts_worker(guild.id)
    _TTS_QUEUES[guild.id] = asyncio.Queue()
    _TTS_WORKERS[guild.id] = asyncio.create_task(_tts_worker(guild))

def queue_tts(message: discord.Message):
    voice = message.guild.voice_client
    if voice is None or voice.channel.id != message.channel.id:
        return
    if message.content.startswith(("/", "!")):
        return
    text = clean_tts_text(message.clean_content)
    if not text:
        return
    worker = _TTS_WORKERS.get(message.guild.id)
    if worker is None or worker.done():
        _start_tts_worker(message.guild)
    queue = _TTS_QUEUES[message.guild.id]
    if queue.qsize() < 20:
        queue.put_nowait(text)

@app_commands.guild_only()
async def tts_start_cb(interaction: discord.Interaction):
    guild = interaction.guild
    state = interaction.user.voice
    if state is None or state.channel is None:
        await interaction.response.send_message("❌ 먼저 음성방에 들어가 주세요.", ephemeral=True)
        return
    target = state.channel
    voice = guild.voice_client
    if voice and voice.channel.id != target.id and any(not m.bot for m in voice.channel.members):
        await interaction.response.send_message(f"❌ 나또봇이 {voice.channel.mention}에서 사용 중이에요.", ephemeral=True)
        return
    permissions = target.permissions_for(guild.me)
    if not (permissions.connect and permissions.speak):
        await interaction.response.send_message("❌ 봇에게 이 음성방의 `연결`, `말하기` 권한이 필요합니다.", ephemeral=True)
        return
    await interaction.response.defer(thinking=True)
    try:
        if voice is None:
            await target.connect(self_deaf=True, timeout=20)
        elif voice.channel.id != target.id:
            await voice.move_to(target)
    except Exception as exc:
        print(f"음성방 연결 실패: {type(exc).__name__}: {exc}")
        if guild.voice_client:
            await guild.voice_client.disconnect(force=True)
        await interaction.followup.send("❌ 음성방에 연결하지 못했습니다. 관리자에게 알려주세요.")
        return
    _start_tts_worker(guild)
    await interaction.followup.send(f"🔊 TTS를 시작해요! {target.mention} 채팅에 글을 쓰면 읽어드려요. 끝내려면 `/tts종료`")

@app_commands.guild_only()
async def tts_stop_cb(interaction: discord.Interaction):
    voice = interaction.guild.voice_client
    if voice is None:
        await interaction.response.send_message("TTS를 사용 중이 아니에요.", ephemeral=True)
        return
    state = interaction.user.voice
    if (state is None or state.channel.id != voice.channel.id) and not interaction.permissions.administrator:
        await interaction.response.send_message("❌ 같은 음성방에 있는 사람만 끌 수 있어요.", ephemeral=True)
        return
    await interaction.response.send_message("⏹️ TTS를 종료했어요.")
    _stop_tts_worker(interaction.guild.id)
    await voice.disconnect(force=True)

@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    voice = member.guild.voice_client
    if voice and voice.channel and not any(not m.bot for m in voice.channel.members):
        _stop_tts_worker(member.guild.id)
        await voice.disconnect(force=True)

# ================= [ 마음의소리 패널 삭제시 자동 복구 ] =================
@bot.event
async def on_raw_message_delete(payload: discord.RawMessageDeleteEvent):
    guild = bot.get_guild(payload.guild_id) if payload.guild_id else None
    if guild is None:
        return
    gs = GUILD_SETTINGS.get(guild.id, {})
    if payload.channel_id == SORIHAM_CHANNEL_ID and gs.get("soriham_panel_message") == payload.message_id:
        gs.pop("soriham_panel_message", None)
        save_settings(GUILD_SETTINGS)
        await ensure_soriham_panel(guild)
    elif payload.channel_id == REQUEST_CHANNEL_ID and gs.get("request_panel_message") == payload.message_id:
        gs.pop("request_panel_message", None)
        save_settings(GUILD_SETTINGS)
        await ensure_request_panel(guild)

# ================= [ 입장 / 퇴장 / 인증 ] =================
@bot.event
async def on_member_join(member: discord.Member):
    guild = member.guild
    if member.bot:
        return

    auth_channel = guild.get_channel(AUTH_CHANNEL_ID)
    if auth_channel:
        embed = discord.Embed(
            title=f"안녕하세요 {member.display_name}님!"[:256],
            description=AUTH_EMBED_CONTENT,
            color=discord.Color.blurple(), timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        try:
            # 제목 안에서는 멘션이 표시되지 않아, 멘션은 임베드 밖에 보냅니다.
            await auth_channel.send(content=member.mention, embed=embed, allowed_mentions=discord.AllowedMentions(users=True))
        except discord.HTTPException as exc:
            print(f"인증 안내 메세지 전송 실패: {exc}")

    join_channel = guild.get_channel(JOIN_LOG_CHANNEL_ID)
    if join_channel:
        now = discord.utils.utcnow()
        embed = discord.Embed(title=JOIN_EMBED_TITLE, description=JOIN_EMBED_DESCRIPTION, color=discord.Color.green(), timestamp=now)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="계정생성", value=format_kst(member.created_at), inline=True)
        embed.add_field(name="서버입장", value=format_kst(now), inline=True)
        embed.add_field(name="들어온 유저", value=member.mention, inline=False)
        try:
            await join_channel.send(embed=embed, allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False))
        except discord.HTTPException as exc:
            print(f"입장 임베드 전송 실패: {exc}")

@bot.event
async def on_member_remove(member: discord.Member):
    guild = member.guild
    leave_channel = guild.get_channel(LEAVE_LOG_CHANNEL_ID)
    if leave_channel is None:
        return
    now = discord.utils.utcnow()
    embed = discord.Embed(title=LEAVE_EMBED_TITLE, description=LEAVE_EMBED_DESCRIPTION, color=discord.Color.red(), timestamp=now)
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="계정생성", value=format_kst(member.created_at), inline=True)
    embed.add_field(name="서버퇴장", value=format_kst(now), inline=True)
    embed.add_field(name="나간사람", value=member.mention, inline=False)
    try:
        await leave_channel.send(embed=embed, allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False))
    except discord.HTTPException as exc:
        print(f"퇴장 임베드 전송 실패: {exc}")

# ================= [ 자동 검열 / 자동 경고 / 번역 ] =================
@bot.event
async def on_message(message: discord.Message):
    if not message.guild or message.author.bot or not isinstance(message.author, discord.Member):
        return

    settings = GUILD_SETTINGS.get(message.guild.id, {})
    content = message.content or ""
    folded_content = content.casefold()

    matched_warn = next((w for w in AUTO_WARN_WORDS if w.casefold() in folded_content), None)
    if matched_warn is not None:
        try:
            await message.delete()
        except discord.HTTPException as exc:
            print(f"경고단어 메시지 삭제 실패: {exc}")
        reason = f"자동 경고 단어 [{matched_warn}] 포함 메시지 작성\n포착된 메시지: ||{content}||"[:1500]
        await punish_user(message.guild, message.author, reason, "시스템 자동 검열")
        return

    matched_censor = next((w for w in CENSOR_WORDS if w.casefold() in folded_content), None)
    if matched_censor is not None:
        try:
            await message.delete()
        except discord.HTTPException as exc:
            print(f"검열단어 메시지 삭제 실패: {exc}")
        safe_content = content[:1900]
        try:
            await message.channel.send(
                f"🔒 {message.author.mention}님의 메시지가 검열 단어를 포함해 스포일러 처리되었습니다.\n||{safe_content}||",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException as exc:
            print(f"검열 메시지 재게시 실패: {exc}")
        return

    queue_tts(message)

    modes = settings.get("translation_modes", {})
    language = modes.get(str(message.author.id)) if isinstance(modes, dict) else None
    if language in TRANSLATION_LANGUAGE_NAMES and content.strip() and not content.startswith("/"):
        try:
            translated = await translate_text(content[:1500], language)
            await message.reply(
                f"🌐 **{TRANSLATION_LANGUAGE_NAMES[language]} 번역**\n{translated[:1900]}",
                mention_author=False, allowed_mentions=discord.AllowedMentions.none(),
            )
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, IndexError, TypeError) as exc:
            print(f"자동 번역 실패 (user={message.author.id}): {type(exc).__name__}: {exc}")

    await bot.process_commands(message)

# ================= [ 명령어 등록 ] =================
def _reg(name: str, description: str, callback, admin: bool = False):
    command = app_commands.Command(name=name, description=description[:100], callback=callback)
    if admin:
        command = app_commands.default_permissions(administrator=True)(command)
    bot.tree.add_command(command)

_reg("번역시작", "선택한 언어로 이후 보내는 메시지를 자동 번역해 원문에 답장합니다. (모든 멤버 사용 가능)", translate_cb)
_reg("tts시작", "내가 있는 음성방에서 채팅을 읽어줍니다. (모든 멤버 사용 가능)", tts_start_cb)
_reg("tts종료", "TTS를 종료합니다.", tts_stop_cb)
_reg("번역중지", "자동 번역을 중지합니다.", stop_translation_cb)
_reg("인증완료", "대기자에게 역할을 지급해 인증을 승인합니다.", approve_user_cb, admin=True)
_reg("경고", "멤버에게 경고를 적용합니다. (타임아웃 + 경고 역할)", manual_punish_cb, admin=True)
_reg("경고삭제", "타임아웃을 풀고 경고 단계를 1단계 감면합니다.", clear_punish_cb, admin=True)
_reg("추방", "멤버를 서버에서 영구 차단합니다.", ban_member_cb, admin=True)
_reg("추방해제", "차단된 유저 목록에서 선택해 차단을 해제합니다.", unban_member_cb, admin=True)
_reg("청소", "현재 채널을 동일 설정으로 새로 만들어 메시지를 비웁니다.", clean_channel_cb, admin=True)
_reg("역할지급", "선택한 멤버에게 역할을 지급합니다.", give_role_cb, admin=True)
_reg("이벤트", "팝업에서 만료일을 선택해 이벤트를 생성합니다.", event_create_cb, admin=True)
_reg("점수지급", "진행 중인 이벤트의 점수를 지급합니다.", score_add_cb, admin=True)
_reg("점수제거", "진행 중인 이벤트의 점수를 제거합니다.", score_remove_cb, admin=True)
_reg("이벤트종료", "진행 중인 이벤트를 종료하고 최종 순위를 발표합니다.", event_end_cb, admin=True)

class NattoBotReady:
    pass

@bot.event
async def on_ready():
    for guild in bot.guilds:
        try:
            await ensure_soriham_panel(guild)
            await ensure_request_panel(guild)
            await refresh_event_buttons(guild)
            async with get_lock(guild.id):
                await publish_patch_note(guild)
                await publish_guides(guild)
        except discord.HTTPException as exc:
            print(f"서버 {guild.id} 시작 작업 실패: {exc}")
    if not event_deadline_loop.is_running():
        event_deadline_loop.start()
    print(f"✅ {bot.user} 로그인 완료 (discord.py {discord.__version__})")

@bot.event
async def on_guild_join(guild: discord.Guild):
    try:
        await ensure_soriham_panel(guild)
    except discord.HTTPException as exc:
        print(f"새 서버 {guild.id} 마음의소리 패널 생성 실패: {exc}")

# ================= [ 실행 ] =================
if __name__ == "__main__":
    import time
    keep_alive()
    time.sleep(10)
    try:
        bot.run(os.getenv("DISCORD_TOKEN"))
    except discord.HTTPException as e:
        print(f"⚠️ 로그인 실패 (status={e.status}). 10분 대기 후 종료합니다.")
        time.sleep(600)
        raise
