from datetime import datetime, date, time, timedelta
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import StudyRoom, Reservation, Seat, SeatReservation
from app.forms import StudyRoomForm, ReservationForm, SeatForm, SeatReservationForm
from config import Config

reservation = Blueprint('reservation', __name__)

def librarian_required(f):
    @login_required
    def decorated_function(*args, **kwargs):
        if not current_user.is_librarian():
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

def get_reservation_hours(room, reservation_type='study_room'):
    if reservation_type == 'study_room':
        if hasattr(room, 'max_reservation_hours') and room.max_reservation_hours:
            return room.max_reservation_hours
        return Config.STUDY_ROOM_RESERVATION_HOURS
    else:
        return Config.SEAT_RESERVATION_HOURS

def check_room_availability(room_id, reservation_date, start_time, end_time, exclude_id=None):
    query = Reservation.query.filter(
        Reservation.room_id == room_id,
        Reservation.reservation_date == reservation_date,
        Reservation.status.in_(['reserved', 'checked_in'])
    )
    
    if exclude_id:
        query = query.filter(Reservation.id != exclude_id)
    
    conflicts = []
    for res in query.all():
        if not (end_time <= res.start_time or start_time >= res.end_time):
            conflicts.append(res)
    
    return conflicts

def check_seat_availability(seat_id, reservation_date, start_time, end_time, exclude_id=None):
    query = SeatReservation.query.filter(
        SeatReservation.seat_id == seat_id,
        SeatReservation.reservation_date == reservation_date,
        SeatReservation.status.in_(['reserved', 'checked_in'])
    )
    
    if exclude_id:
        query = query.filter(SeatReservation.id != exclude_id)
    
    conflicts = []
    for res in query.all():
        if not (end_time <= res.start_time or start_time >= res.end_time):
            conflicts.append(res)
    
    return conflicts

@reservation.route('/')
@login_required
def index():
    return render_template('reservation/index.html')

@reservation.route('/rooms')
@login_required
def rooms():
    page = request.args.get('page', 1, type=int)
    floor = request.args.get('floor', 0, type=int)
    
    query = StudyRoom.query.filter_by(is_active=True)
    if floor > 0:
        query = query.filter_by(floor=floor)
    
    pagination = query.order_by(StudyRoom.room_number).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    floors = db.session.query(StudyRoom.floor).distinct().order_by(StudyRoom.floor).all()
    floors = [f[0] for f in floors if f[0]]
    
    return render_template('reservation/rooms.html',
                          pagination=pagination,
                          floors=floors,
                          selected_floor=floor)

@reservation.route('/rooms/<int:room_id>')
@login_required
def room_detail(room_id):
    room = StudyRoom.query.get_or_404(room_id)
    today = date.today()
    selected_date = request.args.get('date', today.isoformat())
    selected_date = date.fromisoformat(selected_date)
    
    reservations = Reservation.query.filter(
        Reservation.room_id == room_id,
        Reservation.reservation_date == selected_date,
        Reservation.status.in_(['reserved', 'checked_in'])
    ).order_by(Reservation.start_time).all()
    
    time_slots = []
    for hour in range(8, 22):
        slot_start = time(hour, 0)
        slot_end = time(hour + 1, 0)
        available = True
        current_reservation = None
        
        for res in reservations:
            if not (slot_end <= res.start_time or slot_start >= res.end_time):
                available = False
                current_reservation = res
                break
        
        time_slots.append({
            'start': slot_start,
            'end': slot_end,
            'available': available,
            'reservation': current_reservation
        })
    
    return render_template('reservation/room_detail.html',
                          room=room,
                          selected_date=selected_date,
                          time_slots=time_slots,
                          today=today)

