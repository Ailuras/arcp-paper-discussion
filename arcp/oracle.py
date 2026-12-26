"""组会抽签，只使用公开排班日期。签面不影响实际排班。"""
from datetime import timedelta
from random import choice, randint

# 国务院办公厅公布的放假区间（含首尾）和调休上班日。每年公布后补充。
# https://www.gov.cn/zhengce/zhengceku/202411/content_6986383.htm
# https://www.gov.cn/zhengce/zhengceku/202511/content_7047091.htm
# https://www.gov.cn/zhengce/zhengceku/202611/content_7085102.htm
_CALENDAR = {
    2025: (
        ('元旦', '01-01', '01-01', ()),
        ('春节', '01-28', '02-04', ('01-26', '02-08')),
        ('清明节', '04-04', '04-06', ()),
        ('劳动节', '05-01', '05-05', ('04-27',)),
        ('端午节', '05-31', '06-02', ()),
        ('国庆节、中秋节', '10-01', '10-08', ('09-28', '10-11')),
    ),
    2026: (
        ('元旦', '01-01', '01-03', ('01-04',)),
        ('春节', '02-15', '02-23', ('02-14', '02-28')),
        ('清明节', '04-04', '04-06', ()),
        ('劳动节', '05-01', '05-05', ('05-09',)),
        ('端午节', '06-19', '06-21', ()),
        ('中秋节', '09-25', '09-27', ()),
        ('国庆节', '10-01', '10-07', ('09-20', '10-10')),
    ),
    2027: (
        ('元旦', '01-01', '01-03', ()),
        ('春节', '02-05', '02-13', ('01-31', '02-14')),
        ('清明节', '04-03', '04-05', ()),
        ('劳动节', '05-01', '05-05', ('05-08',)),
        ('端午节', '06-09', '06-09', ()),
        ('中秋节', '09-15', '09-15', ()),
        ('国庆节', '10-01', '10-07', ('09-26', '10-09')),
    ),
}

HISTORY_WEEKS = 12


def calendar_effect(day):
    """返回日历说明与开会签的百分点调整，补班优先于周末。"""
    key = day.strftime('%m-%d')
    for name, start, end, work_days in _CALENDAR.get(day.year, ()):
        if key in work_days:
            return name + '调休补班', 0
        if start <= key <= end:
            return name + '假期', -55
    if day.year not in _CALENDAR:
        return '该年假期表未收录，仅参考星期', -20 if day.weekday() >= 5 else 0
    if day.weekday() >= 5:
        return '周末', -20
    tomorrow = day + timedelta(days=1)
    for name, start, _, _ in _CALENDAR.get(tomorrow.year, ()):
        if tomorrow.strftime('%m-%d') == start:
            return name + '前一天', -15
    return '普通工作日', 0


def draw(day, monday, history):
    """按此前完整自然周计算排班频率。同一周多篇论文只算一次。"""
    weeks = {((monday - d).days + 6) // 7
             for d in history if d < monday}
    observed = min(HISTORY_WEEKS, max(weeks, default=0))
    active = sum(n <= observed for n in weeks)
    base = round(50 + 40 * active / observed) if observed else 70
    label, adjustment = calendar_effect(day)
    chance = max(5, base + adjustment)
    roll = randint(1, 100)
    meeting = roll <= chance
    if meeting:
        fortune = choice((
            '投影仪醒了。最后一页的“谢谢”准备好了吗？',
            '猫咪已经占了前排。宜带着问题入场。',
            '求解器返回 SAT。记得把充电器也带上。',
        ))
    else:
        fortune = choice((
            '猫咪把激光笔藏起来了。先看一眼群消息。',
            '水晶球里只有一把空椅子。闹钟先别关。',
            '猫咪刚提交了睡懒觉申请，正在等老师批复。',
        ))
    return dict(date=day.isoformat(), calendar=label, adjustment=adjustment,
                observed=observed, active=active, base=base, chance=chance, roll=roll,
                verdict='开会签' if meeting else '休会签', fortune=fortune)
