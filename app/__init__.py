from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from config import Config

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    app.config['SCHEDULER_API_ENABLED'] = True
    
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    
    with app.app_context():
        from app.services.scheduler_service import init_scheduler
        init_scheduler(app)
    
    # 注册蓝图
    from app.routes.auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/api/auth')
    
    from app.routes.books import books as books_blueprint
    app.register_blueprint(books_blueprint, url_prefix='/api/books')
    
    from app.routes.budget import budget as budget_blueprint
    app.register_blueprint(budget_blueprint, url_prefix='/api/budget')
    
    from app.routes.digital_achievement import digital_achievement as digital_achievement_blueprint
    app.register_blueprint(digital_achievement_blueprint, url_prefix='/api/digital-achievement')
    
    from app.routes.reservation import reservation as reservation_blueprint
    app.register_blueprint(reservation_blueprint, url_prefix='/api/reservation')
    
    from app.routes.notification import notification as notification_blueprint
    app.register_blueprint(notification_blueprint, url_prefix='/api/notifications')
    
    return app