@reservation.route('/rooms/<int:room_id>/reserve', methods=['GET', 'POST'])
@login_required
def reserve_room(room_id):
    room = StudyRoom.query.get_or_404(room_id)
    
    form = ReservationForm()
    form.room_id.choices = [(room.id, f'{room.room_number} - {room.name}')]
    form.room_id.data = room.id
    
    if form.validate_on_submit():
        reservation_date = form.reservation_date.data
        start_time = form.start_time.data
        end_time = form.end_time.data
        
        if reservation_date < date.today():
            flash('不能预约过去的日期。', 'danger')
            return redirect(url_for('reservation.reserve_room', room_id=room_id))
        
        start_dt = datetime.combine(reservation_date, start_time)
        end_dt = datetime.combine(reservation_date, end_time)
        duration_hours = (end_dt - start_dt).total_seconds() / 3600
        
        max_hours = get_reservation_hours(room, 'study_room')
        if duration_hours > max_hours:
            flash(f'单次预约时长不能超过 {max_hours} 小时。', 'danger')
            return redirect(url_for('reservation.reserve_room', room_id=room_id))
        
        if form.number_of_people.data < room.min_people:
            flash(f'该研修间最少需要 {room.min_people} 人预约。', 'danger')
            return redirect(url_for('reservation.reserve_room', room_id=room_id))
        
        if form.number_of_people.data > room.capacity:
            flash(f'该研修间最多容纳 {room.capacity} 人。', 'danger')
            return redirect(url_for('reservation.reserve_room', room_id=room_id))
        
        conflicts = check_room_availability(room_id, reservation_date, start_time, end_time)
        if conflicts:
            flash('该时间段已被预约，请选择其他时间。', 'danger')
            return redirect(url_for('reservation.reserve_room', room_id=room_id))
        
        res = Reservation(
            user_id=current_user.id,
            room_id=room_id,
            reservation_date=reservation_date,
            start_time=start_time,
            end_time=end_time,
            number_of_people=form.number_of_people.data
        )
        db.session.add(res)
        db.session.commit()
        
        flash('研修间预约成功！', 'success')
        return redirect(url_for('reservation.my_reservations'))
    
    return render_template('reservation/reserve_room.html',
                          form=form,
                          room=room,
                          max_hours=get_reservation_hours(room, 'study_room'))

