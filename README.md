# NewAPI 模型健康与排行榜

AstrBot 插件 — 查看模型健康度、使用排行榜、渠道状态，支持 LLM 自然语言转述。

## 功能

### 🏥 模型健康度
- 成功率、平均延迟、TPS（每秒输出 Token 数）
- 最近趋势（分段成功率箭头）
- 异常模型自动标红（可配置阈值）
- 单模型详情：按分组显示成功率/延迟/TTFT/TPS

### 🏆 使用排行榜
- 模型 Token 用量排名 + 占比 + 增长率
- 厂商排行 + 模型数 + 头部模型
- 涨跌榜（排名变化）
- 支持 today / week / month / year 时间段

### 📡 渠道健康
- 已禁用渠道列表
- 余额不足预警（< $5）
- 正常渠道一览

### 📊 日志统计
- 总消费额
- RPM（每分钟请求数）
- TPM（每分钟 Token 数）

### 🤖 LLM 自然语言转述
7 个 LLM 工具，让 AI 用自然语言回答：
- "站子怎么样？" → 全站健康简报
- "模型健康吗？" → 健康报告
- "哪个模型用得最多？" → 排行榜
- "渠道有异常吗？" → 渠道健康
- "DeepSeek-V3.2 表现怎么样？" → 单模型详情

## 命令列表

| 命令 | 别名 | 说明 |
|------|------|------|
| `niko_nbrief` | 简报, 站子简报 | 全站健康简报 |
| `niko_nstatus` | 系统状态, 站子状态 | 系统状态 |
| `niko_nhealth [小时]` | 模型健康, 健康报告 | 模型健康报告 |
| `niko_nmodel <名> [小时]` | 模型详情, 查模型 | 单模型详情 |
| `niko_nrank [周期] [N]` | 排行榜, 使用排行 | 使用排行榜 |
| `niko_nchannel [页]` | 渠道状态, 渠道健康 | 渠道健康 |
| `niko_nstat [小时]` | 日志统计, 消费统计 | 日志统计 |
| `niko_nhelp` | 健康帮助, nh帮助 | 帮助信息 |

## 配置

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `base_url` | NewAPI 地址 | — |
| `admin_token` | 管理员 API Token (sk-xxx) | — |
| `admin_user_id` | 管理员用户 ID | 1 |
| `quota_per_usd` | 额度换算比例 | 500000 |
| `request_timeout` | 请求超时（秒） | 15 |
| `min_success_rate` | 健康阈值：最低成功率(%) | 80 |
| `max_latency_ms` | 健康阈值：最大延迟(ms) | 60000 |
| `ranking_top_n` | 排行榜显示条数 | 10 |
| `ranking_default_period` | 排行榜默认时间段 | week |
| `perf_metrics_hours` | 健康数据统计窗口(小时) | 24 |

## API 端点

| 端点 | 认证 | 用途 |
|------|------|------|
| `GET /api/perf-metrics/summary` | 公开 | 模型健康摘要 |
| `GET /api/perf-metrics?model=xxx` | 公开 | 单模型详情 |
| `GET /api/rankings?period=week` | 用户认证 | 使用排行榜 |
| `GET /api/log/stat` | 管理员认证 | 日志统计 |
| `GET /api/channel/` | 管理员认证 | 渠道列表 |
| `GET /api/status` | 公开 | 系统状态 |

## 安装

将本插件放入 AstrBot 的 `data/plugins/` 目录，在 WebUI 中配置 `base_url` 和 `admin_token` 后重启。

## 兼容性

- AstrBot >= 4.16.0
- NewAPI（QuantumNous/new-api）带 perf-metrics 和 rankings 功能的版本
