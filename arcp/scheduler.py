from datetime import datetime, timedelta
import atexit
from flask_mail import Message
from sqlalchemy import text
from apscheduler.schedulers.background import BackgroundScheduler
from arcp.extensions import db, mail
from arcp.models import EmailConfig, Paper, SentNotification
from arcp.services import notification_emails, build_notification_content

def send_notification(app):
    """检查并发送邮件通知"""
    with app.app_context():
        config = EmailConfig.query.first()
        if not config or not config.enabled:
            return
        
        now = datetime.now()
        today = now.date()
        current_time = now.time()
        notification_time = config.notification_time
        
        # 计算当前时间与通知时间的分钟差
        current_minutes = current_time.hour * 60 + current_time.minute
        notification_minutes = notification_time.hour * 60 + notification_time.minute
        time_diff = abs(current_minutes - notification_minutes)
        
        # 只在通知时间前后30分钟内才发送
        if time_diff > 30:
            return
        
        # 计算应该发送通知的论文日期
        target_date = today + timedelta(days=config.days_before)
        
        # 多进程同时启动或触发定时器时，只有先拿到写锁的一方可以登记这次提醒。
        db.session.execute(text('BEGIN IMMEDIATE'))
        # 同日多篇合并发送，已通知的论文不重复发送。
        sent = db.select(SentNotification.paper_id).where(SentNotification.sent_date == today)
        papers = (Paper.query.filter(Paper.date == target_date, Paper.id.not_in(sent))
                  .order_by(Paper.id).all())
        if not papers:
            return
        
        # 获取收件人列表（填写了邮箱的成员）
        recipients = notification_emails()
        if not recipients:
            return
        
        subject, text_body, html_body = build_notification_content(papers)

        reserved_ids = []
        try:
            msg = Message(
                subject=subject,
                bcc=recipients,
                body=text_body,
                html=html_body,
                sender=('ARCP讨论班', app.config['MAIL_DEFAULT_SENDER'])
            )
            # 先提交占位，再连接邮件服务器，避免网络等待期间锁住排班和报销。
            notices = [SentNotification(paper_id=p.id, sent_date=today) for p in papers]
            db.session.add_all(notices)
            db.session.flush()
            ids = [notice.id for notice in notices]
            db.session.commit()
            reserved_ids = ids
            mail.send(msg)
        except Exception as exc:
            db.session.rollback()
            if reserved_ids:
                SentNotification.query.filter(SentNotification.id.in_(reserved_ids)).delete(
                    synchronize_session=False
                )
                db.session.commit()
            app.logger.error('论文讲解提醒发送或记录失败 (%s)', type(exc).__name__)
        else:
            app.logger.info('已发送 %s 的 %d 篇论文讲解提醒', target_date, len(notices))

def init_scheduler(app):
    """初始化定时任务 - 每30分钟检查一次，确保不漏通知"""
    scheduler = BackgroundScheduler()
    # 每30分钟检查一次，配合30分钟时间窗口，保证至少检查一次
    scheduler.add_job(
        func=send_notification, 
        trigger='interval',
        minutes=30,
        args=[app],
        id='email_notification'
    )
    scheduler.start()
    
    # 启动时立即检查一次
    send_notification(app)
    
    # 确保应用退出时关闭定时任务
    atexit.register(lambda: scheduler.shutdown())
    return scheduler
