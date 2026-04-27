from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, jsonify
from flask_login import login_required, current_user
from flask_mail import Message as MailMessage
from app import db, mail
from app.models import Message, Notification, User, Book, BorrowRecord, BookReservation, BookRecommendation, PurchaseOrder
from app.forms import MessageForm
from config import Config

messages = Blueprint('messages', __name__)

def send_email(subject, recipients, text_body, html_body=None):
    if not Config.MAIL_USERNAME or not Config.MAIL_PASSWORD:
        return False
    
    msg = MailMessage(subject, recipients=recipients)
    msg.body = text_body
    if html_body:
        msg.html = html_body
    
    try:
        mail.send(msg)
        return True
    except Exception:
        return False

def create_notification(user_id, title, content, notification_type='info', action_url=None):
    notification = Notification(
        user_id=user_id,
        title=title,
        content=content,
        notification_type=notification_type,
        action_url=action_url
    )
    db.session.add(notification)
    db.session.commit()
    
    user = User.query.get(user_id)
    if user and user.email:
        send_email(
            subject=f'[图书馆系统] {title}',
            recipients=[user.email],
            text_body=content
        )
    
    return notification

def create_message(sender_id, recipient_id, subject, body, message_type='notification', related_type=None, related_id=None):
    message = Message(
        sender_id=sender_id,
        recipient_id=recipient_id,
        subject=subject,
        body=body,
        message_type=message_type,
        related_type=related_type,
        related_id=related_id
    )
    db.session.add(message)
    db.session.commit()
    
    recipient = User.query.get(recipient_id)
    if recipient and recipient.email:
        send_email(
            subject=f'[图书馆系统] {subject}',
            recipients=[recipient.email],
            text_body=body
        )
    
    return message

def notify_borrow_due_soon():
    from datetime import timedelta
    today = datetime.utcnow().date()
    due_in_3_days = today + timedelta(days=3)
    
    borrows = BorrowRecord.query.filter(
        BorrowRecord.status == 'borrowed',
        BorrowRecord.due_date >= datetime.combine(today, datetime.min.time()),
        BorrowRecord.due_date <= datetime.combine(due_in_3_days, datetime.max.time())
    ).all()
    
    for borrow in borrows:
        days_remaining = (borrow.due_date.date() - today).days
        book = Book.query.get(borrow.book_id)
        
        title = f'图书即将到期提醒'
        content = f'您借阅的图书《{book.title}》将在 {days_remaining} 天后到期。\n到期日期：{borrow.due_date.strftime("%Y-%m-%d")}\n请及时归还或办理续借。'
        
        create_notification(
            user_id=borrow.user_id,
            title=title,
            content=content,
            notification_type='warning',
            action_url=url_for('books.my_borrows', _external=True)
        )
        
        create_message(
            sender_id=None,
            recipient_id=borrow.user_id,
            subject=title,
            body=content,
            message_type='reminder',
            related_type='borrow',
            related_id=borrow.id
        )

def notify_book_available(book_reservation_id):
    reservation = BookReservation.query.get(book_reservation_id)
    if not reservation:
        return
    
    book = Book.query.get(reservation.book_id)
    user = User.query.get(reservation.user_id)
    
    title = f'预约图书已到馆'
    content = f'您预约的图书《{book.title}》已到馆，请在7天内前来借阅。\n预约到期日期：{reservation.expiry_date.strftime("%Y-%m-%d")}'
    
    create_notification(
        user_id=user.id,
        title=title,
        content=content,
        notification_type='success',
        action_url=url_for('books.my_reservations', _external=True)
    )
    
    create_message(
        sender_id=None,
        recipient_id=user.id,
        subject=title,
        body=content,
        message_type='notification',
        related_type='reservation',
        related_id=reservation.id
    )

