"""CLI entry point for API Sentinel."""

import click
from rich.console import Console

from . import __version__
from .client import APIClient
from .reporter import print_banner, print_security_notice, print_target_info, print_probe_result, print_final_verdict
from .probes.metadata import MetadataProbe
from .probes.benchmark import BenchmarkProbe
from .probes.latency import LatencyProbe
from .probes.stylometry import StylometryProbe
from .probes.identity import IdentityProbe

console = Console()

ALL_PROBES = {
    "metadata": MetadataProbe,
    "benchmark": BenchmarkProbe,
    "latency": LatencyProbe,
    "stylometry": StylometryProbe,
    "identity": IdentityProbe,
}

PROBE_ORDER = ["metadata", "identity", "benchmark", "latency", "stylometry"]


@click.group()
@click.version_option(__version__)
def main():
    """🔍 API Sentinel — AI API 中转站诚信检测工具"""
    pass


@main.command()
@click.option("--base-url", required=True, help="中转站 API 地址 (如 https://proxy.com/v1)")
@click.option("--api-key", required=True, help="API Key")
@click.option("--model", required=True, help="声称的模型名称 (如 claude-opus-4-20250514)")
@click.option("--probe", default="all", help="检测项: all, metadata, benchmark, latency, stylometry, identity (逗号分隔)")
@click.option("--rounds", default=3, help="每项测试的轮数 (默认 3)")
@click.option("--format", "api_format", default="auto", type=click.Choice(["auto", "openai", "anthropic"]),
              help="API 格式 (默认自动检测)")
@click.option("--timeout", default=120.0, help="请求超时秒数 (默认 120)")
@click.option("--verbose", "-v", is_flag=True, help="显示详细信息")
def check(base_url, api_key, model, probe, rounds, api_format, timeout, verbose):
    """检测中转站是否偷换模型"""
    print_banner()

    # Parse probes
    if probe == "all":
        selected_probes = PROBE_ORDER
    else:
        selected_probes = [p.strip() for p in probe.split(",")]
        for p in selected_probes:
            if p not in ALL_PROBES:
                console.print(f"[red]未知检测项: {p}[/red]")
                console.print(f"可用: {', '.join(ALL_PROBES.keys())}")
                return

    print_target_info(base_url, model, selected_probes)
    print_security_notice()

    client = APIClient(base_url=base_url, api_key=api_key, api_format=api_format, timeout=timeout)

    results = []
    try:
        for probe_name in selected_probes:
            probe_cls = ALL_PROBES[probe_name]
            probe_inst = probe_cls()
            console.print(f"[cyan]运行 {probe_inst.icon} {probe_name} ...[/cyan]")

            result = probe_inst.run(client, model, rounds=rounds)
            results.append(result)

            if verbose:
                print_probe_result(result)
            else:
                from .probes import Verdict
                label, style = {
                    Verdict.PASS: ("✅", "green"),
                    Verdict.WARN: ("⚠️", "yellow"),
                    Verdict.FAIL: ("🚨", "red"),
                    Verdict.ERROR: ("❌", "red"),
                    Verdict.SKIP: ("⏭️", "dim"),
                }.get(result.verdict, ("❓", "white"))
                console.print(f"  {label} {result.summary}", style=style)

        console.print()
        print_final_verdict(results, model)

    finally:
        client.close()


