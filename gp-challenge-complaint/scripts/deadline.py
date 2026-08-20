#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
政府采购工作日时限计算器
仅依赖 Python 标准库。

工作日 = 除法定节假日和休息日以外的日期。中国实行调休，部分周末为工作日、
部分工作日为假期，因此不能简单按"跳过周六周日"计算。本脚本内置国务院办公厅
公布的节假日与调休安排。

用法：
    # 通用：从某日起算 N 个工作日
    python3 deadline.py --from 2026-08-05 --days 7

    # 全流程：给定质疑起算日，一次算出质疑、答复、投诉、处理的全部节点
    python3 deadline.py --flow 2026-08-05

    # 查询某日是否工作日
    python3 deadline.py --check 2026-02-16

各环节法定期限（现行有效版本）：
    质疑        知道或应知权益受损之日起 7 个工作日内     政府采购法第52条
    答复        采购人收到质疑后 7 个工作日内             政府采购法第53条、94号令第13条
    投诉        答复期满后 15 个工作日内                  政府采购法第55条
    受理审查    财政部门收到投诉后 5 个工作日内            94号令第21条
    处理决定    财政部门收到投诉后 30 个工作日内           政府采购法第56条、94号令第29条
                （检验检测鉴定专家评审及补正材料时间不计入）

"应知之日"起算点（政府采购法实施条例第53条）：
    对采购文件质疑    —— 收到采购文件之日，或采购文件公告期限届满之日
    对采购过程质疑    —— 各采购程序环节结束之日
    对中标成交结果质疑 —— 中标或成交结果公告期限届满之日
                         （注意：不是公告发布之日。87号令规定中标结果公告
                          期限为1个工作日，届满日为发布日的次日）

期间计算：起算日当日不计入，自次日起算（民法典第201条）。期间届满日为
节假日的，以节假日结束的次日为届满日——但本脚本按"第N个工作日"直接推算，
结果本身即为工作日，无需再顺延。

