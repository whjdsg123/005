from datetime import datetime, timedelta
from app import db
from app.models import Notification, TodoItem, User, BorrowRecord, BookReservation, BookRecommendation, BookAcquisition, DigitalAchievement

class NotificationService:
    
    @staticmethod
    def create_notification(user_id, title, content, notification_type='system'):
        notification = Notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type=notification_type,
            is_read=False
        )
        db.session.add(notification)
        db.session.commit()
        return notification
    
    @staticmethod
    def create_todo(user_id, title, description, priority='medium', due_date=None):
        todo = TodoItem(
            user_id=user_id,
            title=title,
            description=description,
            priority=priority,
            due_date=due_date,
            status='pending'
        )
        db.session.add(todo)
        db.session.commit()
        return todo
    
    @staticmethod
    def send_borrow_due_reminder(borrow_record, days_before=3):
        user_id = borrow_record.user_id
        book_title = borrow_record.book.title if borrow_record.book else '未知图书'
        due_date = borrow_record.due_date
        
        if isinstance(due_date, str):
            due_date = datetime.fromisoformat(due_date)
        
        days_remaining = (due_date.date() - datetime.utcnow().date()).days
        
        title = f'借阅到期提醒：《{book_title}》'
        content = f'您借阅的图书《{book_title}》将在{days_remaining}天后到期。请及时归还或办理续借手续。\n到期日期：{due_date.strftime("%Y-%m-%d")}'
        
        return NotificationService.create_notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type='borrow_due'
        )
    
    @staticmethod
    def send_borrow_overdue_notice(borrow_record):
        user_id = borrow_record.user_id
        book_title = borrow_record.book.title if borrow_record.book else '未知图书'
        due_date = borrow_record.due_date
        
        if isinstance(due_date, str):
            due_date = datetime.fromisoformat(due_date)
        
        days_overdue = (datetime.utcnow().date() - due_date.date()).days
        
        title = f'借阅逾期通知：《{book_title}》'
        content = f'您借阅的图书《{book_title}》已逾期{days_overdue}天。请尽快归还，逾期将可能产生滞纳金。\n应还日期：{due_date.strftime("%Y-%m-%d")}'
        
        return NotificationService.create_notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type='borrow_due'
        )
    
    @staticmethod
    def send_reservation_available_notice(book_reservation):
        user_id = book_reservation.user_id
        book_title = book_reservation.book.title if book_reservation.book else '未知图书'
        
        title = f'预约图书到馆：《{book_title}》'
        content = f'您预约的图书《{book_title}》现在已可用。请尽快到馆办理借阅手续。'
        
        return NotificationService.create_notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type='reservation_available'
        )
    
    @staticmethod
    def send_recommendation_result_notice(recommendation):
        user_id = recommendation.user_id
        book_title = recommendation.title
        status = recommendation.status
        
        if status == 'approved':
            title = f'荐购申请已通过：《{book_title}》'
            content = f'您推荐购买的图书《{book_title}》已通过审核，将进入采购流程。'
        elif status == 'rejected':
            title = f'荐购申请已拒绝：《{book_title}》'
            reason = recommendation.rejection_reason or '未提供原因'
            content = f'您推荐购买的图书《{book_title}》未能通过审核。原因：{reason}'
        elif status == 'ordered':
            title = f'荐购图书已订购：《{book_title}》'
            content = f'您推荐购买的图书《{book_title}》已成功订购，到货后将通知您。'
        else:
            return None
        
        return NotificationService.create_notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type='recommendation_result'
        )
    
    @staticmethod
    def send_acquisition_notice_to_librarian(acquisition, action='created'):
        librarians = User.query.filter(
            User.user_type.in_(['librarian', 'admin'])
        ).all()
        
        book_title = acquisition.title
        total_price = acquisition.total_price
        
        if action == 'created':
            title = f'新采访订单待审核：《{book_title}》'
            content = f'有新的采访订单需要审核。\n图书：《{book_title}》\n总金额：¥{total_price:.2f}\n请及时处理。'
        elif action == 'approved':
            title = f'采访订单已审批：《{book_title}》'
            content = f'采访订单已审批通过。\n图书：《{book_title}》\n总金额：¥{total_price:.2f}'
        else:
            return []
        
        notifications = []
        for librarian in librarians:
            notification = NotificationService.create_notification(
                user_id=librarian.id,
                title=title,
                content=content,
                notification_type='system'
            )
            notifications.append(notification)
        
        return notifications
    
    @staticmethod
    def send_digital_achievement_notice(achievement, action='submitted'):
        user_id = achievement.user_id
        title = achievement.title
        
        if action == 'submitted':
            editors = User.query.filter(
                User.user_type.in_(['采编', 'librarian', 'admin'])
            ).all()
            
            notifications = []
            for editor in editors:
                notification_title = f'新数字成果待审核：{title}'
                content = f'有新的数字成果需要审核。\n标题：{title}\n类型：{achievement.achievement_type}\n请及时处理。'
                
                notification = NotificationService.create_notification(
                    user_id=editor.id,
                    title=notification_title,
                    content=content,
                    notification_type='system'
                )
                notifications.append(notification)
            
            return notifications
        
        elif action == 'approved':
            notification_title = f'数字成果已入库：{title}'
            content = f'您提交的数字成果《{title}》已通过审核，成功入库。'
            
            return NotificationService.create_notification(
                user_id=user_id,
                title=notification_title,
                content=content,
                notification_type='system'
            )
        
        elif action == 'rejected':
            notification_title = f'数字成果审核未通过：{title}'
            reason = achievement.review_comment or '未提供原因'
            content = f'您提交的数字成果《{title}》未能通过审核。原因：{reason}'
            
            return NotificationService.create_notification(
                user_id=user_id,
                title=notification_title,
                content=content,
                notification_type='system'
            )
        
        return None
    
    @staticmethod
    def create_review_todo_for_editors(recommendation=None, acquisition=None, achievement=None):
        editors = User.query.filter(
            User.user_type.in_(['采编', 'librarian', 'admin'])
        ).all()
        
        todos = []
        
        for editor in editors:
            if recommendation:
                todo = TodoItem(
                    user_id=editor.id,
                    title=f'审核荐购申请：《{recommendation.title}》',
                    description=f'用户 {recommendation.user.real_name if recommendation.user else "未知"} 推荐购买《{recommendation.title}》，请审核。',
                    priority='medium',
                    due_date=datetime.utcnow() + timedelta(days=3)
                )
                db.session.add(todo)
                todos.append(todo)
            
            if acquisition:
                todo = TodoItem(
                    user_id=editor.id,
                    title=f'审批采访订单：《{acquisition.title}》',
                    description=f'采访订单《{acquisition.title}》，金额 ¥{acquisition.total_price:.2f}，请审批。',
                    priority='high',
                    due_date=datetime.utcnow() + timedelta(days=2)
                )
                db.session.add(todo)
                todos.append(todo)
            
            if achievement:
                todo = TodoItem(
                    user_id=editor.id,
                    title=f'审核数字成果：{achievement.title}',
                    description=f'数字成果《{achievement.title}》（{achievement.achievement_type}）待审核，重复率 {achievement.plagiarism_score:.1%}。',
                    priority='medium',
                    due_date=datetime.utcnow() + timedelta(days=5)
                )
                db.session.add(todo)
                todos.append(todo)
        
        db.session.commit()
        return todos
    
    @staticmethod
    def send_room_reservation_reminder(reservation):
        user_id = reservation.user_id
        room_name = reservation.room.name if reservation.room else '未知研修间'
        reservation_date = reservation.reservation_date
        start_time = reservation.start_time
        
        title = f'研修间预约提醒：{room_name}'
        content = f'您预约的研修间 {room_name} 将在今天 {start_time.strftime("%H:%M")} 开始。请准时签到。\n日期：{reservation_date.strftime("%Y-%m-%d")}\n时间：{start_time.strftime("%H:%M")} - {reservation.end_time.strftime("%H:%M")}'
        
        return NotificationService.create_notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type='system'
        )
    
    @staticmethod
    def send_seat_reservation_reminder(reservation):
        user_id = reservation.user_id
        seat_number = reservation.seat.seat_number if reservation.seat else '未知座位'
        room_name = reservation.seat.room.name if reservation.seat and reservation.seat.room else ''
        reservation_date = reservation.reservation_date
        start_time = reservation.start_time
        
        title = f'座位预约提醒：{seat_number}'
        content = f'您预约的座位 {seat_number} ({room_name}) 将在今天 {start_time.strftime("%H:%M")} 开始。请准时签到。\n日期：{reservation_date.strftime("%Y-%m-%d")}\n时间：{start_time.strftime("%H:%M")} - {reservation.end_time.strftime("%H:%M")}'
        
        return NotificationService.create_notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type='system'
        )
    
    @staticmethod
    def send_reservation_cancelled_notice(reservation, reason='超时未签到', is_room=True):
        user_id = reservation.user_id
        
        if is_room:
            room_name = reservation.room.name if reservation.room else '未知研修间'
            title = f'研修间预约已取消：{room_name}'
            content = f'您预约的研修间 {room_name} 已被取消。原因：{reason}\n预约时间：{reservation.reservation_date.strftime("%Y-%m-%d")} {reservation.start_time.strftime("%H:%M")}'
        else:
            seat_number = reservation.seat.seat_number if reservation.seat else '未知座位'
            title = f'座位预约已取消：{seat_number}'
            content = f'您预约的座位 {seat_number} 已被取消。原因：{reason}\n预约时间：{reservation.reservation_date.strftime("%Y-%m-%d")} {reservation.start_time.strftime("%H:%M")}'
        
        return NotificationService.create_notification(
            user_id=user_id,
            title=title,
            content=content,
            notification_type='system'
        )


notification_service = NotificationService()