@main.command()
@click.option("--proxy-url", required=True, help="中转站 API 地址")
@click.option("--proxy-key", required=True, help="中转站 API Key")
@click.option("--official-url", required=True, help="官方 API 地址")
@click.option("--official-key", required=True, help="官方 API Key")
@click.option("--model", required=True, help="要对比的模型")
@click.option("--rounds", default=5, help="测试轮数")
@click.option("--format", "api_format", default="auto", type=click.Choice(["auto", "openai", "anthropic"]))
def compare(proxy_url, proxy_key, official_url, official_key, model, rounds, api_format):
    """对比中转站与官方 API 的响应差异"""
    print_banner()
    console.print("[bold]对比模式[/bold]: 同时请求中转站和官方 API，比较差异\n")

    proxy_client = APIClient(base_url=proxy_url, api_key=proxy_key, api_format=api_format)
    official_client = APIClient(base_url=official_url, api_key=official_key, api_format=api_format)

    test_prompts = [
        "What is 127 * 349? Just the number.",
        "Explain quantum entanglement in exactly 2 sentences.",
        "Write a haiku about programming.",
        "List the first 10 prime numbers, comma-separated.",
        "What is the time complexity of merge sort? Answer in Big-O only.",
    ]

    console.print(f"  目标模型: [bold]{model}[/bold]")
    console.print(f"  中转站: {proxy_url}")
    console.print(f"  官方: {official_url}")
    console.print(f"  测试轮数: {rounds}")
    console.print()

    differences = 0
    total_tests = 0

    try:
        for i, prompt in enumerate(test_prompts[:rounds]):
            console.rule(f"[dim]测试 {i+1}[/dim]")
            console.print(f"  [dim]Prompt: {prompt[:60]}...[/dim]")

            messages = [{"role": "user", "content": prompt}]

            proxy_resp = proxy_client.chat(model=model, messages=messages, temperature=0.0, max_tokens=256)
            official_resp = official_client.chat(model=model, messages=messages, temperature=0.0, max_tokens=256)

            total_tests += 1

            if not proxy_resp.ok:
                console.print(f"  [red]中转站请求失败: {proxy_resp.error}[/red]")
                continue
            if not official_resp.ok:
                console.print(f"  [red]官方请求失败: {official_resp.error}[/red]")
                continue

            # Compare model fields
            if proxy_resp.model_returned != official_resp.model_returned:
                console.print(f"  [red]⚠️ model 字段不同![/red]")
                console.print(f"    中转站: {proxy_resp.model_returned}")
                console.print(f"    官方: {official_resp.model_returned}")
                differences += 1

            # Compare response content similarity
            proxy_text = proxy_resp.text[:200]
            official_text = official_resp.text[:200]
            console.print(f"  中转站回复: [yellow]{proxy_text}[/yellow]")
            console.print(f"  官方回复:   [green]{official_text}[/green]")

            # Simple similarity check
            proxy_words = set(proxy_resp.text.lower().split())
            official_words = set(official_resp.text.lower().split())
            if proxy_words and official_words:
                overlap = len(proxy_words & official_words) / max(len(proxy_words | official_words), 1)
                console.print(f"  词汇重叠度: {overlap:.0%}")
                if overlap < 0.3:
                    differences += 1
                    console.print(f"  [yellow]⚠️ 回复差异较大[/yellow]")

            # Speed comparison
            console.print(
                f"  速度: 中转站 {proxy_resp.total_seconds:.2f}s / "
                f"官方 {official_resp.total_seconds:.2f}s "
                f"(比率: {proxy_resp.total_seconds / max(official_resp.total_seconds, 0.01):.1f}x)"
            )
            console.print()

        # Final
        console.print()
        console.rule("[bold]对比结论[/bold]")
        if differences == 0:
            console.print("  [green]✅ 未发现明显差异，中转站表现与官方一致[/green]")
        elif differences <= total_tests * 0.3:
            console.print("  [yellow]⚠️ 存在少量差异，可能是正常波动，建议增加轮数[/yellow]")
        else:
            console.print("  [red]🚨 差异显著，中转站很可能替换了模型[/red]")
        console.print()

    finally:
        proxy_client.close()
        official_client.close()


@main.command(name="list-models")
def list_models():
    """列出所有已知模型基线"""
    from .detectors.baselines import ALL_MODELS

    print_banner()
    table = __import__("rich.table", fromlist=["Table"]).Table(
        title="已知模型基线", box=box_import()
    )
    table.add_column("模型", style="bold")
    table.add_column("提供商")
    table.add_column("层级")
    table.add_column("推理", justify="center")
    table.add_column("数学", justify="center")
    table.add_column("代码", justify="center")
    table.add_column("TTFT")
    table.add_column("TPS")

    for m in ALL_MODELS:
        if m.reasoning_score == 0 and m.math_score == 0:
            # Image model
            table.add_row(
                m.name, m.provider, m.tier,
                "-", "-", "-",
                "-", "-"
            )
        else:
            table.add_row(
                m.name, m.provider, m.tier,
                f"{'★' * m.reasoning_score}{'☆' * (5 - m.reasoning_score)}",
                f"{'★' * m.math_score}{'☆' * (5 - m.math_score)}",
                f"{'★' * m.code_score}{'☆' * (5 - m.code_score)}",
                f"{m.ttft_range[0]}-{m.ttft_range[1]}s",
                f"{m.tps_range[0]}-{m.tps_range[1]}",
            )

    console.print(table)


def box_import():
    from rich import box
    return box.ROUNDED


if __name__ == "__main__":
    main()
