from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import Notification, TodoItem, User, BorrowRecord, BookReservation, BookRecommendation
from datetime import datetime, timedelta

notification = Blueprint('notification', __name__)

def create_notification(user_id, title, content, notification_type):
    notification = Notification(
        user_id=user_id,
        title=title,
        content=content,
        notification_type=notification_type
    )
    db.session.add(notification)
    db.session.commit()
    return notification

def create_todo(user_id, title, description, priority='medium', due_date=None):
    todo = TodoItem(
        user_id=user_id,
        title=title,
        description=description,
        priority=priority,
        due_date=due_date
    )
    db.session.add(todo)
    db.session.commit()
    return todo

# 通知管理
@notification.route('/notifications', methods=['GET'])
@jwt_required()
def get_notifications():
    current_user = get_jwt_identity()
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    is_read = request.args.get('is_read')
    notification_type = request.args.get('notification_type')
    
    query = Notification.query.filter_by(user_id=current_user['id'])
    
    if is_read is not None:
        query = query.filter_by(is_read=is_read.lower() == 'true')
    if notification_type:
        query = query.filter_by(notification_type=notification_type)
    
    pagination = query.order_by(Notification.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'notifications': [n.to_dict() for n in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page,
        'unread_count': Notification.query.filter_by(
            user_id=current_user['id'], 
            is_read=False
        ).count()
    }), 200

@notification.route('/notifications/<int:id>', methods=['GET'])
@jwt_required()
def get_notification(id):
    current_user = get_jwt_identity()
    notification_item = Notification.query.get_or_404(id)
    
    if notification_item.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    return jsonify(notification_item.to_dict()), 200

@notification.route('/notifications/<int:id>/read', methods=['POST'])
@jwt_required()
def mark_as_read(id):
    current_user = get_jwt_identity()
    notification_item = Notification.query.get_or_404(id)
    
    if notification_item.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    notification_item.is_read = True
    notification_item.read_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({
        'message': '已标记为已读',
        'notification': notification_item.to_dict()
    }), 200

@notification.route('/notifications/read-all', methods=['POST'])
@jwt_required()
def mark_all_as_read():
    current_user = get_jwt_identity()
    
    notifications = Notification.query.filter_by(
        user_id=current_user['id'],
        is_read=False
    ).all()
    
    for n in notifications:
        n.is_read = True
        n.read_at = datetime.utcnow()
    
    db.session.commit()
    
    return jsonify({
        'message': f'已标记{len(notifications)}条通知为已读'
    }), 200

