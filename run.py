from app import create_app, db
from app.models import (
    User, Book, BookRecommendation, BookAcquisition, Budget,
    BorrowRecord, BookReservation, BookWeeding, DigitalAchievement,
    StudyRoom, Seat, RoomReservation, SeatReservation,
    Notification, TodoItem
)

app = create_app()

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'Book': Book,
        'BookRecommendation': BookRecommendation,
        'BookAcquisition': BookAcquisition,
        'Budget': Budget,
        'BorrowRecord': BorrowRecord,
        'BookReservation': BookReservation,
        'BookWeeding': BookWeeding,
        'DigitalAchievement': DigitalAchievement,
        'StudyRoom': StudyRoom,
        'Seat': Seat,
        'RoomReservation': RoomReservation,
        'SeatReservation': SeatReservation,
        'Notification': Notification,
        'TodoItem': TodoItem
    }

@app.cli.command()
def init_db():
    db.create_all()
    print('数据库初始化完成')

@app.cli.command()
def seed_data():
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@library.com',
            real_name='系统管理员',
            user_type='admin'
        )
        admin.set_password('admin123')
        db.session.add(admin)
    
    librarian = User.query.filter_by(username='librarian').first()
    if not librarian:
        librarian = User(
            username='librarian',
            email='librarian@library.com',
            real_name='图书管理员',
            user_type='librarian'
        )
        librarian.set_password('lib123')
        db.session.add(librarian)
    
    reader = User.query.filter_by(username='reader').first()
    if not reader:
        reader = User(
            username='reader',
            email='reader@library.com',
            real_name='测试读者',
            user_type='reader',
            student_id='2024001'
        )
        reader.set_password('reader123')
        db.session.add(reader)
    
    categories = ['文学', '历史', '科技', '经济', '教育', '综合']
    for category in categories:
        budget = Budget.query.filter_by(category=category, fiscal_year='2024').first()
        if not budget:
            budget = Budget(
                category=category,
                total_amount=50000.0,
                fiscal_year='2024',
                description=f'{category}类图书采购预算'
            )
            db.session.add(budget)
    
    sample_books = [
        {'title': 'Python编程从入门到实践', 'author': 'Eric Matthes', 'isbn': '9787115428028', 'category': '科技', 'price': 89.00},
        {'title': '百年孤独', 'author': '加西亚·马尔克斯', 'isbn': '9787544291170', 'category': '文学', 'price': 55.00},
        {'title': '人类简史', 'author': '尤瓦尔·赫拉利', 'isbn': '9787508647357', 'category': '历史', 'price': 68.00},
    ]
    
    for book_data in sample_books:
        book = Book.query.filter_by(isbn=book_data['isbn']).first()
        if not book:
            book = Book(**book_data, copy_number=5, available_copies=5)
            db.session.add(book)
    
    sample_rooms = [
        {'name': '研修间A101', 'location': '一楼东区', 'capacity': 4, 'equipment': '投影仪,白板'},
        {'name': '研修间A102', 'location': '一楼东区', 'capacity': 6, 'equipment': '投影仪,白板,电视'},
        {'name': '研修间B201', 'location': '二楼西区', 'capacity': 8, 'equipment': '投影仪,白板,电视,音响'},
    ]
    
    for room_data in sample_rooms:
        room = StudyRoom.query.filter_by(name=room_data['name']).first()
        if not room:
            room = StudyRoom(**room_data)
            db.session.add(room)
            db.session.flush()
            
            for i in range(1, room_data['capacity'] + 1):
                seat = Seat(
                    room_id=room.id,
                    seat_number=f'{room.name}-{i:02d}',
                    location=f'{room_data["location"]} {i}号座位'
                )
                db.session.add(seat)
    
    db.session.commit()
    print('测试数据已添加')

if __name__ == '__main__':
    app.run(debug=True, port=5000)