def notify_recommendation_result(recommendation_id):
    recommendation = BookRecommendation.query.get(recommendation_id)
    if not recommendation:
        return
    
    user = User.query.get(recommendation.user_id)
    
    if recommendation.status == 'approved':
        status_text = '已通过'
        notification_type = 'success'
    elif recommendation.status == 'rejected':
        status_text = '已拒绝'
        notification_type = 'warning'
    else:
        return
    
    title = f'荐购申请{status_text}'
    content = f'您的荐购申请《{recommendation.title}》{status_text}。\n'
    if recommendation.review_comment:
        content += f'审核意见：{recommendation.review_comment}'
    
    create_notification(
        user_id=user.id,
        title=title,
        content=content,
        notification_type=notification_type,
        action_url=url_for('books.my_recommendations', _external=True)
    )
    
    create_message(
        sender_id=recommendation.reviewer_id,
        recipient_id=user.id,
        subject=title,
        body=content,
        message_type='notification',
        related_type='recommendation',
        related_id=recommendation.id
    )

def notify_digital_work_result(work_id):
    from app.models import DigitalWork
    work = DigitalWork.query.get(work_id)
    if not work:
        return
    
    user = User.query.get(work.user_id)
    
    if work.status == 'approved':
        status_text = '已通过审核'
        notification_type = 'success'
    elif work.status == 'rejected':
        status_text = '未通过审核'
        notification_type = 'warning'
    else:
        return
    
    title = f'数字成果{status_text}'
    content = f'您提交的{work.work_type == "note" and "读书笔记" or "书评"}《{work.title}》{status_text}。\n'
    if work.review_comment:
        content += f'审核意见：{work.review_comment}'
    
    create_notification(
        user_id=user.id,
        title=title,
        content=content,
        notification_type=notification_type,
        action_url=url_for('digital_works.my_works', _external=True)
    )

@messages.route('/')
@login_required
def index():
    return redirect(url_for('messages.inbox'))

@messages.route('/inbox')
@login_required
def inbox():
    page = request.args.get('page', 1, type=int)
    is_read = request.args.get('read', None)
    
    query = Message.query.filter_by(recipient_id=current_user.id)
    if is_read is not None:
        query = query.filter_by(is_read=is_read.lower() == 'true')
    
    pagination = query.order_by(Message.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    unread_count = Message.query.filter_by(
        recipient_id=current_user.id,
        is_read=False
    ).count()
    
    return render_template('messages/inbox.html',
                          pagination=pagination,
                          unread_count=unread_count)

@messages.route('/sent')
@login_required
def sent():
    page = request.args.get('page', 1, type=int)
    
    pagination = Message.query.filter_by(
        sender_id=current_user.id
    ).order_by(Message.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('messages/sent.html', pagination=pagination)

@messages.route('/<int:message_id>')
@login_required
def detail(message_id):
    message = Message.query.get_or_404(message_id)
    
    if message.sender_id != current_user.id and message.recipient_id != current_user.id:
        abort(403)
    
    if message.recipient_id == current_user.id and not message.is_read:
        message.is_read = True
        message.read_at = datetime.utcnow()
        db.session.commit()
    
    return render_template('messages/detail.html', message=message)

@messages.route('/compose', methods=['GET', 'POST'])
@login_required
def compose():
    form = MessageForm()
    if form.validate_on_submit():
        message = create_message(
            sender_id=current_user.id,
            recipient_id=form.recipient.data,
            subject=form.subject.data,
            body=form.body.data,
            message_type='message'
        )
        message.is_sent = True
        message.sent_at = datetime.utcnow()
        db.session.commit()
        
        flash('消息发送成功！', 'success')
        return redirect(url_for('messages.sent'))
    
    return render_template('messages/compose.html', form=form)

@messages.route('/<int:message_id>/reply', methods=['GET', 'POST'])
@login_required
def reply(message_id):
    original = Message.query.get_or_404(message_id)
    
    if original.sender_id != current_user.id and original.recipient_id != current_user.id:
        abort(403)
    
    form = MessageForm()
    form.recipient.choices = [
        (original.sender_id, f'{original.sender.username} - {original.sender.name}')
    ] if original.sender else []
    form.recipient.data = original.sender_id
    
    if form.validate_on_submit():
        message = create_message(
            sender_id=current_user.id,
            recipient_id=form.recipient.data,
            subject=f'Re: {original.subject}',
            body=form.body.data,
            message_type='message'
        )
        message.is_sent = True
        message.sent_at = datetime.utcnow()
        db.session.commit()
        
        flash('回复发送成功！', 'success')
        return redirect(url_for('messages.sent'))
    
    return render_template('messages/reply.html',
                          form=form,
                          original=original)

@messages.route('/notifications')
@login_required
def notifications():
    page = request.args.get('page', 1, type=int)
    is_read = request.args.get('read', None)
    
    query = Notification.query.filter_by(user_id=current_user.id)
    if is_read is not None:
        query = query.filter_by(is_read=is_read.lower() == 'true')
    
    pagination = query.order_by(Notification.created_at.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    unread_count = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).count()
    
    return render_template('messages/notifications.html',
                          pagination=pagination,
                          unread_count=unread_count)

@messages.route('/notifications/<int:notification_id>')
@login_required
def notification_detail(notification_id):
    notification = Notification.query.get_or_404(notification_id)
    
    if notification.user_id != current_user.id:
        abort(403)
    
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.utcnow()
        db.session.commit()
    
    if notification.action_url:
        return redirect(notification.action_url)
    
    return render_template('messages/notification_detail.html', notification=notification)

@messages.route('/notifications/mark-read', methods=['POST'])
@login_required
def mark_all_read():
    Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).update({'is_read': True, 'read_at': datetime.utcnow()})
    
    Message.query.filter_by(
        recipient_id=current_user.id,
        is_read=False
    ).update({'is_read': True, 'read_at': datetime.utcnow()})
    
    db.session.commit()
    
    flash('所有消息已标记为已读。', 'success')
    return redirect(url_for('messages.notifications'))

@messages.route('/notifications/unread-count')
@login_required
def unread_count():
    notification_count = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).count()
    
    message_count = Message.query.filter_by(
        recipient_id=current_user.id,
        is_read=False
    ).count()
    
    return jsonify({
        'notification_count': notification_count,
        'message_count': message_count,
        'total': notification_count + message_count
    })