@notification.route('/notifications/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_notification(id):
    current_user = get_jwt_identity()
    notification_item = Notification.query.get_or_404(id)
    
    if notification_item.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    db.session.delete(notification_item)
    db.session.commit()
    
    return jsonify({'message': '通知已删除'}), 200

# 待办事项管理
@notification.route('/todos', methods=['GET'])
@jwt_required()
def get_todos():
    current_user = get_jwt_identity()
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    priority = request.args.get('priority')
    
    query = TodoItem.query.filter_by(user_id=current_user['id'])
    
    if status:
        query = query.filter_by(status=status)
    if priority:
        query = query.filter_by(priority=priority)
    
    pagination = query.order_by(
        TodoItem.status,
        TodoItem.due_date.asc().nullslast(),
        TodoItem.priority.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    return jsonify({
        'todos': [t.to_dict() for t in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page,
        'pending_count': TodoItem.query.filter_by(
            user_id=current_user['id'],
            status='pending'
        ).count()
    }), 200

@notification.route('/todos', methods=['POST'])
@jwt_required()
def create_todo_item():
    current_user = get_jwt_identity()
    data = request.get_json()
    
    if not data or 'title' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    due_date = None
    if 'due_date' in data and data['due_date']:
        try:
            due_date = datetime.strptime(data['due_date'], '%Y-%m-%dT%H:%M:%S')
        except ValueError:
            try:
                due_date = datetime.strptime(data['due_date'], '%Y-%m-%d')
            except ValueError:
                return jsonify({'error': '日期格式错误'}), 400
    
    todo = TodoItem(
        user_id=current_user['id'],
        title=data['title'],
        description=data.get('description'),
        priority=data.get('priority', 'medium'),
        due_date=due_date
    )
    
    db.session.add(todo)
    db.session.commit()
    
    return jsonify({
        'message': '待办事项创建成功',
        'todo': todo.to_dict()
    }), 201

@notification.route('/todos/<int:id>', methods=['GET'])
@jwt_required()
def get_todo(id):
    current_user = get_jwt_identity()
    todo = TodoItem.query.get_or_404(id)
    
    if todo.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    return jsonify(todo.to_dict()), 200

@notification.route('/todos/<int:id>', methods=['PUT'])
@jwt_required()
def update_todo(id):
    current_user = get_jwt_identity()
    todo = TodoItem.query.get_or_404(id)
    
    if todo.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    data = request.get_json()
    
    for key in ['title', 'description', 'priority']:
        if key in data:
            setattr(todo, key, data[key])
    
    if 'due_date' in data:
        if data['due_date'] is None:
            todo.due_date = None
        else:
            try:
                todo.due_date = datetime.strptime(data['due_date'], '%Y-%m-%dT%H:%M:%S')
            except ValueError:
                try:
                    todo.due_date = datetime.strptime(data['due_date'], '%Y-%m-%d')
                except ValueError:
                    return jsonify({'error': '日期格式错误'}), 400
    
    db.session.commit()
    
    return jsonify({
        'message': '待办事项更新成功',
        'todo': todo.to_dict()
    }), 200

@notification.route('/todos/<int:id>/complete', methods=['POST'])
@jwt_required()
def complete_todo(id):
    current_user = get_jwt_identity()
    todo = TodoItem.query.get_or_404(id)
    
    if todo.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    todo.status = 'completed'
    todo.completed_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({
        'message': '待办事项已完成',
        'todo': todo.to_dict()
    }), 200

@notification.route('/todos/<int:id>/reopen', methods=['POST'])
@jwt_required()
def reopen_todo(id):
    current_user = get_jwt_identity()
    todo = TodoItem.query.get_or_404(id)
    
    if todo.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    todo.status = 'pending'
    todo.completed_at = None
    db.session.commit()
    
    return jsonify({
        'message': '待办事项已重新打开',
        'todo': todo.to_dict()
    }), 200

@notification.route('/todos/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_todo(id):
    current_user = get_jwt_identity()
    todo = TodoItem.query.get_or_404(id)
    
    if todo.user_id != current_user['id']:
        return jsonify({'error': '权限不足'}), 403
    
    db.session.delete(todo)
    db.session.commit()
    
    return jsonify({'message': '待办事项已删除'}), 200

# 系统通知发送（管理员功能）
@notification.route('/notifications/broadcast', methods=['POST'])
@jwt_required()
def broadcast_notification():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    data = request.get_json()
    if not data or 'title' not in data or 'content' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    user_type = data.get('user_type')
    query = User.query.filter_by(is_active=True)
    if user_type:
        query = query.filter_by(user_type=user_type)
    
    users = query.all()
    count = 0
    
    for user in users:
        notification = Notification(
            user_id=user.id,
            title=data['title'],
            content=data['content'],
            notification_type=data.get('notification_type', 'system')
        )
        db.session.add(notification)
        count += 1
    
    db.session.commit()
    
    return jsonify({
        'message': f'已向{count}位用户发送通知'
    }), 200

# 待办统计
@notification.route('/todos/stats', methods=['GET'])
@jwt_required()
def get_todo_stats():
    current_user = get_jwt_identity()
    
    today = datetime.utcnow().date()
    tomorrow = today + timedelta(days=1)
    next_week = today + timedelta(days=7)
    
    total_count = TodoItem.query.filter_by(user_id=current_user['id']).count()
    pending_count = TodoItem.query.filter_by(user_id=current_user['id'], status='pending').count()
    completed_count = TodoItem.query.filter_by(user_id=current_user['id'], status='completed').count()
    
    today_due = TodoItem.query.filter(
        TodoItem.user_id == current_user['id'],
        TodoItem.status == 'pending',
        TodoItem.due_date >= datetime.combine(today, datetime.min.time()),
        TodoItem.due_date < datetime.combine(tomorrow, datetime.min.time())
    ).count()
    
    upcoming_due = TodoItem.query.filter(
        TodoItem.user_id == current_user['id'],
        TodoItem.status == 'pending',
        TodoItem.due_date >= datetime.combine(tomorrow, datetime.min.time()),
        TodoItem.due_date < datetime.combine(next_week, datetime.min.time())
    ).count()
    
    overdue = TodoItem.query.filter(
        TodoItem.user_id == current_user['id'],
        TodoItem.status == 'pending',
        TodoItem.due_date < datetime.combine(today, datetime.min.time())
    ).count()
    
    high_priority = TodoItem.query.filter_by(
        user_id=current_user['id'],
        status='pending',
        priority='high'
    ).count()
    
    return jsonify({
        'total_count': total_count,
        'pending_count': pending_count,
        'completed_count': completed_count,
        'today_due': today_due,
        'upcoming_due': upcoming_due,
        'overdue': overdue,
        'high_priority': high_priority
    }), 200

# 通知统计
@notification.route('/notifications/stats', methods=['GET'])
@jwt_required()
def get_notification_stats():
    current_user = get_jwt_identity()
    
    total_count = Notification.query.filter_by(user_id=current_user['id']).count()
    unread_count = Notification.query.filter_by(user_id=current_user['id'], is_read=False).count()
    
    type_stats = {}
    for n_type in ['borrow_due', 'reservation_available', 'recommendation_result', 'system']:
        count = Notification.query.filter_by(
            user_id=current_user['id'],
            notification_type=n_type
        ).count()
        if count > 0:
            type_stats[n_type] = count
    
    return jsonify({
        'total_count': total_count,
        'unread_count': unread_count,
        'type_stats': type_stats
    }), 200