【重要】节假日表须随国务院办公厅每年发布的通知更新。脚本对未收录年份会
明确报错而不是静默按周末推算——法定期限不容许估算。
"""

import argparse
import datetime as dt
import sys

# ---------------------------------------------------------------------------
# 法定节假日与调休安排
#   holidays  : 放假的日期（含调休放假）
#   workdays  : 因调休而需要上班的周末
# 数据来源：国务院办公厅关于部分节假日安排的通知
# ---------------------------------------------------------------------------

HOLIDAY_DATA = {
    2025: {
        # 国办发明电〔2024〕7号
        "holidays": [
            "2025-01-01",
            # 春节 1/28(除夕)-2/4
            "2025-01-28", "2025-01-29", "2025-01-30", "2025-01-31",
            "2025-02-01", "2025-02-02", "2025-02-03", "2025-02-04",
            # 清明 4/4-4/6
            "2025-04-04", "2025-04-05", "2025-04-06",
            # 劳动节 5/1-5/5
            "2025-05-01", "2025-05-02", "2025-05-03", "2025-05-04", "2025-05-05",
            # 端午 5/31-6/2
            "2025-05-31", "2025-06-01", "2025-06-02",
            # 国庆中秋 10/1-10/8
            "2025-10-01", "2025-10-02", "2025-10-03", "2025-10-04",
            "2025-10-05", "2025-10-06", "2025-10-07", "2025-10-08",
        ],
        "workdays": [
            "2025-01-26", "2025-02-08",   # 春节调休
            "2025-04-27",                 # 劳动节调休
            "2025-09-28", "2025-10-11",   # 国庆调休
        ],
    },
    2026: {
        # 国办发明电〔2025〕7号
        "holidays": [
            # 元旦 1/1-1/3
            "2026-01-01", "2026-01-02", "2026-01-03",
            # 春节 2/15(腊月廿八)-2/23(正月初七)
            "2026-02-15", "2026-02-16", "2026-02-17", "2026-02-18", "2026-02-19",
            "2026-02-20", "2026-02-21", "2026-02-22", "2026-02-23",
            # 清明 4/4-4/6（不调休）
            "2026-04-04", "2026-04-05", "2026-04-06",
            # 劳动节 5/1-5/5
            "2026-05-01", "2026-05-02", "2026-05-03", "2026-05-04", "2026-05-05",
            # 端午 6/19-6/21（不调休）
            "2026-06-19", "2026-06-20", "2026-06-21",
            # 中秋 9/25-9/27（不调休）
            "2026-09-25", "2026-09-26", "2026-09-27",
            # 国庆 10/1-10/7
            "2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04",
            "2026-10-05", "2026-10-06", "2026-10-07",
        ],
        "workdays": [
            "2026-01-04",                 # 元旦调休
            "2026-02-14", "2026-02-28",   # 春节调休
            "2026-05-09",                 # 劳动节调休
            "2026-09-20", "2026-10-10",   # 国庆调休
        ],
    },
}

HOLIDAYS = set()
EXTRA_WORKDAYS = set()
COVERED_YEARS = set()
for _y, _d in HOLIDAY_DATA.items():
    COVERED_YEARS.add(_y)
    HOLIDAYS.update(dt.date.fromisoformat(x) for x in _d["holidays"])
    EXTRA_WORKDAYS.update(dt.date.fromisoformat(x) for x in _d["workdays"])


def ensure_covered(d: dt.date):
    if d.year not in COVERED_YEARS:
        sys.exit(
            f"错误：{d.year} 年的法定节假日安排尚未收录，无法准确计算工作日。\n"
            f"当前已收录年份：{sorted(COVERED_YEARS)}\n"
            f"请查询《国务院办公厅关于 {d.year} 年部分节假日安排的通知》"
            f"（gov.cn 或中国政府网发布），补充到本脚本的 HOLIDAY_DATA 后重试。\n"
            f"法定期限不容许估算，脚本拒绝按周末近似推算。"
        )


def is_workday(d: dt.date) -> bool:
    ensure_covered(d)
    if d in EXTRA_WORKDAYS:
        return True
    if d in HOLIDAYS:
        return False
    return d.weekday() < 5


def day_label(d: dt.date) -> str:
    wk = "一二三四五六日"[d.weekday()]
    if d in EXTRA_WORKDAYS:
        note = "（调休上班）"
    elif d in HOLIDAYS:
        note = "（法定假日）"
    elif d.weekday() >= 5:
        note = "（休息日）"
    else:
        note = ""
    return f"{d.isoformat()} 周{wk}{note}"


def add_workdays(start: dt.date, n: int):
    """自 start 的次日起算，返回第 n 个工作日（即期限届满日）及经过的日历天数。"""
    ensure_covered(start)
    d = start
    count = 0
    guard = 0
    while count < n:
        d += dt.timedelta(days=1)
        guard += 1
        if guard > 400:
            sys.exit("错误：计算超出 400 天，请检查输入。")
        ensure_covered(d)
        if is_workday(d):
            count += 1
    return d, (d - start).days


def countdown(deadline: dt.date, today: dt.date = None):
    today = today or dt.date.today()
    cal = (deadline - today).days
    if cal < 0:
        return f"已超期 {-cal} 个日历日"
    # 剩余工作日
    d, n = today, 0
    while d < deadline:
        d += dt.timedelta(days=1)
        if d.year in COVERED_YEARS and is_workday(d):
            n += 1
    return f"剩余 {cal} 个日历日 / 约 {n} 个工作日"


def cmd_from(start: dt.date, days: int):
    end, cal = add_workdays(start, days)
    print(f"\n起算日：{day_label(start)}（当日不计入，自次日起算）")
    print(f"期限：{days} 个工作日")
    print(f"届满日：{day_label(end)}")
    print(f"跨越 {cal} 个日历日")
    print(f"倒计时：{countdown(end)}")
    print("\n逐日明细：")
    d, c = start, 0
    while d < end:
        d += dt.timedelta(days=1)
        if is_workday(d):
            c += 1
            print(f"  第 {c:>2} 个工作日  {day_label(d)}")
        else:
            print(f"  {'':>13} {day_label(d)}")


def cmd_flow(start: dt.date):
    print("\n" + "=" * 66)
    print("政府采购质疑投诉全流程时限推算")
    print("=" * 66)
    print(f"\n【起算日】{day_label(start)}")
    print("  即《政府采购法实施条例》第53条规定的'知道或应知权益受损之日'。")
    print("  务必先确认该日期取值正确：")
    print("    · 质疑采购文件 → 收到采购文件之日，或采购文件公告期限届满之日")
    print("    · 质疑采购过程 → 各采购程序环节结束之日")
    print("    · 质疑中标结果 → 中标/成交结果公告期限届满之日（非发布之日）")

    q_end, _ = add_workdays(start, 7)
    print(f"\n① 质疑期限届满：{day_label(q_end)}")
    print(f"   依据：政府采购法第52条（7个工作日）")
    print(f"   倒计时：{countdown(q_end)}")
    print("   ⚠ 逾期则质疑权消灭，且无法再就该事项投诉（质疑是投诉的前置程序）")

    print("\n   以下节点以'实际提交质疑之日'为基准，此处按最晚提交日推算：")
    submit = q_end

    a_end, _ = add_workdays(submit, 7)
    print(f"\n② 采购人/代理机构答复期限届满：{day_label(a_end)}")
    print(f"   依据：政府采购法第53条、94号令第13条（收到质疑后7个工作日）")

    c_end, _ = add_workdays(a_end, 15)
    print(f"\n③ 投诉期限届满：{day_label(c_end)}")
    print(f"   依据：政府采购法第55条（答复期满后15个工作日）")
    print("   注意：起算点是'答复期满后'，不是'收到答复后'。")
    print("   对方提前答复的，投诉期仍自第7个工作日届满后起算；但各地财政部门")
    print("   理解可能存在差异，稳妥做法是按较早口径准备。")

    r_end, _ = add_workdays(c_end, 5)
    print(f"\n④ 财政部门受理审查期限（自收到投诉起5个工作日）：{day_label(r_end)}")
    print(f"   依据：94号令第21条")

    p_end, _ = add_workdays(c_end, 30)
    print(f"\n⑤ 财政部门处理决定期限（自收到投诉起30个工作日）：{day_label(p_end)}")
    print(f"   依据：政府采购法第56条、94号令第29条")
    print("   检验、检测、鉴定、专家评审以及投诉人补正材料的时间不计入。")

    print("\n" + "-" * 66)
    print("提醒：以上为按最晚时点推算的时间表。实际应以真实的质疑提交日、")
    print("答复收到日、投诉受理日重新计算。递交时务必保留送达凭证——投诉")
    print("阶段财政部门首先审查的就是是否已依法质疑。")
    print("-" * 66)


def main():
    p = argparse.ArgumentParser(
        description="政府采购工作日时限计算器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--from", dest="start", help="起算日 YYYY-MM-DD")
    p.add_argument("--days", type=int, help="工作日数")
    p.add_argument("--flow", help="全流程推算，给定质疑起算日 YYYY-MM-DD")
    p.add_argument("--check", help="查询某日是否工作日 YYYY-MM-DD")
    a = p.parse_args()

    try:
        if a.check:
            d = dt.date.fromisoformat(a.check)
            print(f"{day_label(d)} → {'工作日' if is_workday(d) else '非工作日'}")
        elif a.flow:
            cmd_flow(dt.date.fromisoformat(a.flow))
        elif a.start and a.days:
            cmd_from(dt.date.fromisoformat(a.start), a.days)
        else:
            p.print_help()
            print(__doc__)
    except ValueError as e:
        sys.exit(f"日期格式错误，应为 YYYY-MM-DD：{e}")


if __name__ == "__main__":
    main()
