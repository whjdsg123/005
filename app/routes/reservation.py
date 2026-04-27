from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import StudyRoom, Seat, RoomReservation, SeatReservation, User
from datetime import datetime, date, timedelta
from flask import current_app

reservation = Blueprint('reservation', __name__)

def get_max_reservation_hours(user_type):
    if user_type == 'admin' or user_type == 'librarian':
        return 8
    elif user_type == 'reader':
        return 4
    else:
        return 2

def can_reserve_room(user_type):
    return user_type in ['admin', 'librarian', 'reader']

def can_reserve_seat(user_type):
    return user_type in ['admin', 'librarian', 'reader']

# 研修间管理
@reservation.route('/rooms', methods=['POST'])
@jwt_required()
def create_room():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    data = request.get_json()
    if not data or 'name' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    room = StudyRoom(
        name=data['name'],
        location=data.get('location'),
        capacity=data.get('capacity', 4),
        equipment=data.get('equipment')
    )
    
    db.session.add(room)
    db.session.commit()
    
    return jsonify({
        'message': '研修间创建成功',
        'room': room.to_dict()
    }), 201

@reservation.route('/rooms', methods=['GET'])
def get_rooms():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    
    query = StudyRoom.query
    if status:
        query = query.filter_by(status=status)
    
    pagination = query.order_by(StudyRoom.name).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'rooms': [room.to_dict() for room in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@reservation.route('/rooms/<int:id>', methods=['GET'])
def get_room(id):
    room = StudyRoom.query.get_or_404(id)
    return jsonify(room.to_dict()), 200

@reservation.route('/rooms/<int:id>', methods=['PUT'])
@jwt_required()
def update_room(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    room = StudyRoom.query.get_or_404(id)
    data = request.get_json()
    
    for key in ['name', 'location', 'capacity', 'equipment', 'status']:
        if key in data:
            setattr(room, key, data[key])
    
    db.session.commit()
    
    return jsonify({
        'message': '研修间更新成功',
        'room': room.to_dict()
    }), 200

# 座位管理
@reservation.route('/rooms/<int:room_id>/seats', methods=['POST'])
@jwt_required()
def create_seat(room_id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    room = StudyRoom.query.get_or_404(room_id)
    data = request.get_json()
    
    if not data or 'seat_number' not in data:
        return jsonify({'error': '缺少必要字段'}), 400
    
    if Seat.query.filter_by(room_id=room_id, seat_number=data['seat_number']).first():
        return jsonify({'error': '该研修间已存在此座位号'}), 400
    
    seat = Seat(
        room_id=room_id,
        seat_number=data['seat_number'],
        location=data.get('location')
    )
    
    db.session.add(seat)
    db.session.commit()
    
    return jsonify({
        'message': '座位创建成功',
        'seat': seat.to_dict()
    }), 201

@reservation.route('/rooms/<int:room_id>/seats', methods=['GET'])
def get_room_seats(room_id):
    room = StudyRoom.query.get_or_404(room_id)
    status = request.args.get('status')
    
    query = Seat.query.filter_by(room_id=room_id)
    if status:
        query = query.filter_by(status=status)
    
    seats = query.order_by(Seat.seat_number).all()
    
    return jsonify([seat.to_dict() for seat in seats]), 200

@reservation.route('/seats/<int:id>', methods=['GET'])
def get_seat(id):
    seat = Seat.query.get_or_404(id)
    return jsonify(seat.to_dict()), 200

@reservation.route('/seats/<int:id>', methods=['PUT'])
@jwt_required()
def update_seat(id):
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    seat = Seat.query.get_or_404(id)
    data = request.get_json()
    
    for key in ['seat_number', 'location', 'status']:
        if key in data:
            setattr(seat, key, data[key])
    
    db.session.commit()
    
    return jsonify({
        'message': '座位更新成功',
        'seat': seat.to_dict()
    }), 200

# 研修间预约
@reservation.route('/room-reservations', methods=['POST'])
@jwt_required()
def create_room_reservation():
    current_user = get_jwt_identity()
    
    if not can_reserve_room(current_user['user_type']):
        return jsonify({'error': '您没有预约研修间的权限'}), 403
    
    data = request.get_json()
    required_fields = ['room_id', 'reservation_date', 'start_time', 'end_time']
    if not data or not all(field in data for field in required_fields):
        return jsonify({'error': '缺少必要字段'}), 400
    
    room = StudyRoom.query.get_or_404(data['room_id'])
    
    if room.status != 'available':
        return jsonify({'error': '该研修间不可用'}), 400
    
    try:
        reservation_date = datetime.strptime(data['reservation_date'], '%Y-%m-%d').date()
        start_time = datetime.strptime(data['start_time'], '%H:%M').time()
        end_time = datetime.strptime(data['end_time'], '%H:%M').time()
    except ValueError:
        return jsonify({'error': '日期时间格式错误'}), 400
    
    if reservation_date < date.today():
        return jsonify({'error': '不能预约过去的日期'}), 400
    
    if start_time >= end_time:
        return jsonify({'error': '开始时间必须早于结束时间'}), 400
    
    start_datetime = datetime.combine(reservation_date, start_time)
    end_datetime = datetime.combine(reservation_date, end_time)
    duration_hours = (end_datetime - start_datetime).total_seconds() / 3600
    
    max_hours = get_max_reservation_hours(current_user['user_type'])
    if duration_hours > max_hours:
        return jsonify({'error': f'单次预约时长不能超过{max_hours}小时'}), 400
    
    conflicting_reservations = RoomReservation.query.filter(
        RoomReservation.room_id == data['room_id'],
        RoomReservation.reservation_date == reservation_date,
        RoomReservation.status.in_(['reserved', 'checked_in']),
        RoomReservation.start_time < end_time,
        RoomReservation.end_time > start_time
    ).all()
    
    if conflicting_reservations:
        return jsonify({'error': '该时间段研修间已被预约'}), 400
    
    user_active_reservations = RoomReservation.query.filter(
        RoomReservation.user_id == current_user['id'],
        RoomReservation.reservation_date == reservation_date,
        RoomReservation.status.in_(['reserved', 'checked_in'])
    ).all()
    
    if user_active_reservations:
        return jsonify({'error': '您在该日期已有预约'}), 400
    
    reservation = RoomReservation(
        user_id=current_user['id'],
        room_id=data['room_id'],
        reservation_date=reservation_date,
        start_time=start_time,
        end_time=end_time,
        purpose=data.get('purpose')
    )
    
    db.session.add(reservation)
    db.session.commit()
    
    return jsonify({
        'message': '研修间预约成功',
        'reservation': reservation.to_dict()
    }), 201

@reservation.route('/room-reservations/me', methods=['GET'])
@jwt_required()
def get_my_room_reservations():
    current_user = get_jwt_identity()
    
    status = request.args.get('status')
    query = RoomReservation.query.filter_by(user_id=current_user['id'])
    
    if status:
        query = query.filter_by(status=status)
    
    reservations = query.order_by(RoomReservation.reservation_date.desc(), RoomReservation.start_time.desc()).all()
    
    return jsonify([r.to_dict() for r in reservations]), 200

@reservation.route('/room-reservations', methods=['GET'])
@jwt_required()
def get_all_room_reservations():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    room_id = request.args.get('room_id', type=int)
    reservation_date = request.args.get('reservation_date')
    
    query = RoomReservation.query
    if status:
        query = query.filter_by(status=status)
    if room_id:
        query = query.filter_by(room_id=room_id)
    if reservation_date:
        try:
            date_obj = datetime.strptime(reservation_date, '%Y-%m-%d').date()
            query = query.filter_by(reservation_date=date_obj)
        except ValueError:
            pass
    
    pagination = query.order_by(RoomReservation.reservation_date.desc(), RoomReservation.start_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'reservations': [r.to_dict() for r in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@reservation.route('/room-reservations/<int:id>/checkin', methods=['POST'])
@jwt_required()
def checkin_room(id):
    current_user = get_jwt_identity()
    reservation = RoomReservation.query.get_or_404(id)
    
    if reservation.user_id != current_user['id'] and current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    if reservation.status != 'reserved':
        return jsonify({'error': '该预约不在可签到状态'}), 400
    
    now = datetime.now()
    reservation_date = reservation.reservation_date
    
    grace_minutes = current_app.config['RESERVATION_CHECKIN_GRACE_MINUTES']
    start_datetime = datetime.combine(reservation_date, reservation.start_time)
    latest_checkin_time = start_datetime + timedelta(minutes=grace_minutes)
    
    if now > latest_checkin_time:
        reservation.status = 'cancelled'
        db.session.commit()
        return jsonify({'error': f'已过签到时间（超过{grace_minutes}分钟），预约已取消'}), 400
    
    reservation.status = 'checked_in'
    reservation.checkin_time = now
    
    db.session.commit()
    
    return jsonify({
        'message': '签到成功',
        'reservation': reservation.to_dict()
    }), 200

@reservation.route('/room-reservations/<int:id>/checkout', methods=['POST'])
@jwt_required()
def checkout_room(id):
    current_user = get_jwt_identity()
    reservation = RoomReservation.query.get_or_404(id)
    
    if reservation.user_id != current_user['id'] and current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    if reservation.status != 'checked_in':
        return jsonify({'error': '该预约不在使用中'}), 400
    
    reservation.status = 'completed'
    reservation.checkout_time = datetime.now()
    
    db.session.commit()
    
    return jsonify({
        'message': '签退成功',
        'reservation': reservation.to_dict()
    }), 200

@reservation.route('/room-reservations/<int:id>/cancel', methods=['POST'])
@jwt_required()
def cancel_room_reservation(id):
    current_user = get_jwt_identity()
    reservation = RoomReservation.query.get_or_404(id)
    
    if reservation.user_id != current_user['id'] and current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    if reservation.status not in ['reserved']:
        return jsonify({'error': '该预约无法取消'}), 400
    
    reservation.status = 'cancelled'
    db.session.commit()
    
    return jsonify({
        'message': '预约已取消',
        'reservation': reservation.to_dict()
    }), 200

# 座位预约
@reservation.route('/seat-reservations', methods=['POST'])
@jwt_required()
def create_seat_reservation():
    current_user = get_jwt_identity()
    
    if not can_reserve_seat(current_user['user_type']):
        return jsonify({'error': '您没有预约座位的权限'}), 403
    
    data = request.get_json()
    required_fields = ['seat_id', 'reservation_date', 'start_time', 'end_time']
    if not data or not all(field in data for field in required_fields):
        return jsonify({'error': '缺少必要字段'}), 400
    
    seat = Seat.query.get_or_404(data['seat_id'])
    
    if seat.status != 'available':
        return jsonify({'error': '该座位不可用'}), 400
    
    try:
        reservation_date = datetime.strptime(data['reservation_date'], '%Y-%m-%d').date()
        start_time = datetime.strptime(data['start_time'], '%H:%M').time()
        end_time = datetime.strptime(data['end_time'], '%H:%M').time()
    except ValueError:
        return jsonify({'error': '日期时间格式错误'}), 400
    
    if reservation_date < date.today():
        return jsonify({'error': '不能预约过去的日期'}), 400
    
    if start_time >= end_time:
        return jsonify({'error': '开始时间必须早于结束时间'}), 400
    
    start_datetime = datetime.combine(reservation_date, start_time)
    end_datetime = datetime.combine(reservation_date, end_time)
    duration_hours = (end_datetime - start_datetime).total_seconds() / 3600
    
    max_hours = get_max_reservation_hours(current_user['user_type'])
    if duration_hours > max_hours:
        return jsonify({'error': f'单次预约时长不能超过{max_hours}小时'}), 400
    
    conflicting_reservations = SeatReservation.query.filter(
        SeatReservation.seat_id == data['seat_id'],
        SeatReservation.reservation_date == reservation_date,
        SeatReservation.status.in_(['reserved', 'checked_in']),
        SeatReservation.start_time < end_time,
        SeatReservation.end_time > start_time
    ).all()
    
    if conflicting_reservations:
        return jsonify({'error': '该时间段座位已被预约'}), 400
    
    user_active_reservations = SeatReservation.query.filter(
        SeatReservation.user_id == current_user['id'],
        SeatReservation.reservation_date == reservation_date,
        SeatReservation.status.in_(['reserved', 'checked_in'])
    ).all()
    
    if user_active_reservations:
        return jsonify({'error': '您在该日期已有座位预约'}), 400
    
    reservation = SeatReservation(
        user_id=current_user['id'],
        seat_id=data['seat_id'],
        reservation_date=reservation_date,
        start_time=start_time,
        end_time=end_time
    )
    
    db.session.add(reservation)
    db.session.commit()
    
    return jsonify({
        'message': '座位预约成功',
        'reservation': reservation.to_dict()
    }), 201

@reservation.route('/seat-reservations/me', methods=['GET'])
@jwt_required()
def get_my_seat_reservations():
    current_user = get_jwt_identity()
    
    status = request.args.get('status')
    query = SeatReservation.query.filter_by(user_id=current_user['id'])
    
    if status:
        query = query.filter_by(status=status)
    
    reservations = query.order_by(SeatReservation.reservation_date.desc(), SeatReservation.start_time.desc()).all()
    
    return jsonify([r.to_dict() for r in reservations]), 200

@reservation.route('/seat-reservations', methods=['GET'])
@jwt_required()
def get_all_seat_reservations():
    current_user = get_jwt_identity()
    if current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    status = request.args.get('status')
    seat_id = request.args.get('seat_id', type=int)
    reservation_date = request.args.get('reservation_date')
    
    query = SeatReservation.query
    if status:
        query = query.filter_by(status=status)
    if seat_id:
        query = query.filter_by(seat_id=seat_id)
    if reservation_date:
        try:
            date_obj = datetime.strptime(reservation_date, '%Y-%m-%d').date()
            query = query.filter_by(reservation_date=date_obj)
        except ValueError:
            pass
    
    pagination = query.order_by(SeatReservation.reservation_date.desc(), SeatReservation.start_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        'reservations': [r.to_dict() for r in pagination.items],
        'total': pagination.total,
        'pages': pagination.pages,
        'current_page': page
    }), 200

@reservation.route('/seat-reservations/<int:id>/checkin', methods=['POST'])
@jwt_required()
def checkin_seat(id):
    current_user = get_jwt_identity()
    reservation = SeatReservation.query.get_or_404(id)
    
    if reservation.user_id != current_user['id'] and current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    if reservation.status != 'reserved':
        return jsonify({'error': '该预约不在可签到状态'}), 400
    
    now = datetime.now()
    reservation_date = reservation.reservation_date
    
    grace_minutes = current_app.config['RESERVATION_CHECKIN_GRACE_MINUTES']
    start_datetime = datetime.combine(reservation_date, reservation.start_time)
    latest_checkin_time = start_datetime + timedelta(minutes=grace_minutes)
    
    if now > latest_checkin_time:
        reservation.status = 'cancelled'
        db.session.commit()
        return jsonify({'error': f'已过签到时间（超过{grace_minutes}分钟），预约已取消'}), 400
    
    reservation.status = 'checked_in'
    reservation.checkin_time = now
    
    db.session.commit()
    
    return jsonify({
        'message': '签到成功',
        'reservation': reservation.to_dict()
    }), 200

@reservation.route('/seat-reservations/<int:id>/checkout', methods=['POST'])
@jwt_required()
def checkout_seat(id):
    current_user = get_jwt_identity()
    reservation = SeatReservation.query.get_or_404(id)
    
    if reservation.user_id != current_user['id'] and current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    if reservation.status != 'checked_in':
        return jsonify({'error': '该预约不在使用中'}), 400
    
    reservation.status = 'completed'
    reservation.checkout_time = datetime.now()
    
    db.session.commit()
    
    return jsonify({
        'message': '签退成功',
        'reservation': reservation.to_dict()
    }), 200

@reservation.route('/seat-reservations/<int:id>/cancel', methods=['POST'])
@jwt_required()
def cancel_seat_reservation(id):
    current_user = get_jwt_identity()
    reservation = SeatReservation.query.get_or_404(id)
    
    if reservation.user_id != current_user['id'] and current_user['user_type'] not in ['admin', 'librarian']:
        return jsonify({'error': '权限不足'}), 403
    
    if reservation.status not in ['reserved']:
        return jsonify({'error': '该预约无法取消'}), 400
    
    reservation.status = 'cancelled'
    db.session.commit()
    
    return jsonify({
        'message': '预约已取消',
        'reservation': reservation.to_dict()
    }), 200

# 可用时间查询
@reservation.route('/rooms/<int:room_id>/available-times', methods=['GET'])
def get_room_available_times(room_id):
    room = StudyRoom.query.get_or_404(room_id)
    
    date_str = request.args.get('date', date.today().strftime('%Y-%m-%d'))
    try:
        query_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': '日期格式错误'}), 400
    
    reservations = RoomReservation.query.filter(
        RoomReservation.room_id == room_id,
        RoomReservation.reservation_date == query_date,
        RoomReservation.status.in_(['reserved', 'checked_in'])
    ).order_by(RoomReservation.start_time).all()
    
    occupied_slots = []
    for r in reservations:
        occupied_slots.append({
            'start_time': r.start_time.strftime('%H:%M'),
            'end_time': r.end_time.strftime('%H:%M')
        })
    
    return jsonify({
        'room_id': room_id,
        'room_name': room.name,
        'date': date_str,
        'occupied_slots': occupied_slots,
        'is_past': query_date < date.today()
    }), 200

@reservation.route('/seats/<int:seat_id>/available-times', methods=['GET'])
def get_seat_available_times(seat_id):
    seat = Seat.query.get_or_404(seat_id)
    
    date_str = request.args.get('date', date.today().strftime('%Y-%m-%d'))
    try:
        query_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': '日期格式错误'}), 400
    
    reservations = SeatReservation.query.filter(
        SeatReservation.seat_id == seat_id,
        SeatReservation.reservation_date == query_date,
        SeatReservation.status.in_(['reserved', 'checked_in'])
    ).order_by(SeatReservation.start_time).all()
    
    occupied_slots = []
    for r in reservations:
        occupied_slots.append({
            'start_time': r.start_time.strftime('%H:%M'),
            'end_time': r.end_time.strftime('%H:%M')
        })
    
    return jsonify({
        'seat_id': seat_id,
        'seat_number': seat.seat_number,
        'room_name': seat.room.name if seat.room else None,
        'date': date_str,
        'occupied_slots': occupied_slots,
        'is_past': query_date < date.today()
    }), 200
