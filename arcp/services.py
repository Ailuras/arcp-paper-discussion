"""讨论班排期相关的业务逻辑。"""
from datetime import date, timedelta
from pathlib import Path
from flask import current_app, render_template
from arcp.extensions import db
from arcp.models import GRADE_MAX, GRADE_OTHER, Member, MeetingConfig, Paper, WEEKDAY_LABELS

SITE_URL = 'https://arcp.kylelv.com'

# 安排新轮时，新建论文的占位标题
PLACEHOLDER_TITLE = '待定'


def discard_paper_pdf(filename):
    """仅清理已不再被记录引用的文件。清理失败时保留已提交的修改。"""
    if not filename:
        return
    if filename in ('.', '..') or Path(filename).name != filename:
        current_app.logger.warning('跳过异常的论文附件路径')
        return
    try:
        (Path(current_app.config['PAPER_UPLOAD_FOLDER']) / filename).unlink(missing_ok=True)
    except OSError:
        current_app.logger.warning('未能清理旧论文附件，请检查存储权限', exc_info=True)


def ordered_members():
    """按自定义排序值返回在册（未归档）成员，用于成员展示、通知与报销。"""
    return (Member.query
            .filter_by(archived=False)
            .order_by(Member.order_index, Member.id)
            .all())


def schedulable_members():
    """返回会参与论文讲解排轮的成员，“其他”成员不参与。"""
    return [member for member in ordered_members() if member.is_schedulable]


def archived_members():
    """返回已归档（毕业）成员，仅用于后台查看与恢复。"""
    return (Member.query
            .filter_by(archived=True)
            .order_by(Member.name)
            .all())


def get_meeting_weekday():
    cfg = MeetingConfig.query.first()
    return cfg.weekday if cfg else 2


def reset_member_order():
    """按"年级高低（高年级优先），相同年级按姓名字典序"重排在册成员。"""
    members = Member.query.filter_by(archived=False).all()
    members.sort(key=lambda m: (m.grade_priority, m.name))
    for index, member in enumerate(members):
        member.order_index = index
    db.session.commit()


def next_order_index():
    """新成员追加到末尾时使用的排序值。"""
    last = Member.query.order_by(Member.order_index.desc()).first()
    return (last.order_index + 1) if last else 0


def auto_update_grades(today=None):
    """每年 8 月自动给数字年级成员升一级；“其他”成员不受影响。"""
    today = today or date.today()
    if today.month != 8:
        return 0

    members = Member.query.filter_by(archived=False).all()
    updated = 0
    for member in members:
        try:
            grade = int(member.grade)
        except (TypeError, ValueError):
            continue
        if grade == GRADE_OTHER or member.last_grade_update_year == today.year:
            continue
        member.grade = GRADE_OTHER if grade >= GRADE_MAX else grade + 1
        member.last_grade_update_year = today.year
        updated += 1

    if updated:
        db.session.commit()
    return updated


def _next_meeting_on_or_after(d, weekday):
    return d + timedelta(days=(weekday - d.weekday()) % 7)


def week_start(day):
    return day - timedelta(days=day.weekday())


def check_schedule_weeks(dates):
    """在 SQLite 写事务内检查受影响的自然周。旧库其他周的冲突不阻塞编辑。"""
    weeks = {week_start(day) for day in dates}
    if not weeks:
        return
    db.session.flush()
    booked = set()
    query = db.session.query(Paper.date).filter(
        Paper.date.between(min(weeks), max(weeks) + timedelta(days=6))
    )
    for day, in query:
        monday = week_start(day)
        if monday in weeks and monday in booked:
            raise ValueError(f'{monday:%Y/%m/%d} 这一周已有排班，每周只能安排一篇论文。')
        booked.add(monday)


def next_open_meeting_date():
    """返回最近一个整周尚未排班的开会日。"""
    candidate = _next_meeting_on_or_after(date.today(), get_meeting_weekday())
    dates = db.session.query(Paper.date).filter(Paper.date >= week_start(candidate))
    booked = {week_start(day) for day, in dates}
    while week_start(candidate) in booked:
        candidate += timedelta(weeks=1)
    return candidate


def schedule_new_round():
    """将全体成员按顺序追加到时间表中，每周开会日各排一位。

    返回 (created_count, message)。
    """
    members = schedulable_members()
    if not members:
        return 0, '没有可排期的成员，请先在后台添加成员'

    weekday = get_meeting_weekday()
    today = date.today()
    last = Paper.query.order_by(Paper.date.desc()).first()

    # 即使临时调到本周较早的日期，下一轮也从下一自然周开始。
    earliest = max(today, week_start(last.date) + timedelta(weeks=1)) if last else today
    start = _next_meeting_on_or_after(earliest, weekday)
    dates = []
    for offset, member in enumerate(members):
        meeting_date = start + timedelta(weeks=offset)
        dates.append(meeting_date)
        db.session.add(Paper(date=meeting_date, owner_id=member.id, presenter=member.name, title=PLACEHOLDER_TITLE))
    try:
        check_schedule_weeks(dates)
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return 0, str(exc)

    return len(members), f'已为 {len(members)} 位成员排好新一轮（自 {start.strftime("%Y/%m/%d")} 起）'


def notification_emails():
    """通知收件人 = 填写了邮箱的在册（未归档）成员。"""
    return [m.email for m in Member.query.filter(
        Member.archived == False,  # noqa: E712
        Member.email.isnot(None),
        Member.email != '',
    ).all()]


def _format_paper(paper):
    """将 Paper 整理为邮件模板使用的简单结构。"""
    return {
        'date': paper.date.strftime('%Y/%m/%d'),
        'weekday': WEEKDAY_LABELS[paper.date.weekday()],
        'presenter': paper.presenter,
        'title': paper.title or '待定',
    }


def build_notification_content(papers):
    """合并同日讲解，后续排期按日期取三次，保留同一天的所有论文。"""
    meeting_date = papers[0].date
    future_dates = (db.select(Paper.date).where(Paper.date > meeting_date)
                    .distinct().order_by(Paper.date).limit(3))
    future_papers = (Paper.query.filter(Paper.date.in_(future_dates))
                     .order_by(Paper.date, Paper.id).all())
    talks = [_format_paper(p) for p in papers]
    upcoming = [_format_paper(p) for p in future_papers]

    presenters = '、'.join(item['presenter'] for item in talks)
    subject = f"论文讲解提醒：{talks[0]['date']}（{presenters}）"

    lines = [
        '提醒：下次论文讲解安排', '',
        f"时间：{talks[0]['date']}（{talks[0]['weekday']}）",
    ]
    for item in talks:
        lines.extend([f"讲解人：{item['presenter']}", f"论文名称：{item['title']}", ''])
    if upcoming:
        lines.append('后续安排：')
        for item in upcoming:
            lines.append(f"  {item['date']}（{item['weekday']}） - {item['presenter']} - {item['title']}")
        lines.append('')
    lines.append(f'请访问讨论班网站查看和编辑具体安排：{SITE_URL}')
    text_body = '\n'.join(lines)

    html_body = render_template(
        'email/notification.html',
        talks=talks,
        upcoming=upcoming,
        site_url=SITE_URL,
    )
    return subject, text_body, html_body
