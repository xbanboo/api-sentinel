"""Rich terminal reporter for API Sentinel results."""

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from .probes import Verdict, ProbeResult, TokenUsage

console = Console()

VERDICT_STYLES = {
    Verdict.PASS: ("✅ 正常", "green"),
    Verdict.WARN: ("⚠️  可疑", "yellow"),
    Verdict.FAIL: ("🚨 异常", "red bold"),
    Verdict.ERROR: ("❌ 错误", "red"),
    Verdict.SKIP: ("⏭️  跳过", "dim"),
}


def print_banner():
    banner = Text()
    banner.append("🔍 API Sentinel", style="bold cyan")
    banner.append(" v0.1.0", style="dim")
    banner.append(" — AI API 中转站诚信检测", style="cyan")
    console.print(Panel(banner, box=box.DOUBLE, border_style="cyan"))


def print_security_notice():
    """Print security and privacy notice to reassure users."""
    notice = Text()
    notice.append("🔒 安全声明\n", style="bold")
    notice.append("• 本工具是开源软件，所有代码可审计\n", style="dim")
    notice.append("• 你的 API Key 仅用于向你指定的 API 地址发送请求\n", style="dim")
    notice.append("• 本工具不会存储、上传、或传输你的 API Key 到任何第三方\n", style="dim")
    notice.append("• 所有请求仅发往你指定的 --base-url 地址，无其他网络通信", style="dim")
    console.print(Panel(notice, border_style="green", box=box.ROUNDED, padding=(0, 1)))
    console.print()


def print_target_info(base_url: str, model: str, probes: list[str]):
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="bold")
    table.add_column()
    table.add_row("📋 目标", base_url)
    table.add_row("🏷️  声称模型", model)
    table.add_row("🔧 检测项目", ", ".join(probes))
    console.print(table)
    console.print()


def print_probe_result(result: ProbeResult):
    label, style = VERDICT_STYLES.get(result.verdict, ("❓ 未知", "white"))

    # Header
    header = Text()
    header.append(f"{result.summary}", style=style)
    console.print(Panel(
        header,
        title=f"[bold]{result.probe_name.upper()}[/bold] {label}",
        title_align="left",
        border_style=style.split()[0] if " " in style else style,
        padding=(0, 1),
    ))

    # Details
    if result.details:
        for detail in result.details:
            console.print(f"  {detail}")

    # Token usage for this probe
    if result.tokens.total_tokens > 0:
        console.print(
            f"  [dim]💰 本项消耗: {result.tokens.total_tokens} tokens "
            f"({result.tokens.prompt_tokens} in + {result.tokens.completion_tokens} out, "
            f"{result.tokens.request_count} 次请求)[/dim]"
        )

    # Limitations
    if result.limitations:
        console.print(f"  [dim]⚠️  局限性:[/dim]")
        for lim in result.limitations:
            console.print(f"    [dim]- {lim}[/dim]")

    console.print()


