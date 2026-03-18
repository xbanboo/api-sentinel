# 🔍 API Sentinel (API 哨兵)

**检测 AI API 中转站是否偷梁换柱的命令行工具**

Detect if AI API resellers are secretly swapping your requested model for a cheaper one.

---

## 问题背景 / Problem

许多 AI API 中转站（reseller/proxy）为了利润，会在后台偷偷将用户请求的高端模型（如 Claude Opus、GPT-4o）替换为低端模型（如 Haiku、GPT-4o-mini），赌的是用户发现不了。

This tool helps you verify whether an API proxy is actually serving the model you're paying for.

## 检测维度 / Detection Methods

| 检测维度 | 原理 | 可靠性 |
|---------|------|--------|
| 🏷️ **元数据指纹** | 检查响应中 model 字段、URL域名等是否与请求一致 | ⭐⭐⭐⭐⭐ |
| 🧠 **能力基准测试** | 用标定题测试推理/数学/代码能力，比对已知模型基线 | ⭐⭐⭐⭐ |
| ⏱️ **延迟指纹** | 测量 TTFT 和生成速度，不同模型差异显著 | ⭐⭐⭐ |
| 📊 **输出特征分析** | 统计回复长度、词汇偏好、格式习惯等分布特征 | ⭐⭐⭐ |
| 🎭 **自我认知测试** | 诱导模型暴露自身身份信息 | ⭐⭐ |

## 安装 / Install

```bash
pip install -e .
# 或直接运行
python -m api_sentinel
```

## 快速开始 / Quick Start

```bash
# 基础检测：指定中转站地址、API Key、声称的模型
api-sentinel check \
  --base-url https://your-proxy.com/v1 \
  --api-key sk-xxx \
  --model claude-opus-4-20250514

# 仅运行元数据检测（最快）
api-sentinel check \
  --base-url https://your-proxy.com/v1 \
  --api-key sk-xxx \
  --model gpt-4o \
  --probe metadata

# 完整检测（所有维度）
api-sentinel check \
  --base-url https://your-proxy.com/v1 \
  --api-key sk-xxx \
  --model claude-opus-4-20250514 \
  --probe all \
  --rounds 5

# 对比官方 API（需要官方 Key）
api-sentinel compare \
  --proxy-url https://your-proxy.com/v1 \
  --proxy-key sk-proxy-xxx \
  --official-url https://api.anthropic.com/v1 \
  --official-key sk-ant-xxx \
  --model claude-sonnet-4-20250514
```

## 输出示例 / Sample Output

```
🔍 API Sentinel v0.1.0 — AI API 中转站诚信检测
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📋 目标: https://your-proxy.com/v1
🏷️  声称模型: claude-opus-4-20250514

━━━ 检测结果 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🏷️  元数据指纹    ⚠️  异常
   → 响应 model 字段: claude-haiku-4-5-20251001 (与请求不符!)

🧠 能力基准测试   ⚠️  异常
   → 推理得分: 2/5 (Opus 基线: 5/5, Haiku 基线: 2/5)
   → 数学得分: 1/5 (Opus 基线: 5/5, Haiku 基线: 1/5)
   → 最接近模型: claude-haiku-4-5-20251001

⏱️  延迟指纹      ⚠️  异常
   → TTFT: 0.3s (Opus 典型: 1.5-3s, Haiku 典型: 0.2-0.5s)
   → 生成速度: 95 tok/s (Opus 典型: 20-40, Haiku 典型: 80-120)

📊 输出特征分析   ⚠️  异常
   → 平均回复长度: 89 tokens (Opus 典型: 200+)
   → 风格匹配: Haiku (置信度 87%)

🎭 自我认知测试   ✅ 正常
   → 未暴露异常身份信息

━━━ 综合判定 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🚨 高风险: 该中转站极可能将 claude-opus-4-20250514 替换为
   claude-haiku-4-5-20251001

   置信度: 92%
   建议: 立即停止使用该中转站，或联系服务商质询
```

## 支持的模型 / Supported Models

### Anthropic Claude
- claude-opus-4-20250514
- claude-sonnet-4-20250514
- claude-haiku-4-5-20251001

### OpenAI
- gpt-4o / gpt-4o-mini
- gpt-4-turbo / gpt-3.5-turbo
- o1 / o1-mini / o3-mini

### Google (via OpenAI-compatible API)
- gemini-2.0-flash / gemini-2.5-pro

### 图像生成模型
- dall-e-3
- nanobananapro-4k (Gemini 3 Pro Image)

## 项目结构 / Structure

```
api-sentinel/
├── api_sentinel/
│   ├── __init__.py
│   ├── cli.py              # 命令行入口
│   ├── client.py           # API 客户端封装
│   ├── reporter.py         # 结果报告输出
│   ├── probes/             # 检测探针
│   │   ├── __init__.py
│   │   ├── metadata.py     # 元数据指纹检测
│   │   ├── benchmark.py    # 能力基准测试
│   │   ├── latency.py      # 延迟指纹检测
│   │   ├── stylometry.py   # 输出特征分析
│   │   └── identity.py     # 自我认知测试
│   └── detectors/          # 模型识别器
│       ├── __init__.py
│       └── baselines.py    # 已知模型基线数据
├── tests/
├── setup.py
└── README.md
```

## 工作原理 / How It Works

1. **元数据探针**: 发送请求后检查响应头、model 字段、返回资源 URL 域名等是否与声称模型一致
2. **能力探针**: 发送预设的标定题（数学推理、逻辑、代码），将正确率与已知模型基线比对
3. **延迟探针**: 测量首 token 延迟 (TTFT) 和生成速率 (tokens/s)，与模型典型值比对
4. **风格探针**: 统计多次回复的长度分布、词汇偏好，构建风格指纹进行匹配
5. **身份探针**: 通过巧妙的 prompt 诱导模型泄露自身真实身份

## 免责声明 / Disclaimer

本工具仅供检测目的。检测结果为概率性判断，不构成法律证据。

## License

MIT
