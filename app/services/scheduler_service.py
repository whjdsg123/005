from datetime import datetime, timedelta, date, time
from flask_apscheduler import APScheduler
from app import db, create_app
from app.models import (
    BorrowRecord, BookReservation, RoomReservation, SeatReservation,
    BookRecommendation, BookAcquisition, DigitalAchievement, Notification, TodoItem
)
from app.services.notification_service import notification_service
from flask import current_app

scheduler = APScheduler()

class SchedulerService:
    
    @staticmethod
    def check_borrow_due():
        app = create_app()
        with app.app_context():
            today = datetime.utcnow().date()
            
            due_in_3_days = today + timedelta(days=3)
            due_in_1_day = today + timedelta(days=1)
            
            borrows_due_3_days = BorrowRecord.query.filter(
                BorrowRecord.status == 'borrowed',
                db.func.date(BorrowRecord.due_date) == due_in_3_days
            ).all()
            
            for borrow in borrows_due_3_days:
                existing_notification = Notification.query.filter(
                    Notification.user_id == borrow.user_id,
                    Notification.notification_type == 'borrow_due',
                    Notification.created_at >= datetime.utcnow() - timedelta(hours=24)
                ).first()
                
                if not existing_notification:
                    notification_service.send_borrow_due_reminder(borrow, days_before=3)
            
            borrows_due_1_day = BorrowRecord.query.filter(
                BorrowRecord.status == 'borrowed',
                db.func.date(BorrowRecord.due_date) == due_in_1_day
            ).all()
            
            for borrow in borrows_due_1_day:
                existing_notification = Notification.query.filter(
                    Notification.user_id == borrow.user_id,
                    Notification.notification_type == 'borrow_due',
                    Notification.created_at >= datetime.utcnow() - timedelta(hours=24)
                ).first()
                
                if not existing_notification:
                    notification_service.send_borrow_due_reminder(borrow, days_before=1)
            
            db.session.commit()
            print(f'[{datetime.now()}] 借阅到期提醒检查完成，3天后到期: {len(borrows_due_3_days)} 条，1天后到期: {len(borrows_due_1_day)} 条')
    
    @staticmethod
    def check_borrow_overdue():
        app = create_app()
        with app.app_context():
            today = datetime.utcnow().date()
            
            overdue_borrows = BorrowRecord.query.filter(
                BorrowRecord.status == 'borrowed',
                db.func.date(BorrowRecord.due_date) < today
            ).all()
            
            for borrow in overdue_borrows:
                existing_notification = Notification.query.filter(
                    Notification.user_id == borrow.user_id,
                    Notification.notification_type == 'borrow_due',
                    Notification.created_at >= datetime.utcnow() - timedelta(hours=24)
                ).first()
                
                if not existing_notification:
                    notification_service.send_borrow_overdue_notice(borrow)
            
            db.session.commit()
            print(f'[{datetime.now()}] 逾期检查完成，发现 {len(overdue_borrows)} 条逾期记录')
    
    @staticmethod
    def check_reservation_availability():
        app = create_app()
        with app.app_context():
            pending_reservations = BookReservation.query.filter_by(
                status='pending'
            ).all()
            
            for reservation in pending_reservations:
                book = reservation.book
                if book and book.available_copies > 0:
                    reservation.status = 'available'
                    
                    notification_service.send_reservation_available_notice(reservation)
                    
                    book.available_copies -= 1
                    
                    reservation.expire_date = datetime.utcnow() + timedelta(days=3)
            
            db.session.commit()
            print(f'[{datetime.now()}] 预约图书检查完成')
    
    @staticmethod
    def check_expired_book_reservations():
        app = create_app()
        with app.app_context():
            now = datetime.utcnow()
            
            expired_reservations = BookReservation.query.filter(
                BookReservation.status == 'available',
                BookReservation.expire_date < now
            ).all()
            
            for reservation in expired_reservations:
                reservation.status = 'cancelled'
                
                book = reservation.book
                if book:
                    book.available_copies += 1
            
            db.session.commit()
            print(f'[{datetime.now()}] 过期预约清理完成，清理 {len(expired_reservations)} 条')
    
    @staticmethod
    def check_room_reservation_checkin():
        app = create_app()
        with app.app_context():
            today = date.today()
            now = datetime.now()
            grace_minutes = current_app.config['RESERVATION_CHECKIN_GRACE_MINUTES'] if 'RESERVATION_CHECKIN_GRACE_MINUTES' in dir(current_app) else 15
            
            pending_reservations = RoomReservation.query.filter(
                RoomReservation.status == 'reserved',
                RoomReservation.reservation_date == today
            ).all()
            
            for reservation in pending_reservations:
                start_datetime = datetime.combine(today, reservation.start_time)
                latest_checkin_time = start_datetime + timedelta(minutes=grace_minutes)
                
                if now > latest_checkin_time:
                    reservation.status = 'cancelled'
                    
                    notification_service.send_reservation_cancelled_notice(
                        reservation, 
                        reason=f'超过{grace_minutes}分钟未签到',
                        is_room=True
                    )
            
            db.session.commit()
            print(f'[{datetime.now()}] 研修间签到检查完成')
    
    @staticmethod
    def check_seat_reservation_checkin():
        app = create_app()
        with app.app_context():
            today = date.today()
            now = datetime.now()
            grace_minutes = current_app.config['RESERVATION_CHECKIN_GRACE_MINUTES'] if 'RESERVATION_CHECKIN_GRACE_MINUTES' in dir(current_app) else 15
            
            pending_reservations = SeatReservation.query.filter(
                SeatReservation.status == 'reserved',
                SeatReservation.reservation_date == today
            ).all()
            
            for reservation in pending_reservations:
                start_datetime = datetime.combine(today, reservation.start_time)
                latest_checkin_time = start_datetime + timedelta(minutes=grace_minutes)
                
                if now > latest_checkin_time:
                    reservation.status = 'cancelled'
                    
                    notification_service.send_reservation_cancelled_notice(
                        reservation, 
                        reason=f'超过{grace_minutes}分钟未签到',
                        is_room=False
                    )
            
            db.session.commit()
            print(f'[{datetime.now()}] 座位签到检查完成')
    
    @staticmethod
    def send_reservation_reminders():
        app = create_app()
        with app.app_context():
            today = date.today()
            now = datetime.now()
            reminder_hour = 8
            
            if now.hour == reminder_hour:
                room_reservations = RoomReservation.query.filter(
                    RoomReservation.status == 'reserved',
                    RoomReservation.reservation_date == today
                ).all()
                
                for reservation in room_reservations:
                    existing_notification = Notification.query.filter(
                        Notification.user_id == reservation.user_id,
                        Notification.created_at >= datetime.utcnow() - timedelta(hours=1)
                    ).first()
                    
                    if not existing_notification:
                        notification_service.send_room_reservation_reminder(reservation)
                
                seat_reservations = SeatReservation.query.filter(
                    SeatReservation.status == 'reserved',
                    SeatReservation.reservation_date == today
                ).all()
                
                for reservation in seat_reservations:
                    existing_notification = Notification.query.filter(
                        Notification.user_id == reservation.user_id,
                        Notification.created_at >= datetime.utcnow() - timedelta(hours=1)
                    ).first()
                    
                    if not existing_notification:
                        notification_service.send_seat_reservation_reminder(reservation)
                
                db.session.commit()
                print(f'[{datetime.now()}] 预约提醒发送完成')
    
    @staticmethod
    def check_pending_reviews():
        app = create_app()
        with app.app_context():
            pending_recommendations = BookRecommendation.query.filter_by(
                status='pending'
            ).count()
            
            pending_acquisitions = BookAcquisition.query.filter_by(
                status='pending'
            ).count()
            
            pending_achievements = DigitalAchievement.query.filter_by(
                status='pending'
            ).count()
            
            total_pending = pending_recommendations + pending_acquisitions + pending_achievements
            
            if total_pending > 0:
                from app.models import User
                
                editors = User.query.filter(
                    User.user_type.in_(['采编', 'librarian', 'admin'])
                ).all()
                
                for editor in editors:
                    existing_todo = TodoItem.query.filter(
                        TodoItem.user_id == editor.id,
                        TodoItem.status == 'pending',
                        TodoItem.created_at >= datetime.utcnow() - timedelta(hours=24)
                    ).first()
                    
                    if not existing_todo:
                        todo_title = '待审核事项汇总'
                        todo_desc = f'当前有 {pending_recommendations} 个荐购申请、{pending_acquisitions} 个采访订单、{pending_achievements} 个数字成果等待审核。'
                        
                        notification_service.create_todo(
                            user_id=editor.id,
                            title=todo_title,
                            description=todo_desc,
                            priority='high' if total_pending > 5 else 'medium'
                        )
                
                db.session.commit()
            
            print(f'[{datetime.now()}] 待审核检查完成，共 {total_pending} 项待审核')
    
    @staticmethod
    def auto_checkout_expired_reservations():
        app = create_app()
        with app.app_context():
            today = date.today()
            now = datetime.now()
            
            checked_in_rooms = RoomReservation.query.filter(
                RoomReservation.status == 'checked_in'
            ).all()
            
            for reservation in checked_in_rooms:
                end_datetime = datetime.combine(reservation.reservation_date, reservation.end_time)
                
                if now > end_datetime:
                    reservation.status = 'completed'
                    reservation.checkout_time = now
            
            checked_in_seats = SeatReservation.query.filter(
                SeatReservation.status == 'checked_in'
            ).all()
            
            for reservation in checked_in_seats:
                end_datetime = datetime.combine(reservation.reservation_date, reservation.end_time)
                
                if now > end_datetime:
                    reservation.status = 'completed'
                    reservation.checkout_time = now
            
            db.session.commit()
            print(f'[{datetime.now()}] 自动签退完成')