def print_final_verdict(results: list[ProbeResult], model: str):
    console.rule("[bold]综合判定[/bold]", style="cyan")
    console.print()

    fail_count = sum(1 for r in results if r.verdict == Verdict.FAIL)
    warn_count = sum(1 for r in results if r.verdict == Verdict.WARN)
    pass_count = sum(1 for r in results if r.verdict == Verdict.PASS)

    # Collect suspected models
    suspects = {}
    for r in results:
        if r.suspected_model:
            key = r.suspected_model.lower()
            if key not in suspects:
                suspects[key] = {"name": r.suspected_model, "confidence": 0, "sources": []}
            suspects[key]["confidence"] = max(suspects[key]["confidence"], r.confidence)
            suspects[key]["sources"].append(r.probe_name)

    # Overall risk
    if fail_count >= 2:
        risk_level = "🚨 高风险"
        risk_style = "red bold"
        risk_desc = "多项检测发现严重异常，模型替换可能性很高"
        confidence = min(0.98, max(r.confidence for r in results if r.verdict == Verdict.FAIL) + fail_count * 0.1)
    elif fail_count == 1:
        risk_level = "⚠️  中风险"
        risk_style = "yellow bold"
        risk_desc = "单项检测发现异常，存在替换可能但需更多证据"
        confidence = max(r.confidence for r in results if r.verdict == Verdict.FAIL)
    elif warn_count >= 2:
        risk_level = "⚠️  低风险"
        risk_style = "yellow"
        risk_desc = "多项可疑但均不确定，建议增加测试轮数或使用 compare 模式"
        confidence = 0.4
    elif warn_count == 1:
        risk_level = "🟡 轻微可疑"
        risk_style = "yellow dim"
        risk_desc = "有轻微偏差，可能是正常波动"
        confidence = 0.3
    else:
        risk_level = "✅ 正常"
        risk_style = "green bold"
        risk_desc = "各项检测均未发现模型替换的迹象"
        confidence = 0.1

    console.print(f"  {risk_level}", style=risk_style)
    console.print(f"  {risk_desc}")
    console.print()

    # Summary table
    table = Table(box=box.SIMPLE, padding=(0, 2))
    table.add_column("检测项", style="bold")
    table.add_column("结果")
    table.add_column("置信度")
    table.add_column("嫌疑模型")
    table.add_column("消耗 tokens", justify="right")

    total_tokens = TokenUsage()
    for r in results:
        label, style = VERDICT_STYLES.get(r.verdict, ("❓", "white"))
        conf_str = f"{r.confidence:.0%}" if r.confidence > 0 else "-"
        tok_str = f"{r.tokens.total_tokens:,}" if r.tokens.total_tokens > 0 else "-"
        table.add_row(
            r.probe_name,
            Text(label, style=style),
            conf_str,
            r.suspected_model or "-",
            tok_str,
        )
        total_tokens.prompt_tokens += r.tokens.prompt_tokens
        total_tokens.completion_tokens += r.tokens.completion_tokens
        total_tokens.total_tokens += r.tokens.total_tokens
        total_tokens.request_count += r.tokens.request_count

    console.print(table)

    # Suspect
    if suspects:
        console.print()
        top_suspect = max(suspects.values(), key=lambda x: x["confidence"])
        console.print(
            f"  💡 该中转站最可能将 [bold]{model}[/bold] 替换为 "
            f"[bold red]{top_suspect['name']}[/bold red]",
        )
        console.print(
            f"     综合置信度: [bold]{confidence:.0%}[/bold]"
            f"  (来源: {', '.join(top_suspect['sources'])})"
        )

    # ── Token cost summary ──
    console.print()
    console.rule("[dim]本次检测消耗[/dim]", style="dim")
    console.print(
        f"  📊 总计: [bold]{total_tokens.total_tokens:,}[/bold] tokens "
        f"({total_tokens.prompt_tokens:,} input + {total_tokens.completion_tokens:,} output)"
    )
    console.print(f"  📡 API 请求: [bold]{total_tokens.request_count}[/bold] 次")

    # Rough cost estimates
    _print_cost_estimate(model, total_tokens)

    # ── Advice ──
    console.print()
    if fail_count > 0:
        console.print("  💡 建议: 联系中转站服务商质询，或切换至官方 API", style="dim")
    elif warn_count > 0:
        console.print("  💡 建议: 增加测试轮数 (--rounds 10) 或使用 compare 模式进一步验证", style="dim")
    else:
        console.print("  💡 当前检测未发现问题，但建议定期复检", style="dim")

    # ── Methodology notice ──
    console.print()
    console.print(Panel(
        Text.from_markup(
            "[bold]⚠️  关于检测结果的说明[/bold]\n\n"
            "本工具的检测结果是[bold]概率性判断[/bold]，不是确定性结论。\n\n"
            "[bold]「通过」不代表绝对安全[/bold] — 技术成熟的中转站可以针对性地规避所有检测。\n"
            "元数据可以伪造、身份回答可以屏蔽、延迟可以人为添加、标定题可以特殊路由。\n\n"
            "[bold]「异常」也不代表一定造假[/bold] — 网络波动、模型更新、中转站缓存等\n"
            "都可能导致误报。建议多次检测、多维度交叉验证。\n\n"
            "最可靠的方式始终是：[bold]使用官方 API + compare 模式双路对比[/bold]。"
        ),
        border_style="yellow",
        box=box.ROUNDED,
        padding=(0, 1),
    ))
    console.print()


def _print_cost_estimate(model: str, tokens: TokenUsage):
    """Print rough cost estimate based on known model pricing."""
    # Prices per 1M tokens (input, output) in USD — approximate
    PRICING = {
        "claude-opus-4": (15.0, 75.0),
        "claude-sonnet-4": (3.0, 15.0),
        "claude-haiku-4": (0.8, 4.0),
        "gpt-4o": (2.5, 10.0),
        "gpt-4o-mini": (0.15, 0.6),
        "o1": (15.0, 60.0),
        "o3-mini": (1.1, 4.4),
        "gpt-3.5-turbo": (0.5, 1.5),
        "gemini-2.5-pro": (1.25, 10.0),
        "gemini-2.0-flash": (0.1, 0.4),
    }

    model_lower = model.lower()
    matched_price = None
    for key, price in PRICING.items():
        if key in model_lower:
            matched_price = price
            break

    if matched_price:
        input_cost = (tokens.prompt_tokens / 1_000_000) * matched_price[0]
        output_cost = (tokens.completion_tokens / 1_000_000) * matched_price[1]
        total_cost = input_cost + output_cost
        console.print(
            f"  💵 按 {model} 官方价估算: ~${total_cost:.4f} USD "
            f"(如果中转站加价请自行换算)"
        )
    else:
        console.print(f"  💵 费用估算: 未找到 {model} 的定价信息，请自行计算")
