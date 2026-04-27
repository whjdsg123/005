from datetime import datetime, timedelta
from flask import current_app
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
import atexit

scheduler = None

def init_scheduler(app):
    global scheduler
    
    if scheduler is not None:
        return scheduler
    
    scheduler = BackgroundScheduler(daemon=True)
    
    from app import db
    from app.models import Notification, Message, User, Book, BorrowRecord, BookReservation
    
    def check_borrow_due_reminders():
        with app.app_context():
            try:
                today = datetime.utcnow().date()
                due_in_3_days = today + timedelta(days=3)
                
                borrows = BorrowRecord.query.filter(
                    BorrowRecord.status == 'borrowed',
                    BorrowRecord.due_date >= datetime.combine(today, datetime.min.time()),
                    BorrowRecord.due_date <= datetime.combine(due_in_3_days, datetime.max.time())
                ).all()
                
                for borrow in borrows:
                    days_remaining = (borrow.due_date.date() - today).days
                    
                    existing_notification = Notification.query.filter(
                        Notification.user_id == borrow.user_id,
                        Notification.title.contains('到期提醒'),
                        Notification.created_at >= datetime.utcnow() - timedelta(hours=23)
                    ).first()
                    
                    if existing_notification:
                        continue
                    
                    book = Book.query.get(borrow.book_id)
                    
                    title = f'图书即将到期提醒'
                    content = f'您借阅的图书《{book.title}》将在 {days_remaining} 天后到期。\n到期日期：{borrow.due_date.strftime("%Y-%m-%d")}\n请及时归还或办理续借。'
                    
                    notification = Notification(
                        user_id=borrow.user_id,
                        title=title,
                        content=content,
                        notification_type='warning',
                        action_url='/books/my-borrows'
                    )
                    db.session.add(notification)
                    
                    message = Message(
                        sender_id=None,
                        recipient_id=borrow.user_id,
                        subject=title,
                        body=content,
                        message_type='reminder',
                        related_type='borrow',
                        related_id=borrow.id
                    )
                    db.session.add(message)
                
                db.session.commit()
                app.logger.info(f'[Scheduler] Checked borrow due reminders at {datetime.now()}')
                
            except Exception as e:
                app.logger.error(f'[Scheduler] Error in check_borrow_due_reminders: {e}')
                db.session.rollback()
    
    def check_overdue_books():
        with app.app_context():
            try:
                today = datetime.utcnow().date()
                
                borrows = BorrowRecord.query.filter(
                    BorrowRecord.status == 'borrowed',
                    BorrowRecord.due_date < datetime.combine(today, datetime.min.time())
                ).all()
                
                for borrow in borrows:
                    days_overdue = (today - borrow.due_date.date()).days
                    
                    existing_notification = Notification.query.filter(
                        Notification.user_id == borrow.user_id,
                        Notification.title.contains('超期'),
                        Notification.created_at >= datetime.utcnow() - timedelta(hours=23)
                    ).first()
                    
                    if existing_notification:
                        continue
                    
                    book = Book.query.get(borrow.book_id)
                    fine = days_overdue * 0.5
                    
                    title = f'图书超期提醒'
                    content = f'您借阅的图书《{book.title}》已超期 {days_overdue} 天。\n当前罚款：{fine} 元\n请尽快归还图书。'
                    
                    notification = Notification(
                        user_id=borrow.user_id,
                        title=title,
                        content=content,
                        notification_type='danger',
                        action_url='/books/my-borrows'
                    )
                    db.session.add(notification)
                    
                    message = Message(
                        sender_id=None,
                        recipient_id=borrow.user_id,
                        subject=title,
                        body=content,
                        message_type='reminder',
                        related_type='borrow',
                        related_id=borrow.id
                    )
                    db.session.add(message)
                
                db.session.commit()
                app.logger.info(f'[Scheduler] Checked overdue books at {datetime.now()}')
                
            except Exception as e:
                app.logger.error(f'[Scheduler] Error in check_overdue_books: {e}')
                db.session.rollback()
    
    def check_expired_reservations():
        with app.app_context():
            try:
                now = datetime.utcnow()
                
                expired = BookReservation.query.filter(
                    BookReservation.status == 'available',
                    BookReservation.expiry_date < now
                ).all()
                
                for res in expired:
                    res.status = 'expired'
                
                db.session.commit()
                
                if expired:
                    app.logger.info(f'[Scheduler] Marked {len(expired)} book reservations as expired')
                    
            except Exception as e:
                app.logger.error(f'[Scheduler] Error in check_expired_reservations: {e}')
                db.session.rollback()
    
    def check_study_room_reservations():
        from app.models import Reservation, SeatReservation
        with app.app_context():
            try:
                now = datetime.utcnow()
                today = now.date()
                current_time = now.time()
                
                no_show_reservations = Reservation.query.filter(
                    Reservation.status == 'reserved',
                    Reservation.reservation_date == today,
                    Reservation.start_time <= (datetime.combine(today, current_time) + timedelta(minutes=15)).time()
                ).all()
                
                for res in no_show_reservations:
                    reservation_start = datetime.combine(res.reservation_date, res.start_time)
                    if now > reservation_start + timedelta(minutes=15):
                        res.status = 'expired'
                
                no_show_seats = SeatReservation.query.filter(
                    SeatReservation.status == 'reserved',
                    SeatReservation.reservation_date == today,
                    SeatReservation.start_time <= (datetime.combine(today, current_time) + timedelta(minutes=15)).time()
                ).all()
                
                for res in no_show_seats:
                    reservation_start = datetime.combine(res.reservation_date, res.start_time)
                    if now > reservation_start + timedelta(minutes=15):
                        res.status = 'expired'
                
                db.session.commit()
                
            except Exception as e:
                app.logger.error(f'[Scheduler] Error in check_study_room_reservations: {e}')
                db.session.rollback()
    
    scheduler.add_job(
        func=check_borrow_due_reminders,
        trigger=CronTrigger(hour=9, minute=0),
        id='borrow_due_reminders',
        name='Check borrow due reminders daily at 9:00',
        replace_existing=True
    )
    
    scheduler.add_job(
        func=check_overdue_books,
        trigger=CronTrigger(hour=9, minute=15),
        id='overdue_books_check',
        name='Check overdue books daily at 9:15',
        replace_existing=True
    )
    
    scheduler.add_job(
        func=check_expired_reservations,
        trigger=IntervalTrigger(hours=1),
        id='expired_reservations_check',
        name='Check expired book reservations hourly',
        replace_existing=True
    )
    
    scheduler.add_job(
        func=check_study_room_reservations,
        trigger=IntervalTrigger(minutes=10),
        id='study_room_reservations_check',
        name='Check study room no-shows every 10 minutes',
        replace_existing=True
    )
    
    scheduler.start()
    app.logger.info('[Scheduler] Background scheduler started')
    
    def shutdown_scheduler():
        if scheduler.running:
            scheduler.shutdown()
            app.logger.info('[Scheduler] Background scheduler stopped')
    
    atexit.register(shutdown_scheduler)
    
    return scheduler

def get_scheduler():
    return scheduler

def add_manual_job(func, trigger, job_id, name=None, **kwargs):
    if scheduler and scheduler.running:
        scheduler.add_job(
            func=func,
            trigger=trigger,
            id=job_id,
            name=name or job_id,
            replace_existing=True,
            **kwargs
        )
        return True
    return False

def run_job_now(job_id):
    if scheduler and scheduler.running:
        job = scheduler.get_job(job_id)
        if job:
            job.func()
            return True
    return False