@reservation.route('/my-reservations')
@login_required
def my_reservations():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = Reservation.query.filter_by(user_id=current_user.id)
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(Reservation.reservation_date.desc(), Reservation.start_time.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('reservation/my_reservations.html',
                          pagination=pagination,
                          status=status)

@reservation.route('/rooms/<int:room_id>/reservations')
@librarian_required
def room_reservations(room_id):
    room = StudyRoom.query.get_or_404(room_id)
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = Reservation.query.filter_by(room_id=room_id)
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(Reservation.reservation_date.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('reservation/room_reservations.html',
                          room=room,
                          pagination=pagination,
                          status=status)

@reservation.route('/reservations')
@librarian_required
def all_reservations():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = Reservation.query
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(Reservation.reservation_date.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('reservation/all_reservations.html',
                          pagination=pagination,
                          status=status)

@reservation.route('/reservation/<int:res_id>/check-in', methods=['POST'])
@login_required
def check_in(res_id):
    res = Reservation.query.get_or_404(res_id)
    
    if res.user_id != current_user.id and not current_user.is_librarian():
        abort(403)
    
    if res.status != 'reserved':
        flash('只有已预约的记录可以签到。', 'danger')
        return redirect(url_for('reservation.my_reservations'))
    
    now = datetime.now()
    reservation_start = datetime.combine(res.reservation_date, res.start_time)
    
    if now < reservation_start - timedelta(minutes=30):
        flash('还未到签到时间，最早可提前30分钟签到。', 'danger')
        return redirect(url_for('reservation.my_reservations'))
    
    if now > reservation_start + timedelta(minutes=15):
        res.status = 'expired'
        db.session.commit()
        flash('预约已过期（超过开始时间15分钟），请重新预约。', 'danger')
        return redirect(url_for('reservation.my_reservations'))
    
    res.status = 'checked_in'
    res.check_in_time = now
    db.session.commit()
    
    flash('签到成功！', 'success')
    return redirect(url_for('reservation.my_reservations'))

@reservation.route('/reservation/<int:res_id>/check-out', methods=['POST'])
@login_required
def check_out(res_id):
    res = Reservation.query.get_or_404(res_id)
    
    if res.user_id != current_user.id and not current_user.is_librarian():
        abort(403)
    
    if res.status != 'checked_in':
        flash('只有已签到的记录可以签退。', 'danger')
        return redirect(url_for('reservation.my_reservations'))
    
    now = datetime.now()
    res.status = 'completed'
    res.check_out_time = now
    
    if res.check_in_time:
        duration = (now - res.check_in_time).total_seconds() / 60
        res.actual_duration = int(duration)
    
    db.session.commit()
    
    flash('签退成功！', 'success')
    return redirect(url_for('reservation.my_reservations'))

@reservation.route('/reservation/<int:res_id>/cancel', methods=['POST'])
@login_required
def cancel_reservation(res_id):
    res = Reservation.query.get_or_404(res_id)
    
    if res.user_id != current_user.id and not current_user.is_librarian():
        abort(403)
    
    if res.status != 'reserved':
        flash('只有已预约的记录可以取消。', 'danger')
        return redirect(url_for('reservation.my_reservations'))
    
    res.status = 'cancelled'
    db.session.commit()
    
    flash('预约已取消。', 'success')
    return redirect(url_for('reservation.my_reservations'))

@reservation.route('/seats')
@login_required
def seats():
    page = request.args.get('page', 1, type=int)
    floor = request.args.get('floor', 0, type=int)
    area = request.args.get('area', '', type=str)
    
    query = Seat.query.filter_by(is_active=True)
    if floor > 0:
        query = query.filter_by(floor=floor)
    if area:
        query = query.filter_by(area=area)
    
    pagination = query.order_by(Seat.seat_number).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    floors = db.session.query(Seat.floor).distinct().order_by(Seat.floor).all()
    floors = [f[0] for f in floors if f[0]]
    
    areas = db.session.query(Seat.area).distinct().order_by(Seat.area).all()
    areas = [a[0] for a in areas if a[0]]
    
    return render_template('reservation/seats.html',
                          pagination=pagination,
                          floors=floors,
                          areas=areas,
                          selected_floor=floor,
                          selected_area=area)

@reservation.route('/seats/<int:seat_id>')
@login_required
def seat_detail(seat_id):
    seat = Seat.query.get_or_404(seat_id)
    today = date.today()
    selected_date = request.args.get('date', today.isoformat())
    selected_date = date.fromisoformat(selected_date)
    
    reservations = SeatReservation.query.filter(
        SeatReservation.seat_id == seat_id,
        SeatReservation.reservation_date == selected_date,
        SeatReservation.status.in_(['reserved', 'checked_in'])
    ).order_by(SeatReservation.start_time).all()
    
    time_slots = []
    for hour in range(8, 22):
        slot_start = time(hour, 0)
        slot_end = time(hour + 1, 0)
        available = True
        current_reservation = None
        
        for res in reservations:
            if not (slot_end <= res.start_time or slot_start >= res.end_time):
                available = False
                current_reservation = res
                break
        
        time_slots.append({
            'start': slot_start,
            'end': slot_end,
            'available': available,
            'reservation': current_reservation
        })
    
    return render_template('reservation/seat_detail.html',
                          seat=seat,
                          selected_date=selected_date,
                          time_slots=time_slots,
                          today=today)

@reservation.route('/seats/<int:seat_id>/reserve', methods=['GET', 'POST'])
@login_required
def reserve_seat(seat_id):
    seat = Seat.query.get_or_404(seat_id)
    
    form = SeatReservationForm()
    form.seat_id.choices = [(seat.id, f'{seat.seat_number} - {seat.area or "无区域"}')]
    form.seat_id.data = seat.id
    
    if form.validate_on_submit():
        reservation_date = form.reservation_date.data
        start_time = form.start_time.data
        end_time = form.end_time.data
        
        if reservation_date < date.today():
            flash('不能预约过去的日期。', 'danger')
            return redirect(url_for('reservation.reserve_seat', seat_id=seat_id))
        
        start_dt = datetime.combine(reservation_date, start_time)
        end_dt = datetime.combine(reservation_date, end_time)
        duration_hours = (end_dt - start_dt).total_seconds() / 3600
        
        max_hours = get_reservation_hours(None, 'seat')
        if duration_hours > max_hours:
            flash(f'座位单次预约时长不能超过 {max_hours} 小时。', 'danger')
            return redirect(url_for('reservation.reserve_seat', seat_id=seat_id))
        
        conflicts = check_seat_availability(seat_id, reservation_date, start_time, end_time)
        if conflicts:
            flash('该时间段已被预约，请选择其他时间。', 'danger')
            return redirect(url_for('reservation.reserve_seat', seat_id=seat_id))
        
        res = SeatReservation(
            user_id=current_user.id,
            seat_id=seat_id,
            reservation_date=reservation_date,
            start_time=start_time,
            end_time=end_time
        )
        db.session.add(res)
        db.session.commit()
        
        flash('座位预约成功！', 'success')
        return redirect(url_for('reservation.my_seat_reservations'))
    
    return render_template('reservation/reserve_seat.html',
                          form=form,
                          seat=seat,
                          max_hours=get_reservation_hours(None, 'seat'))

@reservation.route('/my-seat-reservations')
@login_required
def my_seat_reservations():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all', type=str)
    
    query = SeatReservation.query.filter_by(user_id=current_user.id)
    if status != 'all':
        query = query.filter_by(status=status)
    
    pagination = query.order_by(SeatReservation.reservation_date.desc(), SeatReservation.start_time.desc()).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('reservation/my_seat_reservations.html',
                          pagination=pagination,
                          status=status)

@reservation.route('/seat-reservation/<int:res_id>/check-in', methods=['POST'])
@login_required
def seat_check_in(res_id):
    res = SeatReservation.query.get_or_404(res_id)
    
    if res.user_id != current_user.id and not current_user.is_librarian():
        abort(403)
    
    if res.status != 'reserved':
        flash('只有已预约的记录可以签到。', 'danger')
        return redirect(url_for('reservation.my_seat_reservations'))
    
    now = datetime.now()
    reservation_start = datetime.combine(res.reservation_date, res.start_time)
    
    if now < reservation_start - timedelta(minutes=30):
        flash('还未到签到时间，最早可提前30分钟签到。', 'danger')
        return redirect(url_for('reservation.my_seat_reservations'))
    
    if now > reservation_start + timedelta(minutes=15):
        res.status = 'expired'
        db.session.commit()
        flash('预约已过期（超过开始时间15分钟），请重新预约。', 'danger')
        return redirect(url_for('reservation.my_seat_reservations'))
    
    res.status = 'checked_in'
    res.check_in_time = now
    db.session.commit()
    
    flash('签到成功！', 'success')
    return redirect(url_for('reservation.my_seat_reservations'))

@reservation.route('/seat-reservation/<int:res_id>/check-out', methods=['POST'])
@login_required
def seat_check_out(res_id):
    res = SeatReservation.query.get_or_404(res_id)
    
    if res.user_id != current_user.id and not current_user.is_librarian():
        abort(403)
    
    if res.status != 'checked_in':
        flash('只有已签到的记录可以签退。', 'danger')
        return redirect(url_for('reservation.my_seat_reservations'))
    
    now = datetime.now()
    res.status = 'completed'
    res.check_out_time = now
    
    if res.check_in_time:
        duration = (now - res.check_in_time).total_seconds() / 60
        res.actual_duration = int(duration)
    
    db.session.commit()
    
    flash('签退成功！', 'success')
    return redirect(url_for('reservation.my_seat_reservations'))

@reservation.route('/seat-reservation/<int:res_id>/cancel', methods=['POST'])
@login_required
def cancel_seat_reservation(res_id):
    res = SeatReservation.query.get_or_404(res_id)
    
    if res.user_id != current_user.id and not current_user.is_librarian():
        abort(403)
    
    if res.status != 'reserved':
        flash('只有已预约的记录可以取消。', 'danger')
        return redirect(url_for('reservation.my_seat_reservations'))
    
    res.status = 'cancelled'
    db.session.commit()
    
    flash('预约已取消。', 'success')
    return redirect(url_for('reservation.my_seat_reservations'))

@reservation.route('/admin/rooms')
@librarian_required
def admin_rooms():
    page = request.args.get('page', 1, type=int)
    pagination = StudyRoom.query.order_by(StudyRoom.room_number).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('reservation/admin_rooms.html', pagination=pagination)

@reservation.route('/admin/rooms/add', methods=['GET', 'POST'])
@librarian_required
def add_room():
    form = StudyRoomForm()
    if form.validate_on_submit():
        if StudyRoom.query.filter_by(room_number=form.room_number.data).first():
            flash('该房间号已存在。', 'danger')
            return redirect(url_for('reservation.add_room'))
        
        room = StudyRoom(
            room_number=form.room_number.data,
            name=form.name.data,
            capacity=form.capacity.data,
            floor=form.floor.data,
            description=form.description.data,
            min_people=form.min_people.data,
            max_reservation_hours=form.max_reservation_hours.data
        )
        db.session.add(room)
        db.session.commit()
        
        flash('研修间添加成功！', 'success')
        return redirect(url_for('reservation.admin_rooms'))
    
    return render_template('reservation/room_form.html', form=form, title='添加研修间')

@reservation.route('/admin/rooms/<int:room_id>/edit', methods=['GET', 'POST'])
@librarian_required
def edit_room(room_id):
    room = StudyRoom.query.get_or_404(room_id)
    form = StudyRoomForm(obj=room)
    
    if form.validate_on_submit():
        if form.room_number.data != room.room_number and StudyRoom.query.filter_by(room_number=form.room_number.data).first():
            flash('该房间号已存在。', 'danger')
            return redirect(url_for('reservation.edit_room', room_id=room_id))
        
        form.populate_obj(room)
        db.session.commit()
        
        flash('研修间信息更新成功！', 'success')
        return redirect(url_for('reservation.admin_rooms'))
    
    return render_template('reservation/room_form.html', form=form, title='编辑研修间')

@reservation.route('/admin/seats')
@librarian_required
def admin_seats():
    page = request.args.get('page', 1, type=int)
    pagination = Seat.query.order_by(Seat.seat_number).paginate(
        page=page, per_page=Config.PER_PAGE, error_out=False
    )
    
    return render_template('reservation/admin_seats.html', pagination=pagination)

@reservation.route('/admin/seats/add', methods=['GET', 'POST'])
@librarian_required
def add_seat():
    form = SeatForm()
    if form.validate_on_submit():
        if Seat.query.filter_by(seat_number=form.seat_number.data).first():
            flash('该座位号已存在。', 'danger')
            return redirect(url_for('reservation.add_seat'))
        
        seat = Seat(
            seat_number=form.seat_number.data,
            floor=form.floor.data,
            area=form.area.data,
            has_power=form.has_power.data,
            has_network=form.has_network.data
        )
        db.session.add(seat)
        db.session.commit()
        
        flash('座位添加成功！', 'success')
        return redirect(url_for('reservation.admin_seats'))
    
    return render_template('reservation/seat_form.html', form=form, title='添加座位')

@reservation.route('/admin/seats/<int:seat_id>/edit', methods=['GET', 'POST'])
@librarian_required
def edit_seat(seat_id):
    seat = Seat.query.get_or_404(seat_id)
    form = SeatForm(obj=seat)
    
    if form.validate_on_submit():
        if form.seat_number.data != seat.seat_number and Seat.query.filter_by(seat_number=form.seat_number.data).first():
            flash('该座位号已存在。', 'danger')
            return redirect(url_for('reservation.edit_seat', seat_id=seat_id))
        
        form.populate_obj(seat)
        db.session.commit()
        
        flash('座位信息更新成功！', 'success')
        return redirect(url_for('reservation.admin_seats'))
    
    return render_template('reservation/seat_form.html', form=form, title='编辑座位')

@reservation.route('/check-availability')
@login_required
def check_availability():
    room_id = request.args.get('room_id', type=int)
    seat_id = request.args.get('seat_id', type=int)
    reservation_date = request.args.get('date')
    
    if reservation_date:
        reservation_date = date.fromisoformat(reservation_date)
    else:
        reservation_date = date.today()
    
    if room_id:
        reservations = Reservation.query.filter(
            Reservation.room_id == room_id,
            Reservation.reservation_date == reservation_date,
            Reservation.status.in_(['reserved', 'checked_in'])
        ).order_by(Reservation.start_time).all()
        
        booked_slots = []
        for res in reservations:
            booked_slots.append({
                'start': res.start_time.strftime('%H:%M'),
                'end': res.end_time.strftime('%H:%M'),
                'user': res.user.name
            })
        
        return jsonify({
            'room_id': room_id,
            'date': reservation_date.isoformat(),
            'booked_slots': booked_slots
        })
    
    elif seat_id:
        reservations = SeatReservation.query.filter(
            SeatReservation.seat_id == seat_id,
            SeatReservation.reservation_date == reservation_date,
            SeatReservation.status.in_(['reserved', 'checked_in'])
        ).order_by(SeatReservation.start_time).all()
        
        booked_slots = []
        for res in reservations:
            booked_slots.append({
                'start': res.start_time.strftime('%H:%M'),
                'end': res.end_time.strftime('%H:%M'),
                'user': res.user.name
            })
        
        return jsonify({
            'seat_id': seat_id,
            'date': reservation_date.isoformat(),
            'booked_slots': booked_slots
        })
    
    return jsonify({'error': 'Invalid request'}), 400