@messages.route('/todos')
@login_required
def todos():
    todos_list = []
    
    if current_user.is_librarian():
        pending_recommendations = BookRecommendation.query.filter_by(
            status='pending'
        ).count()
        if pending_recommendations > 0:
            todos_list.append({
                'title': '待审核荐购申请',
                'count': pending_recommendations,
                'url': url_for('books.recommendations'),
                'priority': 'high'
            })
        
        from app.models import DigitalWork
        pending_works = DigitalWork.query.filter_by(status='pending').count()
        if pending_works > 0:
            todos_list.append({
                'title': '待审核数字成果',
                'count': pending_works,
                'url': url_for('digital_works.pending'),
                'priority': 'medium'
            })
        
        pending_orders = PurchaseOrder.query.filter_by(status='pending').count()
        if pending_orders > 0:
            todos_list.append({
                'title': '待审批采购订单',
                'count': pending_orders,
                'url': url_for('books.purchase_orders'),
                'priority': 'medium'
            })
    else:
        active_borrows = BorrowRecord.query.filter_by(
            user_id=current_user.id,
            status='borrowed'
        ).count()
        if active_borrows > 0:
            todos_list.append({
                'title': '当前借阅图书',
                'count': active_borrows,
                'url': url_for('books.my_borrows'),
                'priority': 'info'
            })
        
        pending_reservations = BookReservation.query.filter_by(
            user_id=current_user.id,
            status='pending'
        ).count()
        if pending_reservations > 0:
            todos_list.append({
                'title': '预约中的图书',
                'count': pending_reservations,
                'url': url_for('books.my_reservations'),
                'priority': 'info'
            })
        
        from app.models import Reservation, SeatReservation
        active_room_reservations = Reservation.query.filter(
            Reservation.user_id == current_user.id,
            Reservation.status.in_(['reserved', 'checked_in'])
        ).count()
        
        active_seat_reservations = SeatReservation.query.filter(
            SeatReservation.user_id == current_user.id,
            SeatReservation.status.in_(['reserved', 'checked_in'])
        ).count()
        
        if active_room_reservations + active_seat_reservations > 0:
            todos_list.append({
                'title': '活跃的预约',
                'count': active_room_reservations + active_seat_reservations,
                'url': url_for('reservation.my_reservations'),
                'priority': 'info'
            })
    
    return render_template('messages/todos.html', todos=todos_list)
