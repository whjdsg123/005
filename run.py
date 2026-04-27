from app import create_app, db
from app.models import User, Role, Book, BookCategory, Budget, StudyRoom, Seat
from flask_migrate import Migrate

app = create_app('default')
migrate = Migrate(app, db)

@app.shell_context_processor
def make_shell_context():
    return {
        'db': db,
        'User': User,
        'Role': Role,
        'Book': Book,
        'BookCategory': BookCategory,
        'Budget': Budget,
        'StudyRoom': StudyRoom,
        'Seat': Seat
    }

@app.cli.command()
def initdb():
    """Initialize the database."""
    db.create_all()
    
    if not Role.query.filter_by(name='admin').first():
        admin_role = Role(name='admin', description='系统管理员')
        db.session.add(admin_role)
    
    if not Role.query.filter_by(name='librarian').first():
        librarian_role = Role(name='librarian', description='图书管理员')
        db.session.add(librarian_role)
    
    if not Role.query.filter_by(name='reader').first():
        reader_role = Role(name='reader', description='普通读者')
        db.session.add(reader_role)
    
    if not User.query.filter_by(username='admin').first():
        admin = User(
            username='admin',
            email='admin@library.com',
            name='系统管理员',
            role_id=Role.query.filter_by(name='admin').first().id
        )
        admin.set_password('admin123')
        db.session.add(admin)
    
    db.session.commit()
    print('Database initialized!')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
