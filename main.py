"""
NewAPI 模型健康与排行榜 AstrBot 插件 v1.0.0
- 模型健康度：成功率、延迟、TPS、趋势
- 使用排行榜：模型/厂商 Token 用量排名
- 渠道状态：渠道健康一览
- 日志统计：消费额、RPM、TPM
- LLM 工具：自然语言转述健康报告
"""

import json
import time
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import urllib.parse

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register


@register(
    "newapi_health",
    "渡鸦",
    "查看模型健康度、使用排行榜、渠道状态，支持 LLM 自然语言转述",
    "1.0.0",
)
class NewAPIHealth(Star):
    """NewAPI 模型健康与排行榜插件"""

    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.base_url: str = config.get("base_url", "").rstrip("/")
        self.admin_token: str = config.get("admin_token", "").strip()
        self.admin_user_id: int = int(config.get("admin_user_id", 1))
        self.quota_per_usd: int = int(config.get("quota_per_usd", 500000))
        self.timeout: int = int(config.get("request_timeout", 15))
        self.min_success_rate: float = float(config.get("min_success_rate", 80))
        self.max_latency_ms: int = int(config.get("max_latency_ms", 60000))
        self.ranking_top_n: int = int(config.get("ranking_top_n", 10))
        self.ranking_default_period: str = config.get("ranking_default_period", "week")
        self.perf_hours: int = int(config.get("perf_metrics_hours", 24))
        logger.info(f"[NewAPIHealth] v1.0.0 已加载，目标: {self.base_url}")

    # ═══════════════════════════════════════════════════════════
    # HTTP 工具
    # ═══════════════════════════════════════════════════════════

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.admin_token}",
            "New-Api-User": str(self.admin_user_id),
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        }

    def _check_config(self) -> str:
        """检查必需配置是否已填写，返回错误信息或空字符串"""
        if not self.base_url:
            return "❌ 未配置 base_url，请在插件设置中填写 NewAPI 地址（如 https://tizenry.xyz）"
        if not self.admin_token:
            return "❌ 未配置 admin_token，请在插件设置中填写管理员 API Token（sk-xxx）"
        return ""

    def _get(self, path: str) -> Dict[str, Any]:
        err = self._check_config()
        if err:
            return {"success": False, "message": err}
        url = f"{self.base_url}{path}"
        req = Request(url=url, method="GET")
        for k, v in self._headers().items():
            req.add_header(k, v)
        try:
            with urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read())
        except HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            detail = ""
            if body:
                try:
                    err_json = json.loads(body)
                    detail = err_json.get("message", body[:200])
                except Exception:
                    detail = body[:200]
            msg = f"HTTP {e.code}: {e.reason}"
            if detail:
                msg += f" — {detail}"
            logger.warning(f"[NewAPIHealth] GET {path} 失败: {msg}")
            return {"success": False, "message": msg}
        except URLError as e:
            return {"success": False, "message": f"连接失败: {e.reason}"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    # ═══════════════════════════════════════════════════════════
    # 格式化工具
    # ═══════════════════════════════════════════════════════════

    def _fmt_quota(self, quota: int) -> str:
        usd = quota / self.quota_per_usd
        if usd >= 1:
            return f"${usd:.2f}"
        return f"${usd:.4f}"

    def _fmt_tokens(self, tokens: int) -> str:
        if tokens >= 1_000_000_000:
            return f"{tokens / 1_000_000_000:.1f}B"
        if tokens >= 1_000_000:
            return f"{tokens / 1_000_000:.1f}M"
        if tokens >= 1_000:
            return f"{tokens / 1_000:.1f}K"
        return str(tokens)

    def _fmt_latency(self, ms: int) -> str:
        if ms >= 1000:
            return f"{ms / 1000:.1f}s"
        return f"{ms}ms"

    def _fmt_percent(self, val: float) -> str:
        return f"{val:.1f}%"

    def _health_icon(self, success_rate: float, latency_ms: int) -> str:
        if success_rate < self.min_success_rate or latency_ms > self.max_latency_ms:
            return "🔴"
        if success_rate >= 95 and latency_ms <= self.max_latency_ms * 0.5:
            return "🟢"
        return "🟡"

    def _fmt_trend(self, rates: List[float]) -> str:
        """将最近几段成功率格式为趋势箭头"""
        if not rates:
            return ""
        arrows = []
        for r in rates:
            if r >= 95:
                arrows.append("🟢")
            elif r >= 80:
                arrows.append("🟡")
            else:
                arrows.append("🔴")
        return "".join(arrows)

    def _short_name(self, name: str, max_len: int = 30) -> str:
        if len(name) <= max_len:
            return name
        return name[:max_len - 1] + "…"

    # ═══════════════════════════════════════════════════════════
    # 数据获取层
    # ═══════════════════════════════════════════════════════════

    def _get_perf_summary(self, hours: int = 0) -> Dict[str, Any]:
        h = hours or self.perf_hours
        return self._get(f"/api/perf-metrics/summary?hours={h}")

    def _get_perf_detail(self, model: str, hours: int = 0) -> Dict[str, Any]:
        h = hours or self.perf_hours
        encoded = urllib.parse.quote(model)
        return self._get(f"/api/perf-metrics?model={encoded}&hours={h}")

    def _get_rankings(self, period: str = "") -> Dict[str, Any]:
        p = period or self.ranking_default_period
        return self._get(f"/api/rankings?period={p}")

    def _get_log_stat(self, hours: int = 0) -> Dict[str, Any]:
        h = hours or 24
        now = int(time.time())
        start = now - h * 3600
        return self._get(f"/api/log/stat?start_timestamp={start}&end_timestamp={now}")

    def _get_channels(self, page: int = 1, size: int = 100) -> Dict[str, Any]:
        return self._get(f"/api/channel/?p={page}&size={size}")

    def _get_status(self) -> Dict[str, Any]:
        return self._get("/api/status")

    # ═══════════════════════════════════════════════════════════
    # 报告生成层
    # ═══════════════════════════════════════════════════════════

    def _build_health_report(self, hours: int = 0, top_n: int = 0) -> str:
        """生成模型健康报告"""
        resp = self._get_perf_summary(hours)
        if not resp.get("success"):
            return f"❌ 获取健康数据失败: {resp.get('message', '未知错误')}"

        models = resp.get("data", {}).get("models", [])
        if not models:
            return "📭 没有性能数据（可能最近没有 API 调用）"

        h = hours or self.perf_hours
        n = top_n or self.ranking_top_n

        # 按成功率排序：异常的排前面
        models_sorted = sorted(models, key=lambda m: m.get("success_rate", 0))

        lines = [f"🏥 模型健康报告（最近{h}小时，共{len(models)}个模型）"]
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        # 异常模型
        abnormal = [m for m in models if m.get("success_rate", 100) < self.min_success_rate or m.get("avg_latency_ms", 0) > self.max_latency_ms]
        if abnormal:
            lines.append(f"⚠️ 异常模型 ({len(abnormal)}个):")
            for m in abnormal[:n]:
                sr = m.get("success_rate", 0)
                lat = m.get("avg_latency_ms", 0)
                tps = m.get("avg_tps", 0)
                trend = self._fmt_trend(m.get("recent_success_rates", []))
                icon = self._health_icon(sr, lat)
                lines.append(
                    f"  {icon} {self._short_name(m['model_name'])}\n"
                    f"      成功率 {self._fmt_percent(sr)} | 延迟 {self._fmt_latency(lat)} | TPS {tps:.1f} {trend}"
                )
            lines.append("")

        # 正常模型（按成功率降序）
        normal = [m for m in models if m.get("success_rate", 0) >= self.min_success_rate and m.get("avg_latency_ms", 0) <= self.max_latency_ms]
        normal_sorted = sorted(normal, key=lambda m: m.get("success_rate", 0), reverse=True)
        if normal_sorted:
            lines.append(f"✅ 正常模型 ({len(normal_sorted)}个，前{n}名):")
            for m in normal_sorted[:n]:
                sr = m.get("success_rate", 0)
                lat = m.get("avg_latency_ms", 0)
                tps = m.get("avg_tps", 0)
                trend = self._fmt_trend(m.get("recent_success_rates", []))
                icon = self._health_icon(sr, lat)
                lines.append(
                    f"  {icon} {self._short_name(m['model_name'])}\n"
                    f"      成功率 {self._fmt_percent(sr)} | 延迟 {self._fmt_latency(lat)} | TPS {tps:.1f} {trend}"
                )

        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        total = len(models)
        avg_sr = sum(m.get("success_rate", 0) for m in models) / total if total else 0
        avg_lat = sum(m.get("avg_latency_ms", 0) for m in models) / total if total else 0
        lines.append(f"📊 全站平均: 成功率 {self._fmt_percent(avg_sr)} | 延迟 {self._fmt_latency(int(avg_lat))}")
        if abnormal:
            lines.append(f"🔴 {len(abnormal)}个模型异常需关注")

        return "\n".join(lines)

    def _build_ranking_report(self, period: str = "", top_n: int = 0) -> str:
        """生成使用排行榜报告"""
        resp = self._get_rankings(period)
        if not resp.get("success"):
            return f"❌ 获取排行榜失败: {resp.get('message', '未知错误')}"

        data = resp.get("data", {})
        p = period or self.ranking_default_period
        n = top_n or self.ranking_top_n
        period_map = {"today": "今天", "week": "本周", "month": "本月", "year": "本年"}
        period_label = period_map.get(p, p)

        models = data.get("models", [])
        vendors = data.get("vendors", [])

        lines = [f"🏆 使用排行榜 — {period_label}"]

        # 模型排行
        if models:
            lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append(f"📱 模型 Token 排行 (Top {min(n, len(models))}):")
            for m in models[:n]:
                rank = m.get("rank", 0)
                name = m.get("model_name", "?")
                vendor = m.get("vendor", "?")
                tokens = m.get("total_tokens", 0)
                share = m.get("share", 0)
                growth = m.get("growth_pct", 0)
                prev = m.get("previous_rank")
                delta = ""
                if prev is not None:
                    diff = prev - rank
                    if diff > 0:
                        delta = f" ⬆{diff}"
                    elif diff < 0:
                        delta = f" ⬇{abs(diff)}"
                growth_str = f" (+{growth:.0f}%)" if growth > 0 else (f" ({growth:.0f}%)" if growth < 0 else "")
                lines.append(
                    f"  {rank}. {self._short_name(name)} [{vendor}]\n"
                    f"      {self._fmt_tokens(tokens)} tokens | 占比 {self._fmt_percent(share * 100)}{growth_str}{delta}"
                )

        # 厂商排行
        if vendors:
            lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append(f"🏢 厂商排行 (Top {min(n, len(vendors))}):")
            for v in vendors[:n]:
                rank = v.get("rank", 0)
                name = v.get("vendor", "?")
                tokens = v.get("total_tokens", 0)
                share = v.get("share", 0)
                models_count = v.get("models_count", 0)
                top_model = v.get("top_model", "?")
                growth = v.get("growth_pct", 0)
                growth_str = f" (+{growth:.0f}%)" if growth > 0 else (f" ({growth:.0f}%)" if growth < 0 else "")
                lines.append(
                    f"  {rank}. {name} — {self._fmt_tokens(tokens)} tokens | 占比 {self._fmt_percent(share * 100)} | {models_count}个模型{growth_str}"
                )

        # 涨跌榜
        movers = data.get("top_movers", [])
        droppers = data.get("top_droppers", [])
        if movers:
            lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append("📈 涨幅榜:")
            for m in movers[:5]:
                lines.append(f"  ⬆ {self._short_name(m.get('model_name', '?'))} #{m.get('current_rank', '?')} (+{m.get('growth_pct', 0):.0f}%)")
        if droppers:
            lines.append("📉 跌幅榜:")
            for m in droppers[:5]:
                lines.append(f"  ⬇ {self._short_name(m.get('model_name', '?'))} #{m.get('current_rank', '?')} ({m.get('growth_pct', 0):.0f}%)")

        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        return "\n".join(lines)

    def _build_channel_report(self, page: int = 1) -> str:
        """生成渠道健康报告"""
        resp = self._get_channels(page, 100)
        if not resp.get("success"):
            return f"❌ 获取渠道数据失败: {resp.get('message', '未知错误')}"

        d = resp.get("data", {})
        items = d.get("items", [])
        total = d.get("total", 0)
        if not items:
            return "📭 没有渠道数据"

        active = [ch for ch in items if ch.get("status", 1) == 1]
        disabled = [ch for ch in items if ch.get("status", 1) != 1]
        low_balance = [ch for ch in active if ch.get("balance", 0) and ch.get("balance", 0) < 5]

        lines = [f"📡 渠道健康报告（共{total}个渠道）"]
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        if disabled:
            lines.append(f"🚫 已禁用渠道 ({len(disabled)}个):")
            for ch in disabled[:10]:
                lines.append(f"  #{ch['id']} {self._short_name(ch.get('name', '?'))}")
            lines.append("")

        if low_balance:
            lines.append(f"⚠️ 余额不足渠道 ({len(low_balance)}个，余额 < $5):")
            for ch in low_balance[:10]:
                bal = ch.get("balance", 0)
                lines.append(f"  #{ch['id']} {self._short_name(ch.get('name', '?'))} | 余额 ${bal:.2f}")
            lines.append("")

        lines.append(f"✅ 正常渠道 ({len(active)}个):")
        for ch in active[:15]:
            bal = ch.get("balance", 0)
            bal_str = f"${bal:.2f}" if bal else "?"
            models_count = len(ch.get("models", "").split(",")) if ch.get("models") else 0
            lines.append(
                f"  #{ch['id']} {self._short_name(ch.get('name', '?'))} "
                f"| 类型{ch.get('type', '?')} | 余额{bal_str} | {models_count}模型"
            )

        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        summary_parts = [f"总计{total}", f"启用{len(active)}", f"禁用{len(disabled)}"]
        if low_balance:
            summary_parts.append(f"余额不足{len(low_balance)}")
        lines.append(" | ".join(summary_parts))

        return "\n".join(lines)

    def _build_logstat_report(self, hours: int = 24) -> str:
        """生成日志统计报告"""
        resp = self._get_log_stat(hours)
        if not resp.get("success"):
            return f"❌ 获取统计失败: {resp.get('message', '未知错误')}"

        data = resp.get("data", {})
        quota = data.get("quota", 0)
        rpm = data.get("rpm", 0)
        tpm = data.get("tpm", 0)

        lines = [f"📊 日志统计（最近{hours}小时）"]
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"💰 总消费: {self._fmt_quota(quota)}")
        lines.append(f"⚡ RPM: {rpm:,} (每分钟请求数)")
        lines.append(f"🔤 TPM: {self._fmt_tokens(tpm)} (每分钟Token数)")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        return "\n".join(lines)

    def _build_system_report(self) -> str:
        """生成系统状态报告"""
        resp = self._get_status()
        if not resp.get("success"):
            return f"❌ 获取状态失败: {resp.get('message', '未知错误')}"

        d = resp.get("data", {})
        uptime_s = int(time.time()) - d.get("start_time", int(time.time()))
        days = uptime_s // 86400
        hours = (uptime_s % 86400) // 3600
        mins = (uptime_s % 3600) // 60

        lines = [
            f"🖥️ {d.get('system_name', 'NewAPI')} 系统状态",
            f"├ 版本: {d.get('version', '未知') or '自编译'}",
            f"├ 运行: {days}天{hours}时{mins}分",
            f"├ 总请求: {d.get('request_count', 0):,}",
            f"├ 总消费: {self._fmt_quota(d.get('used_quota', 0))}",
            f"├ 汇率: 1 USD = {d.get('usd_exchange_rate', 7.3)} CNY",
            f"└ 额度比: {d.get('quota_per_unit', 500000):,} = $1",
        ]
        return "\n".join(lines)

    def _build_model_detail(self, model_name: str, hours: int = 0) -> str:
        """生成单个模型的详细健康报告"""
        resp = self._get_perf_detail(model_name, hours)
        if not resp.get("success"):
            return f"❌ 获取模型详情失败: {resp.get('message', '未知错误')}"

        data = resp.get("data", {})
        h = hours or self.perf_hours
        groups = data.get("groups", [])

        lines = [f"🔍 模型详情: {model_name}（最近{h}小时）"]
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        if not groups:
            lines.append("📭 没有该模型的性能数据")
            return "\n".join(lines)

        for g in groups:
            group = g.get("group", "?")
            sr = g.get("success_rate", 0)
            lat = g.get("avg_latency_ms", 0)
            ttft = g.get("avg_ttft_ms", 0)
            tps = g.get("avg_tps", 0)
            icon = self._health_icon(sr, lat)
            lines.append(
                f"  {icon} [{group}] 成功率 {self._fmt_percent(sr)} "
                f"| 延迟 {self._fmt_latency(lat)} | TTFT {self._fmt_latency(ttft)} "
                f"| TPS {tps:.1f}"
            )

        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        return "\n".join(lines)

    def _build_full_briefing(self) -> str:
        """生成全站健康简报（汇总所有关键数据）"""
        parts = []

        # 系统状态
        parts.append(self._build_system_report())

        # 健康摘要
        health = self._build_health_report(top_n=5)
        parts.append(health)

        # 日志统计
        stat = self._build_logstat_report(24)
        parts.append(stat)

        return "\n\n".join(parts)

    # ═══════════════════════════════════════════════════════════
    # LLM 工具 — 让 AI 用自然语言转述健康数据
    # ═══════════════════════════════════════════════════════════

    @filter.llm_tool(name="newapi_health_briefing")
    async def tool_health_briefing(self, event: AstrMessageEvent):
        '''获取 NewAPI 全站健康简报，包括系统状态、模型成功率/延迟/TPS 概览、异常模型列表、以及最近24小时的消费统计。用户询问"站子怎么样"、"模型健康吗"、"有没有异常"等问题时使用此工具。
        '''
        return self._build_full_briefing()

    @filter.llm_tool(name="newapi_model_health")
    async def tool_model_health(self, event: AstrMessageEvent, hours: int = 24, top_n: int = 10):
        '''获取所有模型的健康度报告，包括成功率、平均延迟、TPS（每秒输出Token数）和最近趋势。低于阈值的模型会被标记为异常。

        Args:
            hours(int): 统计时间窗口（小时），默认24
            top_n(int): 每类最多显示多少个模型，默认10
        '''
        return self._build_health_report(hours, top_n)

    @filter.llm_tool(name="newapi_model_detail")
    async def tool_model_detail(self, event: AstrMessageEvent, model_name: str, hours: int = 24):
        '''查询指定模型的详细健康数据，按分组显示成功率、延迟、首Token延迟(TTFT)、TPS。

        Args:
            model_name(string): 模型名称（需要和 NewAPI 中的模型名完全一致，如 "DeepSeek-V3.2"）
            hours(int): 统计时间窗口（小时），默认24
        '''
        return self._build_model_detail(model_name, hours)

    @filter.llm_tool(name="newapi_rankings")
    async def tool_rankings(self, event: AstrMessageEvent, period: str = "week", top_n: int = 10):
        '''获取模型和厂商的使用量排行榜，包括Token总量、占比、增长率、涨跌榜。

        Args:
            period(string): 统计时间段 — today(今天) / week(本周) / month(本月) / year(本年)，默认 week
            top_n(int): 每类最多显示多少名，默认10
        '''
        return self._build_ranking_report(period, top_n)

    @filter.llm_tool(name="newapi_channel_health")
    async def tool_channel_health(self, event: AstrMessageEvent, page: int = 1):
        '''获取渠道健康报告，包括已禁用渠道、余额不足渠道、正常渠道列表。

        Args:
            page(int): 页码，从1开始，每页100个渠道
        '''
        return self._build_channel_report(page)

    @filter.llm_tool(name="newapi_log_stats")
    async def tool_log_stats(self, event: AstrMessageEvent, hours: int = 24):
        '''获取最近一段时间的日志统计（总消费额、RPM每分钟请求数、TPM每分钟Token数）。

        Args:
            hours(int): 统计时间窗口（小时），默认24
        '''
        return self._build_logstat_report(hours)

    @filter.llm_tool(name="newapi_system_status")
    async def tool_system_status(self, event: AstrMessageEvent):
        '''获取 NewAPI 系统状态，包括版本、运行时间、总请求数、总消费额等。
        '''
        return self._build_system_report()

    # ═══════════════════════════════════════════════════════════
    # 传统命令
    # ═══════════════════════════════════════════════════════════

    @filter.command("niko_nhealth", alias={"模型健康", "健康报告"})
    async def cmd_health(self, event: AstrMessageEvent, hours: int = 0):
        '''查看模型健康报告: niko_nhealth [小时数]'''
        h = hours if hours > 0 else self.perf_hours
        yield event.plain_result(self._build_health_report(h))

    @filter.command("niko_nrank", alias={"排行榜", "使用排行"})
    async def cmd_rank(self, event: AstrMessageEvent, period: str = "", top_n: int = 0):
        '''查看使用排行榜: niko_nrank [today|week|month|year] [条数]'''
        yield event.plain_result(self._build_ranking_report(period, top_n))

    @filter.command("niko_nchannel", alias={"渠道状态", "渠道健康"})
    async def cmd_channel(self, event: AstrMessageEvent, page: int = 1):
        '''查看渠道健康: niko_nchannel [页码]'''
        yield event.plain_result(self._build_channel_report(page))

    @filter.command("niko_nstat", alias={"日志统计", "消费统计"})
    async def cmd_stat(self, event: AstrMessageEvent, hours: int = 24):
        '''查看日志统计: niko_nstat [小时数]'''
        yield event.plain_result(self._build_logstat_report(hours))

    @filter.command("niko_nmodel", alias={"模型详情", "查模型"})
    async def cmd_model_detail(self, event: AstrMessageEvent, model_name: str = "", hours: int = 0):
        '''查看单个模型详情: niko_nmodel <模型名> [小时数]'''
        if not model_name:
            yield event.plain_result("用法: niko_nmodel <模型名> [小时数]\n示例: niko_nmodel DeepSeek-V3.2")
            return
        h = hours if hours > 0 else self.perf_hours
        yield event.plain_result(self._build_model_detail(model_name, h))

    @filter.command("niko_nbrief", alias={"简报", "站子简报"})
    async def cmd_brief(self, event: AstrMessageEvent):
        '''查看全站健康简报'''
        yield event.plain_result(self._build_full_briefing())

    @filter.command("niko_nstatus", alias={"系统状态", "站子状态"})
    async def cmd_status(self, event: AstrMessageEvent):
        '''查看系统状态'''
        yield event.plain_result(self._build_system_report())

    @filter.command("niko_nhelp", alias={"健康帮助", "nh帮助"})
    async def cmd_help(self, event: AstrMessageEvent):
        lines = [
            "🔧 NewAPI 健康与排行榜 v1.0.0",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "📡 命令列表:",
            "  niko_nbrief — 全站健康简报",
            "  niko_nstatus — 系统状态",
            "  niko_nhealth [小时] — 模型健康报告",
            "  niko_nmodel <模型名> [小时] — 单模型详情",
            "  niko_nrank [today|week|month|year] [N] — 使用排行榜",
            "  niko_nchannel [页码] — 渠道健康",
            "  niko_nstat [小时] — 日志统计(消费/RPM/TPM)",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "🤖 LLM 工具:",
            "  对 AI 说自然语言即可调用:",
            "  '站子怎么样？' → 全站简报",
            "  '模型健康吗？' → 健康报告",
            "  '哪个模型用得最多？' → 排行榜",
            "  '渠道有异常吗？' → 渠道健康",
        ]
        yield event.plain_result("\n".join(lines))
