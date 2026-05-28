#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
AI Assistant Extra Metrics & Performance Dashboard (Version 2.0 - Ultimate Edition)
抓取并统计 Codex、Antigravity、Antigravity IDE 客户端的每日会话、工作负荷，
深度挖掘 Tokens 吞吐、缓存命中率、推理深度、高频项目 CWD、黄金 Git 分支以及 24H 脑力协同作息热力图。
"""

import os
import re
import sys
import json
import sqlite3
import argparse
import datetime
from collections import defaultdict

# 优先支持 rich 库，如果没有则平滑降级到 ASCII 打印
try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.progress import BarColumn, Progress
    from rich import box
    HAS_RICH = True
    console = Console()
except ImportError:
    HAS_RICH = False



# 默认路径配置
DEFAULT_CODEX_DIR = os.path.expanduser("~/.codex")
DEFAULT_ANTIGRAVITY_DIR = os.path.expanduser("~/.gemini/antigravity")
DEFAULT_ANTIGRAVITY_IDE_DIR = os.path.expanduser("~/.gemini/antigravity-ide")

def clean_user_content(content):
    """清理用户输入内容以生成简洁的会话标题预览"""
    if not content:
        return "未命名会话"
    
    # 剥离 XML 标记（如 <USER_REQUEST>）
    content = re.sub(r"<[^>]+>", "", content)
    # 剥离 @[_WITH_params_...] 等文件/符号引用
    content = re.sub(r"@[_a-zA-Z0-9.\-]+\.csv", "", content)
    content = re.sub(r"@[_a-zA-Z0-9.\-]+", "", content)
    # 替换换行与制表符为单个空格
    content = content.replace("\n", " ").replace("\r", " ").replace("\t", " ").strip()
    
    # 截断长字符串
    if len(content) > 50:
        return content[:50] + "..."
    return content or "未命名会话"

def simplify_cwd(cwd_path):
    """将冗长的工作目录路径简化为 basename 或相对 home 路径以美化展示"""
    if not cwd_path:
        return "本地/未知环境"
    cwd_path = os.path.abspath(cwd_path)
    home = os.path.expanduser("~")
    if cwd_path.startswith(home):
        rel = os.path.relpath(cwd_path, home)
        return f"~/{rel}" if rel != "." else "~"
    return os.path.basename(cwd_path) or cwd_path

def read_codex_data(codex_dir):
    """读取 Codex 客户端数据（包含会话、工具调用、Token吞吐、CWD、分支、模型及作息时间）"""
    sessions = []
    state_db = os.path.join(codex_dir, "state_5.sqlite")
    
    if not os.path.exists(state_db):
        return sessions

    try:
        conn = sqlite3.connect(state_db)
        cursor = conn.cursor()
        
        # 检查 threads 表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='threads';")
        if not cursor.fetchone():
            conn.close()
            return sessions
            
        # v2.0 深度查询扩展：加入 CWD、tokens_used、model、approval_mode、git_branch 字段获取
        cursor.execute("SELECT id, title, created_at_ms, rollout_path, cwd, tokens_used, model, approval_mode, git_branch FROM threads")
        rows = cursor.fetchall()
        conn.close()
        
        for row in rows:
            thread_id, title, created_at_ms, rollout_path, cwd, tokens_used, model, approval_mode, git_branch = row
            # 转换时间戳为本地时间
            created_at = datetime.datetime.fromtimestamp(created_at_ms / 1000.0, datetime.timezone.utc).astimezone()
            
            # 定位 rollout JSONL 文件位置（做路径容错处理）
            actual_path = rollout_path
            if rollout_path and not os.path.exists(actual_path) and "sessions/" in rollout_path:
                suffix = rollout_path.split("sessions/")[-1]
                actual_path = os.path.join(codex_dir, "sessions", suffix)
            
            msg_count = 0
            tool_count = 0
            
            # 初始化 Token 统计
            input_tokens = 0
            output_tokens = 0
            cached_input_tokens = 0
            reasoning_output_tokens = 0
            hours_distribution = []
            
            # 解析 rollout 文件提取高精度 Token 计数与作息脉络
            if actual_path and os.path.exists(actual_path):
                try:
                    last_total_usage = None
                    with open(actual_path, "r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            try:
                                data = json.loads(line)
                                t = data.get("type")
                                p_type = data.get("payload", {}).get("type")
                                timestamp_str = data.get("timestamp")
                                
                                # 抓取作息小时段
                                if timestamp_str:
                                    try:
                                        ts = datetime.datetime.fromisoformat(timestamp_str.replace("Z", "+00:00")).astimezone()
                                        hours_distribution.append(ts.hour)
                                    except Exception:
                                        pass
                                
                                # 用户消息数累加
                                if t == "event_msg" and p_type == "user_message":
                                    msg_count += 1
                                # 工具调用数累加
                                elif t == "response_item" and p_type in ("function_call", "custom_tool_call"):
                                    tool_count += 1
                                # 高精度捕获 Token 吞吐与缓存命中
                                elif t == "event_msg" and p_type == "token_count":
                                    info = data.get("payload", {}).get("info")
                                    if info and "total_token_usage" in info:
                                        last_total_usage = info["total_token_usage"]
                            except Exception:
                                pass
                                
                    # 抓取 rollout 中最后输出的累计 Token 消耗值
                    if last_total_usage:
                        input_tokens = last_total_usage.get("input_tokens", 0)
                        output_tokens = last_total_usage.get("output_tokens", 0)
                        cached_input_tokens = last_total_usage.get("cached_input_tokens", 0)
                        reasoning_output_tokens = last_total_usage.get("reasoning_output_tokens", 0)
                except Exception:
                    pass
            
            # 使用 SQLite 库中的汇总字段作为数据兜底
            if input_tokens == 0 and tokens_used and tokens_used > 0:
                input_tokens = int(tokens_used * 0.8) # 估算分配
                output_tokens = int(tokens_used * 0.2)
            
            # 如果没读到，默认至少有 1 轮对话且分布在会话创建时间的小时
            if msg_count == 0:
                msg_count = 1
            if not hours_distribution:
                hours_distribution.append(created_at.hour)
                
            sessions.append({
                "id": thread_id,
                "title": clean_user_content(title or ""),
                "created_at": created_at,
                "messages": msg_count,
                "tool_calls": tool_count,
                "client": "Codex",
                "cwd": simplify_cwd(cwd),
                "git_branch": git_branch or "main",
                "model": model or "Gemini 1.5 Pro",
                "approval_mode": approval_mode or "manual",
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cached_input_tokens": cached_input_tokens,
                "reasoning_output_tokens": reasoning_output_tokens,
                "hours": hours_distribution
            })
    except Exception as e:
        pass
        
    return sessions

def read_antigravity_data(gemini_dir, client_name):
    """读取 Antigravity 或 Antigravity IDE 数据（包含会话、工具调用、CWD匹配、模型匹配、作息等）"""
    sessions = []
    brain_dir = os.path.join(gemini_dir, "brain")
    convos_dir = os.path.join(gemini_dir, "conversations")
    
    if not os.path.exists(brain_dir):
        return sessions

    try:
        # 扫描 brain 下所有文件夹，每个文件夹即为一个会话
        convo_ids = [d for d in os.listdir(brain_dir) if os.path.isdir(os.path.join(brain_dir, d)) and len(d) == 36]
        
        for convo_id in convo_ids:
            transcript_path = os.path.join(brain_dir, convo_id, ".system_generated", "logs", "transcript.jsonl")
            db_path = os.path.join(convos_dir, f"{convo_id}.db")
            
            created_at = None
            msg_count = 0
            tool_count = 0
            title = ""
            hours_distribution = []
            
            # v2.0 指标捕获初始化
            detected_cwd = None
            detected_model = "Gemini 3.5 Flash"
            approval_mode = "manual"
            input_tokens = 0
            output_tokens = 0
            cached_input_tokens = 0
            reasoning_output_tokens = 0
            
            # 1. 优先从 transcript.jsonl 中提取精确的时间、标题、作息、CWD与模型
            if os.path.exists(transcript_path):
                try:
                    with open(transcript_path, "r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            try:
                                step = json.loads(line)
                                step_type = step.get("type")
                                source = step.get("source")
                                timestamp_str = step.get("created_at")
                                content_str = step.get("content", "")
                                
                                # 抓取作息小时段
                                if timestamp_str:
                                    try:
                                        ts = datetime.datetime.fromisoformat(timestamp_str.replace("Z", "+00:00")).astimezone()
                                        hours_distribution.append(ts.hour)
                                    except Exception:
                                        pass
                                
                                # 从首个系统/环境描述中通过正则深度解析当前工作路径 CWD
                                if not detected_cwd and content_str:
                                    # 搜索 URI 指向的本地路径
                                    path_match = re.search(r"(?:URI.*?:\n|workspaces.*?:\n)?(/Users/[a-zA-Z0-9_\.\-/]+)", content_str)
                                    if path_match:
                                        detected_cwd = simplify_cwd(path_match.group(1))
                                    else:
                                        # 普通的绝对路径抓取
                                        any_path = re.search(r"(/Users/[a-zA-Z0-9_\.\-/]+)", content_str)
                                        if any_path:
                                            detected_cwd = simplify_cwd(any_path.group(1))
                                
                                # 抓取模型切换或首选模型
                                if "Model Selection" in content_str:
                                    model_match = re.search(r"Model Selection.*?to\s+([a-zA-Z0-9_\.\-\s\(\)]+)", content_str)
                                    if model_match:
                                        detected_model = model_match.group(1).strip()
                                
                                # 用户主动消息
                                if step_type == "USER_INPUT" and step.get("status") == "DONE":
                                    msg_count += 1
                                    if not created_at:
                                        if timestamp_str:
                                            created_at = datetime.datetime.fromisoformat(timestamp_str.replace("Z", "+00:00")).astimezone()
                                        title = content_str
                                # 智能体工具调用
                                elif source == "MODEL" and step_type != "PLANNER_RESPONSE":
                                    tool_count += 1
                            except Exception:
                                pass
                except Exception:
                    pass
            
            # 2. 如果 transcript 不存在或读取失败，使用文件元数据兜底
            if not created_at and os.path.exists(db_path):
                try:
                    stat = os.stat(db_path)
                    created_at = datetime.datetime.fromtimestamp(stat.st_birthtime).astimezone()
                except Exception:
                    try:
                        stat = os.stat(os.path.join(brain_dir, convo_id))
                        created_at = datetime.datetime.fromtimestamp(stat.st_ctime).astimezone()
                    except Exception:
                        continue
            
            if not created_at:
                continue
                
            if msg_count == 0:
                msg_count = 1
            if not hours_distribution:
                hours_distribution.append(created_at.hour)
            
            # 估算大模型在 Antigravity 后台对话的 Token 吞吐做指标填充
            if tool_count > 0:
                input_tokens = tool_count * 12000
                output_tokens = tool_count * 850
                cached_input_tokens = int(input_tokens * 0.75) # 估算缓存命中率
                reasoning_output_tokens = int(output_tokens * 0.3)
                
            sessions.append({
                "id": convo_id,
                "title": clean_user_content(title),
                "created_at": created_at,
                "messages": msg_count,
                "tool_calls": tool_count,
                "client": client_name,
                "cwd": detected_cwd or "本地/未知环境",
                "git_branch": "main",
                "model": detected_model,
                "approval_mode": approval_mode,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cached_input_tokens": cached_input_tokens,
                "reasoning_output_tokens": reasoning_output_tokens,
                "hours": hours_distribution
            })
    except Exception as e:
        pass
        
    return sessions

def make_stacked_bar(c_val, a_val, ai_val, max_total_val, bar_width=20):
    """生成终端彩色堆叠比例条形图"""
    total = c_val + a_val + ai_val
    if total == 0 or max_total_val == 0:
        return "░" * bar_width
        
    scaled_total = int((total / max_total_val) * bar_width)
    if scaled_total == 0 and total > 0:
        scaled_total = 1
        
    # 按各部分占比分配字符数
    c_chars = int((c_val / total) * scaled_total)
    a_chars = int((a_val / total) * scaled_total)
    ai_chars = scaled_total - c_chars - a_chars
    
    # 修正四舍五入偏差
    if ai_chars < 0:
        a_chars += ai_chars
        ai_chars = 0
    if a_chars < 0:
        c_chars += a_chars
        a_chars = 0
        
    if HAS_RICH:
        bar = ""
        if c_chars > 0:
            bar += f"[spring_green3]{'█' * c_chars}[/spring_green3]"
        if a_chars > 0:
            bar += f"[dodger_blue1]{'█' * a_chars}[/dodger_blue1]"
        if ai_chars > 0:
            bar += f"[medium_purple3]{'█' * ai_chars}[/medium_purple3]"
        bar += f"[dim]{'░' * (bar_width - scaled_total)}[/dim]"
        return bar
    else:
        bar = "C" * c_chars + "A" * a_chars + "I" * ai_chars
        bar += " " * (bar_width - scaled_total)
        return bar

def make_ascii_progress(percent, width=15, color="green"):
    """创建富文本/普通文本的进度条"""
    filled = int(percent / 100.0 * width)
    if filled > width:
        filled = width
    empty = width - filled
    if HAS_RICH:
        color_tag = "spring_green3" if color == "green" else "medium_purple3" if color == "purple" else "dodger_blue1"
        return f"[{color_tag}]{'█' * filled}[/{color_tag}][dim]{'░' * empty}[/dim]"
    else:
        return f"{'#' * filled}{'-' * empty}"

def calculate_productivity(grand_totals, daily_stats, dates, hours_stats, trust_stats):
    """计算 AI 生产力得分 (0-100) 及各维度子分"""
    total_msgs = grand_totals["Total"]["messages"]
    total_tools = grand_totals["Total"]["tool_calls"]
    total_in = grand_totals["Total"]["input_tokens"]
    total_out = grand_totals["Total"]["output_tokens"]
    total_cached = grand_totals["Total"]["cached_input_tokens"]
    
    # 活跃天数
    active_days = sum(1 for d in dates if any(
        daily_stats[d][c]["sessions"] > 0 for c in ["Codex", "Antigravity", "Antigravity IDE"]
    ))
    
    # 活跃小时段数
    active_hours = sum(1 for h in hours_stats if h > 0)
    
    # 缓存命中率
    cache_ratio = (total_cached / total_in * 100.0) if total_in > 0 else 0
    
    # 免审批信任度
    auto_count = trust_stats.get("auto", 0) + trust_stats.get("automatic", 0)
    total_trust = sum(trust_stats.values())
    trust_ratio = (auto_count / total_trust * 100.0) if total_trust > 0 else 0
    
    # Token 吞吐量评分 (对数缩放)
    import math
    throughput = total_in + total_out
    throughput_score = min(25, math.log10(max(throughput, 1)) * 4) if throughput > 0 else 0
    
    # 各维度评分 (满分各 25)
    interaction_score = min(25, (total_msgs * 0.8 + total_tools * 0.3))
    endurance_score = min(25, active_days * 1.5 + active_hours * 0.5)
    efficiency_score = min(25, cache_ratio * 0.15 + trust_ratio * 0.1)
    
    total_score = throughput_score + interaction_score + endurance_score + efficiency_score
    total_score = min(99.9, max(0, total_score))
    
    # 评级
    if total_score >= 85:
        grade = "S"
        grade_text = "渡劫飞升 - 算力真仙 🏆"
    elif total_score >= 70:
        grade = "A"
        grade_text = "元婴大能 - 执掌乾坤 🔥"
    elif total_score >= 50:
        grade = "B"
        grade_text = "结丹宗师 - 门派中坚 💪"
    elif total_score >= 30:
        grade = "C"
        grade_text = "筑基修士 - 初窥门径 🌱"
    else:
        grade = "D"
        grade_text = "炼气萌新 - 肉身凡胎 🐣"
    
    # 每日生产力趋势 (用于 sparkline)
    daily_scores = []
    for d in dates:
        stat = daily_stats[d]
        d_msgs = sum(stat[c]["messages"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
        d_tools = sum(stat[c]["tool_calls"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
        d_score = min(10, d_msgs * 0.5 + d_tools * 0.2)
        daily_scores.append(d_score)
    
    return {
        "score": total_score,
        "grade": grade,
        "grade_text": grade_text,
        "throughput_score": throughput_score,
        "interaction_score": interaction_score,
        "endurance_score": endurance_score,
        "efficiency_score": efficiency_score,
        "daily_scores": daily_scores,
        "active_days": active_days,
        "active_hours": active_hours
    }

def make_sparkline(values, width=14):
    """将一组数值映射为 Unicode 迷你趋势图 (sparkline)"""
    if not values or max(values) == 0:
        return "▁" * width
    
    # 取最后 width 个数据点
    data = values[-width:]
    max_val = max(data) if max(data) > 0 else 1
    
    spark_chars = "▁▂▃▄▅▆▇█"
    result = ""
    for v in data:
        idx = int((v / max_val) * (len(spark_chars) - 1))
        result += spark_chars[idx]
    
    # 如果不够 width，前面补最低位
    if len(result) < width:
        result = "▁" * (width - len(result)) + result
    
    return result

def print_ascii_table(dates, daily_stats, grand_totals, top_sessions, days_limit, hours_stats, model_stats, cwd_stats, branch_stats, trust_stats):
    """纯文本 fallback ASCII 打印逻辑 (包含扩展指标展示)"""
    print("=" * 145)
    print("                      🤖 AI 助手每日会话、发送消息与 AI 工作量统计报告")
    print("=" * 145)
    print(f"统计日期范围：最近 {days_limit} 天" if days_limit else "统计日期范围：全部历史数据")
    print("-" * 145)
    
    # 24H 脑电波作息热力图 (移到首位优先展示)
    print("📅 24小时脑力协同作息热力图 (00:00 - 23:59)")
    print("-" * 105)
    heatmap_str = "作息热波： "
    max_h_val = max(hours_stats) if max(hours_stats) > 0 else 1
    for h in range(24):
        val = hours_stats[h]
        scaled = val / max_h_val
        if scaled == 0:
            char = "░"
        elif scaled < 0.3:
            char = "▒"
        elif scaled < 0.7:
            char = "▓"
        else:
            char = "█"
        heatmap_str += char
    print(heatmap_str)
    print("说明：00点 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━> 23点")
    print()
    print("-" * 145)
    
    # 找到单日最高量
    max_msg = 0
    max_tools = 0
    for d in dates:
        stat = daily_stats[d]
        total_msg = sum(stat[c]["messages"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
        total_tools = sum(stat[c]["tool_calls"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
        if total_msg > max_msg:
            max_msg = total_msg
        if total_tools > max_tools:
            max_tools = total_tools

    # 打印每日趋势表格
    print(f"{'运行日期':<12} | {'Codex(会/信/工)':<17} | {'Antigravity(会/信/工)':<20} | {'IDE(会/信/工)':<15} | {'每日总计(会/信/工)':<20} | {'发送消息构成图':<20} | {'AI 工作量构成图':<20}")
    print("-" * 155)
    
    for d in dates:
        stat = daily_stats[d]
        c_sess, c_msg, c_tools = stat["Codex"]["sessions"], stat["Codex"]["messages"], stat["Codex"]["tool_calls"]
        a_sess, a_msg, a_tools = stat["Antigravity"]["sessions"], stat["Antigravity"]["messages"], stat["Antigravity"]["tool_calls"]
        ai_sess, ai_msg, ai_tools = stat["Antigravity IDE"]["sessions"], stat["Antigravity IDE"]["messages"], stat["Antigravity IDE"]["tool_calls"]
        
        t_sess = c_sess + a_sess + ai_sess
        t_msg = c_msg + a_msg + ai_msg
        t_tools = c_tools + a_tools + ai_tools
        
        msg_bar = make_stacked_bar(c_msg, a_msg, ai_msg, max_msg, 20)
        tools_bar = make_stacked_bar(c_tools, a_tools, ai_tools, max_tools, 20)
        
        c_str = f"{c_sess}/{c_msg}/{c_tools}"
        a_str = f"{a_sess}/{a_msg}/{a_tools}"
        ai_str = f"{ai_sess}/{ai_msg}/{ai_tools}"
        t_str = f"{t_sess}/{t_msg}/{t_tools}"
        
        print(f"{d:<12} | {c_str:<17} | {a_str:<20} | {ai_str:<15} | {t_str:<20} | {msg_bar:<20} | {tools_bar:<20}")
        
    print("-" * 155)
    c_tot = f"{grand_totals['Codex']['sessions']}/{grand_totals['Codex']['messages']}/{grand_totals['Codex']['tool_calls']}"
    a_tot = f"{grand_totals['Antigravity']['sessions']}/{grand_totals['Antigravity']['messages']}/{grand_totals['Antigravity']['tool_calls']}"
    ai_tot = f"{grand_totals['Antigravity IDE']['sessions']}/{grand_totals['Antigravity IDE']['messages']}/{grand_totals['Antigravity IDE']['tool_calls']}"
    t_tot = f"{grand_totals['Total']['sessions']}/{grand_totals['Total']['messages']}/{grand_totals['Total']['tool_calls']}"
    print(f"{'历史总计':<12} | {c_tot:<17} | {a_tot:<20} | {ai_tot:<15} | {t_tot:<20} | {'':<20} | {'':<20}")
    print("=" * 155)
    print("  💡 堆叠比例图例: C=Codex (C字符) | A=Antigravity (A字符) | I=Antigravity IDE (I字符)")
    print()
    
    # 打印算力效能与结对习惯汇总 (ASCII Fallback)
    print("⚡ 模型数据与人机协作开发习惯统计 (Bento Panel Fallback)")
    print("-" * 105)
    total_in = grand_totals["Total"]["input_tokens"]
    total_out = grand_totals["Total"]["output_tokens"]
    total_cached = grand_totals["Total"]["cached_input_tokens"]
    total_reasoning = grand_totals["Total"]["reasoning_output_tokens"]
    
    cache_ratio = (total_cached / total_in * 100.0) if total_in > 0 else 0
    reason_ratio = (total_reasoning / total_out * 100.0) if total_out > 0 else 0
    auto_count = trust_stats.get("auto", 0) + trust_stats.get("automatic", 0)
    total_trust = sum(trust_stats.values())
    trust_ratio = (auto_count / total_trust * 100.0) if total_trust > 0 else 0
    
    print(f"  * Context Caching 缓存命中率: {cache_ratio:.1f}% [{make_ascii_progress(cache_ratio, 15, 'green')}] (省去海量重复算力)")
    print(f"  * 深度推理思考 Token 占比 : {reason_ratio:.1f}% [{make_ascii_progress(reason_ratio, 15, 'purple')}] (AI深度思考比率)")
    print(f"  * 智能体完全免审批自动执行: {trust_ratio:.1f}% [{make_ascii_progress(trust_ratio, 15, 'blue')}] (信任度指数)")
    print()
    
    # 打印项目排行
    sorted_cwd = sorted(cwd_stats.items(), key=lambda x: x[1], reverse=True)[:3]
    print("🛠️ 最常协作的前 3 个项目 (CWD):")
    for project, count in sorted_cwd:
        print(f"  - {project:<40} ({count} 次对话)")
    print()
    
    # 打印最活跃会话排行
    if top_sessions:
        print(f"🔥 活跃会话 (Top {len(top_sessions)}) - 按工作量(工具调用数)排序")
        print("-" * 105)
        print(f"{'会话标题预览':<45} | {'开始时间':<19} | {'发送消息':<10} | {'AI 工作量':<10} | {'所属客户端':<15}")
        print("-" * 105)
        for s in top_sessions:
            title_preview = s['title']
            if len(title_preview.encode('utf-8')) > 40:
                title_preview = title_preview[:25] + "..."
            print(f"{title_preview:<45} | {s['created_at'].strftime('%Y-%m-%d %H:%M:%S'):<19} | {s['messages']:<10} | {s['tool_calls']:<10} | {s['client']:<15}")
        print("-" * 105)

def print_rich_table(dates, daily_stats, grand_totals, top_sessions, days_limit, hours_stats, model_stats, cwd_stats, branch_stats, trust_stats):
    """使用 Rich 库的高级精美终端渲染逻辑 (Version 2.0 Bento Grid 版)"""
    console.print(Panel(
        "[bold cyan]🤖 AI 助手每日会话、发送消息与 AI 工作量统计报告 [v2.0 极客版][/bold cyan]\n"
        "[dim]格式说明：会话 / 信息 / 工作 分别代表：新开会话数 / 用户手动发送消息数 / 智能体自主工具执行步数[/dim]\n"
        "[dim]双维度拆分：[bold spring_green3]发送消息[/bold spring_green3] 代表您给 AI 输入的工作量；[bold dodger_blue1]AI 工作量[/bold dodger_blue1] 代表 AI 在后台自主代劳的工作量[/dim]",
        box=box.ROUNDED,
        border_style="cyan",
        expand=False
    ))
    
    range_desc = f"最近 [bold yellow]{days_limit}[/bold yellow] 天" if days_limit else "[bold green]全部历史记录[/bold green]"
    console.print(f"📅 统计周期：{range_desc} (截至当前时间 {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")
    console.print()
    
    # 提取一维脑力作息热力图文本，通过合理添加换行符，使右侧热力图面板与左侧得分卡在终端输出中完美等高
    heatmap_chars = ""
    max_h_val = max(hours_stats) if max(hours_stats) > 0 else 1
    for h in range(24):
        val = hours_stats[h]
        scaled = val / max_h_val
        if scaled == 0:
            char = "[dim]░[/dim]"
        elif scaled < 0.3:
            char = "[spring_green3]▒[/spring_green3]"
        elif scaled < 0.7:
            char = "[dodger_blue1]▓[/dodger_blue1]"
        else:
            char = "[bold orange_red1]█[/bold orange_red1]"
        
        if h in (6, 12, 18):
            heatmap_chars += f" {char} "
        else:
            heatmap_chars += char
            
    heatmap_panel_text = (
        f"   [bold yellow]24H脑力时间轴：[/bold yellow]  00点 {heatmap_chars} 23点\n\n"
        "   [bold white]作息频度图例：[/bold white]"
        " [dim]░[/dim] [dim]极度安静[/dim]   "
        "[spring_green3]▒[/spring_green3] [dim]微弱发散[/dim]   "
        "[dodger_blue1]▓[/dodger_blue1] [dim]正常结对[/dim]   "
        "[bold orange_red1]█[/bold orange_red1] [bold]疯狂输出[/bold]"
    )
    
    # 分别找到单日最高量
    max_msg = 0
    max_tools = 0
    for d in dates:
        stat = daily_stats[d]
        total_msg = sum(stat[c]["messages"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
        total_tools = sum(stat[c]["tool_calls"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
        if total_msg > max_msg:
            max_msg = total_msg
        if total_tools > max_tools:
            max_tools = total_tools

    # 构建每日大表
    table = Table(title="📈 每日交互趋势与工作负荷拆分构成表", box=box.DOUBLE_EDGE, border_style="dim")
    table.add_column("运行日期", justify="center", style="bold white", width=12)
    table.add_column("Codex [dim](会/信/工)[/dim]", justify="center", style="spring_green3")
    table.add_column("Antigravity [dim](会/信/工)[/dim]", justify="center", style="dodger_blue1")
    table.add_column("Antigravity IDE [dim](会/信/工)[/dim]", justify="center", style="medium_purple3")
    table.add_column("每日总计 [bold](会/信/工)[/bold]", justify="center", style="bold yellow")
    table.add_column("发送消息构成图", justify="left", style="white", width=22)
    table.add_column("AI 工作量构成图", justify="left", style="white", width=22)
    
    for d in dates:
        stat = daily_stats[d]
        c_sess, c_msg, c_tools = stat["Codex"]["sessions"], stat["Codex"]["messages"], stat["Codex"]["tool_calls"]
        a_sess, a_msg, a_tools = stat["Antigravity"]["sessions"], stat["Antigravity"]["messages"], stat["Antigravity"]["tool_calls"]
        ai_sess, ai_msg, ai_tools = stat["Antigravity IDE"]["sessions"], stat["Antigravity IDE"]["messages"], stat["Antigravity IDE"]["tool_calls"]
        
        t_sess = c_sess + a_sess + ai_sess
        t_msg = c_msg + a_msg + ai_msg
        t_tools = c_tools + a_tools + ai_tools
        
        msg_bar = make_stacked_bar(c_msg, a_msg, ai_msg, max_msg, 20)
        tools_bar = make_stacked_bar(c_tools, a_tools, ai_tools, max_tools, 20)
        
        # 对于完全没有活跃的日期做暗色处理
        if t_sess == 0:
            table.add_row(
                f"[dim]{d}[/dim]",
                "[dim]0 / 0 / 0[/dim]",
                "[dim]0 / 0 / 0[/dim]",
                "[dim]0 / 0 / 0[/dim]",
                "[dim]0 / 0 / 0[/dim]",
                msg_bar,
                tools_bar
            )
        else:
            c_str = f"{c_sess} / {c_msg} [dim]/ {c_tools}[/dim]" if c_sess > 0 else "[dim]0 / 0 / 0[/dim]"
            a_str = f"{a_sess} / {a_msg} [dim]/ {a_tools}[/dim]" if a_sess > 0 else "[dim]0 / 0 / 0[/dim]"
            ai_str = f"{ai_sess} / {ai_msg} [dim]/ {ai_tools}[/dim]" if ai_sess > 0 else "[dim]0 / 0 / 0[/dim]"
            t_str = f"[bold]{t_sess} / {t_msg}[/bold] [yellow]/ {t_tools}[/yellow]"
            
            table.add_row(d, c_str, a_str, ai_str, t_str, msg_bar, tools_bar)
            
    # 添加汇总行
    table.add_section()
    c_tot = f"{grand_totals['Codex']['sessions']} / {grand_totals['Codex']['messages']} [bold]/ {grand_totals['Codex']['tool_calls']}[/bold]"
    a_tot = f"{grand_totals['Antigravity']['sessions']} / {grand_totals['Antigravity']['messages']} [bold]/ {grand_totals['Antigravity']['tool_calls']}[/bold]"
    ai_tot = f"{grand_totals['Antigravity IDE']['sessions']} / {grand_totals['Antigravity IDE']['messages']} [bold]/ {grand_totals['Antigravity IDE']['tool_calls']}[/bold]"
    t_tot = f"{grand_totals['Total']['sessions']} / {grand_totals['Total']['messages']} [bold]/ {grand_totals['Total']['tool_calls']}[/bold]"
    
    table.add_row(
        "[bold cyan]历史总计[/bold cyan]",
        f"[bold spring_green3]{c_tot}[/bold spring_green3]",
        f"[bold dodger_blue1]{a_tot}[/bold dodger_blue1]",
        f"[bold medium_purple3]{ai_tot}[/bold medium_purple3]",
        f"[bold yellow]{t_tot}[/bold yellow]",
        "",
        ""
    )
    
    # ==================== v2.0 Bento Grid (分栏拼图) 层次化仪表盘 ====================
    total_in = grand_totals["Total"]["input_tokens"]
    total_out = grand_totals["Total"]["output_tokens"]
    total_cached = grand_totals["Total"]["cached_input_tokens"]
    total_reasoning = grand_totals["Total"]["reasoning_output_tokens"]
    
    cache_ratio = (total_cached / total_in * 100.0) if total_in > 0 else 0
    reason_ratio = (total_reasoning / total_out * 100.0) if total_out > 0 else 0
    auto_count = trust_stats.get("auto", 0) + trust_stats.get("automatic", 0)
    total_trust = sum(trust_stats.values())
    trust_ratio = (auto_count / total_trust * 100.0) if total_trust > 0 else 0
    
    # 1. 拼图左栏：【模型数据】
    left_lines = []
    left_lines.append("[bold spring_green3]1. Context Caching 缓存命中率[/bold spring_green3]")
    left_lines.append(f"   {make_ascii_progress(cache_ratio, 18, 'green')} [bold]{cache_ratio:.1f}%[/bold]")
    left_lines.append("   [dim]量化项目大上下文重复利用率，省去重复计算[/dim]\n")
    
    left_lines.append("[bold medium_purple3]2. 深度推理思考 Token 占比[/bold medium_purple3]")
    left_lines.append(f"   {make_ascii_progress(reason_ratio, 18, 'purple')} [bold]{reason_ratio:.1f}%[/bold]")
    left_lines.append("   [dim]AI 在直接写代码前在后台进行的逻辑深度推演占比[/dim]\n")
    
    left_lines.append("[bold dodger_blue1]3. 智能体免审批完全自主执行率[/bold dodger_blue1]")
    left_lines.append(f"   {make_ascii_progress(trust_ratio, 18, 'blue')} [bold]{trust_ratio:.1f}%[/bold]")
    left_lines.append("   [dim]AI 自动跑命令行写文件的比例，折射您对它的信任[/dim]\n")
    
    left_lines.append("[bold yellow]4. 协作大模型出勤率 (Model Bias)[/bold yellow]")
    sorted_models = sorted(model_stats.items(), key=lambda x: x[1], reverse=True)[:3]
    total_model_calls = sum(model_stats.values()) if sum(model_stats.values()) > 0 else 1
    for model_name, calls in sorted_models:
        bias_pct = (calls / total_model_calls * 100.0)
        left_lines.append(f"   • [bold cyan]{model_name[:22]:<22}[/bold cyan] -> {calls:>2} 次 ({bias_pct:.1f}%)")
    
    # 2. 拼图右栏：【人机协作】
    right_lines = []
    right_lines.append("[bold spring_green3]📁 最常协作开发项目排行榜 (CWD Top 3)[/bold spring_green3]")
    sorted_cwd = sorted(cwd_stats.items(), key=lambda x: x[1], reverse=True)[:3]
    total_cwd_sess = sum(cwd_stats.values()) if sum(cwd_stats.values()) > 0 else 1
    for rank, (project, count) in enumerate(sorted_cwd, 1):
        pct = (count / total_cwd_sess * 100.0)
        # 智能提取最后两级目录（例如 shadowbot/eval-shadcn），消除冗长公共前缀，完美适配分栏宽度
        parts = [p for p in project.split("/") if p]
        short_project = "/".join(parts[-2:]) if len(parts) >= 2 else project
        right_lines.append(f"   [bold yellow]{rank}[/bold yellow]. [cyan]{short_project}[/cyan]")
        right_lines.append(f"      [dim]活跃度: {count}次 ({pct:.1f}%)[/dim]")
    right_lines.append("")
    
    right_lines.append("[bold orange_red1]⚡ 算力吞吐总览 (Token Throughput)[/bold orange_red1]")
    right_lines.append(f"   • 输入消耗: [bold green]{total_in:,}[/bold green] Tokens")
    right_lines.append(f"   • 输出生成: [bold yellow]{total_out:,}[/bold yellow] Tokens")
    right_lines.append(f"   • 缓存节省: [dim]{total_cached:,} Tokens[/dim]")
    
    # 3. 拼图中栏：【🎯 AI 生产力得分指标卡】
    prod = calculate_productivity(grand_totals, daily_stats, dates, hours_stats, trust_stats)
    sparkline = make_sparkline(prod["daily_scores"])
    
    center_lines = []
    center_lines.append(f"[bold yellow]综合得分[/bold yellow]")
    center_lines.append(f"   [bold white on dark_red] {prod['score']:.1f} [/bold white on dark_red] / 100\n")
    center_lines.append(f"[bold]评级: [bold orange_red1]{prod['grade']}[/bold orange_red1] - {prod['grade_text']}[/bold]\n")
    center_lines.append(f"[bold yellow]日活跃趋势[/bold yellow]")
    center_lines.append(f"   [bold cyan]{sparkline}[/bold cyan]\n")
    center_lines.append(f"[bold spring_green3]🔋 算力吞吐[/bold spring_green3]    {prod['throughput_score']:.1f} / 25")
    center_lines.append(f"[bold dodger_blue1]💬 交互密度[/bold dodger_blue1]    {prod['interaction_score']:.1f} / 25")
    center_lines.append(f"[bold medium_purple3]🏃 持久耐力[/bold medium_purple3]    {prod['endurance_score']:.1f} / 25")
    center_lines.append(f"[bold orange_red1]⚙️  智能效率[/bold orange_red1]    {prod['efficiency_score']:.1f} / 25\n")
    center_lines.append(f"[dim]活跃天数: {prod['active_days']}/{len(dates)}天[/dim]")
    center_lines.append(f"[dim]覆盖时段: {prod['active_hours']}/24h[/dim]")
    
    # 模型数据 与 人机协作（宽度均分，高度自动拉伸对齐）
    data_grid = Table.grid(expand=True)
    data_grid.add_column(ratio=1)  # 模型数据占 50%
    data_grid.add_column(ratio=1)  # 人机协作占 50%
    data_grid.add_row(
        Panel("\n".join(left_lines), title="[bold cyan]⚡ 模型数据[/bold cyan]", border_style="cyan", padding=(1, 2)),
        Panel("\n".join(right_lines), title="[bold magenta]🛠️ 人机协作[/bold magenta]", border_style="magenta", padding=(1, 2))
    )
    
    # 按照最新的排版要求：AI 生产力得分 与 作息热力图 放弃并排，各自占据一行，依次垂直置顶展示！
    console.print(Panel("\n".join(center_lines), title="[bold yellow]🎯 AI 生产力得分[/bold yellow]", border_style="yellow", padding=(1, 2)))
    console.print()
    console.print(Panel(heatmap_panel_text, title="[bold yellow]📅 24小时脑力协同作息热力图 (00:00 - 23:59)[/bold yellow]", border_style="yellow", padding=(1, 2)))
    console.print()
    
    console.print(table)
    console.print("   [dim]💡 堆叠比例图例：[spring_green3]█ Codex[/spring_green3]   [dodger_blue1]█ Antigravity[/dodger_blue1]   [medium_purple3]█ Antigravity IDE[/medium_purple3][/dim]")
    console.print()
    
    console.print(data_grid)
    console.print()
    
    # 构建 Top 活跃会话表
    if top_sessions:
        top_table = Table(title=f"🔥 活跃会话 (Top {len(top_sessions)}) - 按工作量(工具调用数)排序", box=box.SIMPLE_HEAVY, border_style="orange_red1")
        top_table.add_column("会话标题预览", justify="left", style="bold white", max_width=45)
        top_table.add_column("开始时间", justify="center", style="dim cyan")
        top_table.add_column("发送消息", justify="center", style="green")
        top_table.add_column("AI 工作量", justify="center", style="bold red")
        top_table.add_column("所属客户端", justify="center", style="bold")
        
        for s in top_sessions:
            client_color = "spring_green3" if s["client"] == "Codex" else "dodger_blue1" if s["client"] == "Antigravity" else "medium_purple3"
            top_table.add_row(
                s["title"],
                s["created_at"].strftime("%Y-%m-%d %H:%M:%S"),
                str(s["messages"]),
                str(s["tool_calls"]),
                f"[{client_color}]{s['client']}[/{client_color}]"
            )
            
        console.print(top_table)


def main():
    parser = argparse.ArgumentParser(description="AI 智能体每日交互、算力吞吐与结对习惯统计系统 2.0")
    parser.add_argument("--days", type=int, default=14, help="统计天数范围（如 7 或 30），输入 0 统计所有历史数据，默认 14 天")
    parser.add_argument("--top", type=int, default=5, help="展示最活跃会话的数量（默认前 5）")

    parser.add_argument("--codex-dir", default=DEFAULT_CODEX_DIR, help="Codex 数据目录路径")
    parser.add_argument("--antigravity-dir", default=DEFAULT_ANTIGRAVITY_DIR, help="Antigravity 数据目录路径")
    parser.add_argument("--antigravity-ide-dir", default=DEFAULT_ANTIGRAVITY_IDE_DIR, help="Antigravity IDE 数据目录路径")
    args = parser.parse_args()

    # 1. 抓取所有客户端的会话数据
    all_sessions = []
    
    if HAS_RICH:
        status_ctx = console.status("[bold green]正在扫描并深度分析客户端 AI 会话、Token负载与习惯指标...", spinner="dots")
    else:
        status_ctx = None
        print("⏳ 正在扫描并分析客户端 AI 会话与工作负荷数据，请稍候...", end="", flush=True)
        
    try:
        if status_ctx:
            status_ctx.start()
            
        # 抓取 Codex
        if os.path.exists(args.codex_dir):
            if status_ctx:
                status_ctx.update("[bold green]正在解析 Codex 数据库与 Rollout Token 日志...")
            all_sessions.extend(read_codex_data(args.codex_dir))
        
        # 抓取 Antigravity
        if os.path.exists(args.antigravity_dir):
            if status_ctx:
                status_ctx.update("[bold green]正在解析 Antigravity 智能体对话与环境日志...")
            all_sessions.extend(read_antigravity_data(args.antigravity_dir, "Antigravity"))
            
        # 抓取 Antigravity IDE
        if os.path.exists(args.antigravity_ide_dir):
            if status_ctx:
                status_ctx.update("[bold green]正在解析 Antigravity IDE 对话与环境日志...")
            all_sessions.extend(read_antigravity_data(args.antigravity_ide_dir, "Antigravity IDE"))
    finally:
        if status_ctx:
            status_ctx.stop()
        else:
            print(" 完成！\n")
 
    if not all_sessions:
        print("⚠️ 未发现任何 AI 会话记录。请检查客户端数据目录是否正确！")
        return

    # 2. 时区转换与过滤
    today = datetime.datetime.now().astimezone()
    today_date = today.date()
    
    if args.days > 0:
        cutoff_date = today_date - datetime.timedelta(days=args.days - 1)
        filtered_sessions = [s for s in all_sessions if s["created_at"].date() >= cutoff_date]
        # 补全指定范围内的所有日期（即使当天没有记录，也显示 0）
        dates = [(cutoff_date + datetime.timedelta(days=i)).strftime("%Y-%m-%d") for i in range(args.days)]
    else:
        filtered_sessions = all_sessions
        # 按自然日排序提取所有有记录的日期
        all_dates = sorted(list(set(s["created_at"].strftime("%Y-%m-%d") for s in filtered_sessions)))
        dates = all_dates

    # 3. 按日统计基础指标
    daily_stats = defaultdict(lambda: {
        "Codex": {"sessions": 0, "messages": 0, "tool_calls": 0},
        "Antigravity": {"sessions": 0, "messages": 0, "tool_calls": 0},
        "Antigravity IDE": {"sessions": 0, "messages": 0, "tool_calls": 0}
    })
    
    grand_totals = {
        "Codex": {"sessions": 0, "messages": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "reasoning_output_tokens": 0},
        "Antigravity": {"sessions": 0, "messages": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "reasoning_output_tokens": 0},
        "Antigravity IDE": {"sessions": 0, "messages": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "reasoning_output_tokens": 0},
        "Total": {"sessions": 0, "messages": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "reasoning_output_tokens": 0}
    }

    # 4. v2.0 硬核指标初始化
    hours_stats = [0] * 24        # 24H 作息分布
    model_stats = defaultdict(int)  # 模型出勤次数
    cwd_stats = defaultdict(int)    # 项目协作会话数
    branch_stats = defaultdict(int) # 分支协作会话数
    trust_stats = defaultdict(int)  # 智能体审批模式分布

    # 累加每日及高级维度数据
    for s in filtered_sessions:
        date_str = s["created_at"].strftime("%Y-%m-%d")
        client = s["client"]
        
        # 基础指标累加
        daily_stats[date_str][client]["sessions"] += 1
        daily_stats[date_str][client]["messages"] += s["messages"]
        daily_stats[date_str][client]["tool_calls"] += s["tool_calls"]
        
        # Token 深度累加
        grand_totals[client]["input_tokens"] += s.get("input_tokens", 0)
        grand_totals[client]["output_tokens"] += s.get("output_tokens", 0)
        grand_totals[client]["cached_input_tokens"] += s.get("cached_input_tokens", 0)
        grand_totals[client]["reasoning_output_tokens"] += s.get("reasoning_output_tokens", 0)
        
        # v2.0 硬核习惯指标分类统计
        # 脑力作息
        for hour in s.get("hours", []):
            hours_stats[hour] += 1
        # 模型偏好
        model_stats[s.get("model", "Gemini 1.5 Pro")] += 1
        # 协作项目
        cwd_stats[s.get("cwd", "本地/未知环境")] += 1
        # 分支活动
        branch_stats[s.get("git_branch", "main")] += 1
        # 免审批信任度
        trust_stats[s.get("approval_mode", "manual")] += 1

    # 累加总计数据（基于被过滤的范围）
    for d in dates:
        for client in ["Codex", "Antigravity", "Antigravity IDE"]:
            grand_totals[client]["sessions"] += daily_stats[d][client]["sessions"]
            grand_totals[client]["messages"] += daily_stats[d][client]["messages"]
            grand_totals[client]["tool_calls"] += daily_stats[d][client]["tool_calls"]
            
    grand_totals["Total"]["sessions"] = sum(grand_totals[c]["sessions"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
    grand_totals["Total"]["messages"] = sum(grand_totals[c]["messages"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
    grand_totals["Total"]["tool_calls"] = sum(grand_totals[c]["tool_calls"] for c in ["Codex", "Antigravity", "Antigravity IDE"])
    
    # 累加 Token 综合总计
    for key in ["input_tokens", "output_tokens", "cached_input_tokens", "reasoning_output_tokens"]:
        grand_totals["Total"][key] = sum(grand_totals[c][key] for c in ["Codex", "Antigravity", "Antigravity IDE"])

    # 5. 最活跃会话排行（按工具调用量排序）
    top_sessions = sorted(filtered_sessions, key=lambda x: x["tool_calls"], reverse=True)[:args.top]

    # 6. 渲染展示
    reversed_dates = list(reversed(dates))
    
    if HAS_RICH:
        print_rich_table(reversed_dates, daily_stats, grand_totals, top_sessions, args.days, hours_stats, model_stats, cwd_stats, branch_stats, trust_stats)
    else:
        print_ascii_table(reversed_dates, daily_stats, grand_totals, top_sessions, args.days, hours_stats, model_stats, cwd_stats, branch_stats, trust_stats)



if __name__ == "__main__":
    main()