def init_scheduler(app):
    scheduler.init_app(app)
    
    scheduler.add_job(
        id='check_borrow_due',
        func=SchedulerService.check_borrow_due,
        trigger='cron',
        hour=8,
        minute=0
    )
    
    scheduler.add_job(
        id='check_borrow_overdue',
        func=SchedulerService.check_borrow_overdue,
        trigger='cron',
        hour=9,
        minute=0
    )
    
    scheduler.add_job(
        id='check_reservation_availability',
        func=SchedulerService.check_reservation_availability,
        trigger='cron',
        hour='*',
        minute=0
    )
    
    scheduler.add_job(
        id='check_expired_book_reservations',
        func=SchedulerService.check_expired_book_reservations,
        trigger='cron',
        hour=1,
        minute=0
    )
    
    scheduler.add_job(
        id='check_room_reservation_checkin',
        func=SchedulerService.check_room_reservation_checkin,
        trigger='cron',
        minute='*/15'
    )
    
    scheduler.add_job(
        id='check_seat_reservation_checkin',
        func=SchedulerService.check_seat_reservation_checkin,
        trigger='cron',
        minute='*/15'
    )
    
    scheduler.add_job(
        id='send_reservation_reminders',
        func=SchedulerService.send_reservation_reminders,
        trigger='cron',
        hour=8,
        minute=30
    )
    
    scheduler.add_job(
        id='check_pending_reviews',
        func=SchedulerService.check_pending_reviews,
        trigger='cron',
        hour=10,
        minute=0
    )
    
    scheduler.add_job(
        id='auto_checkout_expired_reservations',
        func=SchedulerService.auto_checkout_expired_reservations,
        trigger='cron',
        minute='*/30'
    )
    
    scheduler.start()
    print('定时任务调度器已启动')


scheduler_service = SchedulerService()
